"""Score de performance de 0 a 100, estimado por sinais públicos.

Sinais (cada um de 0 a 100):
- dias: tempo no ar em escala logarítmica até `teto.dias` (365 por padrão): 7 dias ≈ 35, 30 ≈ 58,
  60 ≈ 70, 180 ≈ 88, 365 = 100. Assim um anúncio de 3 anos vale mais que um de 2 meses.
- relativo: quanto o anúncio dura em comparação com os outros do mesmo anunciante (percentil).
  Só entra quando o anunciante tem pelo menos 3 anúncios no banco.
- variacoes, posicionamentos, reativacoes: proporção do teto.
- engajamento: só entra quando a plataforma informa. Sem dado, o peso é redistribuído.
"""
import math
from datetime import date


def dias_no_ar(anuncio, hoje=None):
    """Do início até o fim; se ainda ativo, até a última conferência (ou hoje, se não houver)."""
    hoje = hoje or date.today()
    inicio = date.fromisoformat(anuncio["inicio"])
    ate = anuncio.get("fim") or anuncio.get("conferido") or anuncio.get("atualizado_em")
    fim = min(date.fromisoformat(ate), hoje) if ate else hoje
    return max(1, (fim - inicio).days + 1)


def _escala_dias(d, teto):
    return min(math.log1p(d) / math.log1p(teto), 1) * 100


def _percentil(valor, grupo):
    if len(grupo) < 3:
        return None
    abaixo = sum(1 for g in grupo if g < valor) + 0.5 * (sum(1 for g in grupo if g == valor) - 1)
    return max(0.0, min(100.0, abaixo / (len(grupo) - 1) * 100))


def partes(anuncio, cfg, reativacoes=0, hoje=None, grupo=None):
    """Cada sinal convertido para 0 a 100. Sinais sem dado vêm como None e ficam fora da conta."""
    teto = cfg["score"]["teto"]
    d = dias_no_ar(anuncio, hoje)
    eng = anuncio.get("engajamento")
    return {
        "dias": _escala_dias(d, teto["dias"]),
        "relativo": _percentil(d, grupo) if grupo else None,
        "variacoes": min((anuncio.get("variacoes") or 1) / teto["variacoes"], 1) * 100,
        "posicionamentos": min(len(anuncio.get("posicionamentos") or []) / teto["posicionamentos"], 1) * 100,
        "reativacoes": min(reativacoes / teto["reativacoes"], 1) * 100,
        "engajamento": None if eng is None else max(0, min(float(eng), 100)),
    }


def calcular(anuncio, cfg, reativacoes=0, hoje=None, grupo=None):
    p = partes(anuncio, cfg, reativacoes, hoje, grupo)
    pesos = cfg["score"]["pesos"]
    usados = {k: v for k, v in p.items() if v is not None and pesos.get(k)}
    total = sum(pesos[k] for k in usados) or 1
    return round(sum(v * pesos[k] for k, v in usados.items()) / total)


def leitura(score, cfg):
    if score >= cfg["score"]["vencedor"]:
        return "provável vencedor"
    if score >= cfg["score"]["validacao"]:
        return "em validação"
    return "provável teste"


def grupos_por_anunciante(anuncios, hoje=None):
    g = {}
    for a in anuncios:
        g.setdefault(a["concorrente"].lower(), []).append(dias_no_ar(a, hoje))
    return g


def ranking(banco, cfg, hoje=None, **filtros):
    """Lista de (anuncio, score) do maior para o menor."""
    todos = banco.todos()
    grupos = grupos_por_anunciante(todos, hoje)
    itens = []
    for a in banco.todos(**filtros) if filtros and any(filtros.values()) else todos:
        s = calcular(a, cfg, banco.reativacoes(a["id"]), hoje, grupos.get(a["concorrente"].lower()))
        itens.append((a, s))
    return sorted(itens, key=lambda x: x[1], reverse=True)
