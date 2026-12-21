"""Score de performance de 0 a 100, estimado por sinais públicos."""
from datetime import date


def dias_no_ar(anuncio, hoje=None):
    hoje = hoje or date.today()
    inicio = date.fromisoformat(anuncio["inicio"])
    fim = date.fromisoformat(anuncio["fim"]) if anuncio.get("fim") else hoje
    return max(1, (fim - inicio).days + 1)


def partes(anuncio, cfg, reativacoes=0, hoje=None):
    """Cada sinal convertido para a escala de 0 a 100."""
    teto = cfg["score"]["teto"]
    eng = anuncio.get("engajamento")
    if eng is None:
        eng = cfg["score"]["engajamento_padrao"]
    return {
        "dias": min(dias_no_ar(anuncio, hoje) / teto["dias"], 1) * 100,
        "variacoes": min((anuncio.get("variacoes") or 1) / teto["variacoes"], 1) * 100,
        "posicionamentos": min(len(anuncio.get("posicionamentos") or []) / teto["posicionamentos"], 1) * 100,
        "reativacoes": min(reativacoes / teto["reativacoes"], 1) * 100,
        "engajamento": max(0, min(float(eng), 100)),
    }


def calcular(anuncio, cfg, reativacoes=0, hoje=None):
    p = partes(anuncio, cfg, reativacoes, hoje)
    pesos = cfg["score"]["pesos"]
    total = sum(pesos.values()) or 1
    return round(sum(p[k] * pesos[k] for k in p) / total)


def leitura(score, cfg):
    if score >= cfg["score"]["vencedor"]:
        return "provável vencedor"
    if score >= cfg["score"]["validacao"]:
        return "em validação"
    return "provável teste"


def ranking(banco, cfg, hoje=None, **filtros):
    """Lista de (anuncio, score) do maior para o menor."""
    itens = []
    for a in banco.todos(**filtros):
        s = calcular(a, cfg, banco.reativacoes(a["id"]), hoje)
        itens.append((a, s))
    return sorted(itens, key=lambda x: x[1], reverse=True)
