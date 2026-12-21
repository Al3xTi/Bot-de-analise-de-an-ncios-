"""Análise de criativos, roteiros e relatório semanal com o Claude (API da Anthropic)."""
import base64
import json
import mimetypes
import os
import re
from pathlib import Path

import requests

from .score import dias_no_ar

MODELO_PADRAO = "claude-sonnet-5-5"
TIPOS_IMAGEM = {"image/jpeg", "image/png", "image/gif", "image/webp"}
LIMITE_IMAGEM = 4_500_000  # bytes


class ErroIA(Exception):
    pass


def _cliente():
    try:
        import anthropic
    except ImportError as e:
        raise ErroIA("Instale as dependências: pip install -r requirements.txt") from e
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise ErroIA("Falta ANTHROPIC_API_KEY no arquivo .env (crie em https://console.anthropic.com).")
    return anthropic.Anthropic()


def _imagem(origem):
    """Baixa uma URL ou lê um arquivo local e devolve o bloco de imagem para a API, ou None."""
    try:
        if re.match(r"https?://", origem):
            r = requests.get(origem, timeout=30)
            r.raise_for_status()
            dados, tipo = r.content, r.headers.get("content-type", "").split(";")[0]
        else:
            p = Path(origem)
            if not p.is_file():
                return None
            dados, tipo = p.read_bytes(), mimetypes.guess_type(p.name)[0] or ""
    except Exception as e:
        print(f"    imagem ignorada ({origem[:60]}…): {e}")
        return None
    if tipo not in TIPOS_IMAGEM or len(dados) > LIMITE_IMAGEM:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": tipo,
                                        "data": base64.b64encode(dados).decode()}}


def _json(texto):
    """Extrai o primeiro objeto JSON da resposta."""
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fim < 0:
        raise ErroIA(f"A IA não devolveu JSON: {texto[:200]}")
    return json.loads(texto[inicio:fim + 1])


def _perguntar(conteudo, max_tokens=2000):
    cli = _cliente()
    resp = cli.messages.create(
        model=os.getenv("CLAUDE_MODEL", MODELO_PADRAO),
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": conteudo}],
    )
    texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return _json(texto)


def descrever(a, score):
    return (f"Concorrente: {a['concorrente']}\nPlataforma: {a['plataforma']}\nFormato: {a.get('formato') or '-'}\n"
            f"Headline: {a.get('headline') or '-'}\nTexto: {(a.get('texto') or '-')[:1500]}\n"
            f"CTA: {a.get('cta') or '-'}\nOferta/preço: {a.get('oferta') or '-'}\n"
            f"Dias no ar: {dias_no_ar(a)} ({'ainda ativo' if a['ativo'] else 'pausado'})\n"
            f"Variações: {a.get('variacoes')}\nPosicionamentos: {', '.join(a.get('posicionamentos') or [])}\n"
            f"Engajamento (0-100): {a.get('engajamento') if a.get('engajamento') is not None else 'não informado'}\n"
            f"Score estimado: {score}/100\nComentários do público:\n{a.get('comentarios') or '(nenhum)'}")


def analisar(a, score, cfg):
    m = cfg["marca"]
    tipos = m["tipos_de_criativo"]
    imagens = [b for b in (_imagem(u) for u in (a.get("imagens") or [])[:4]) if b]
    pedido = (
        f"Você é analista de tráfego pago de e-commerce da {m['nome']} ({m['segmento']}). "
        f"Analise este anúncio de um CONCORRENTE.\n\n{descrever(a, score)}\n\n"
        f"{'As imagens anexas são o criativo (print ou capas de vídeo).' if imagens else 'Não há imagens; analise pelo texto.'}\n\n"
        f"Classifique o tipo em EXATAMENTE um destes: {json.dumps(tipos, ensure_ascii=False)}.\n"
        "Responda só com JSON, em português:\n"
        '{"tipo":"...","gancho":"o que prende nos 2 primeiros segundos","oferta":"condição comercial",'
        '"prova":"prova ou argumento técnico","cta":"chamada para ação",'
        '"objecoes":["até 4 dúvidas ou objeções do público"],'
        '"porque":"até 2 frases: por que provavelmente performa (ou não), usando os sinais do score",'
        f'"sugestao":"até 2 frases: como a {m["nome"]} pode usar esse padrão com uma prova real dela ({m["provas"]})"}}'
    )
    v = _perguntar(imagens + [{"type": "text", "text": pedido}])
    if v.get("tipo") not in tipos:
        v["tipo"] = next((t for t in tipos if t.split()[0].lower() in str(v.get("tipo", "")).lower()),
                         str(v.get("tipo", "Não identificado")))
    v["objecoes"] = [str(o) for o in (v.get("objecoes") or [])][:4]
    return v


def roteiro(a, score, cfg):
    m = cfg["marca"]
    ia = a.get("ia") or {}
    pedido = (
        f"Crie um roteiro de vídeo 9:16 da {m['nome'].upper()} inspirado no padrão vencedor deste anúncio de concorrente.\n\n"
        f"ANÚNCIO DE REFERÊNCIA\n{descrever(a, score)}\n"
        + (f"Análise: tipo {ia.get('tipo')}; gancho {ia.get('gancho')}; prova {ia.get('prova')}; "
           f"objeções {'; '.join(ia.get('objecoes') or [])}\n" if ia else "")
        + f"\nREGRAS\n- O vídeo é montado só com cenas de um catálogo pronto. Categorias permitidas em \"cena\": "
        f"{', '.join(m['cenas_do_catalogo'])}.\n{m['regras_de_roteiro']}\n- Provas reais disponíveis: {m['provas']}.\n"
        f"- Produtos da marca para escolher: {', '.join(m.get('produtos') or []) or 'kimono'}.\n"
        "- Se houver objeção do público, responda a ela em uma cena ou no CTA.\n\n"
        "Responda só com JSON:\n"
        '{"titulo":"headline em 2 frases","tipo":"tipo de criativo","cenas":[{"cena":"categoria","trecho":"0-2s",'
        '"duracao":2,"texto":"texto com *destaque*","destaque":"palavra ou null","velocidade":1.0}],'
        f'"card_final":{{"duracao":3,"oferta":"{m["oferta_padrao"]}","cta":"..."}},"legenda":"até 2 frases"}}'
    )
    v = _perguntar([{"type": "text", "text": pedido}], max_tokens=2500)
    cenas_ok = set(m["cenas_do_catalogo"])
    for c in v.get("cenas") or []:
        if c.get("cena") not in cenas_ok:
            c["cena"] = "close"
        if not c.get("destaque") or c["destaque"] == "null":
            achado = re.search(r"\*([^*]+)\*", c.get("texto", ""))
            c["destaque"] = achado.group(1) if achado else None
    v["referencia"] = {"concorrente": a["concorrente"], "anuncio": a.get("headline"), "score": score, "id": a["id"]}
    v["formato"] = "1080x1920"
    return v


def relatorio(top, novos, total, cfg):
    m = cfg["marca"]
    linhas = []
    for i, (a, s) in enumerate(top, 1):
        ia = a.get("ia") or {}
        linhas.append(f"#{i} score {s} | {a['concorrente']} | {a['plataforma']} | \"{a.get('headline')}\" | "
                      f"{dias_no_ar(a)} dias {'ativo' if a['ativo'] else 'pausado'} | {a.get('variacoes')} variações | "
                      f"oferta: {a.get('oferta') or '-'}"
                      + (f" | tipo: {ia.get('tipo')} | gancho: {ia.get('gancho')} | objeções: {'; '.join(ia.get('objecoes') or [])}" if ia else ""))
    pedido = (
        f"Você é analista de tráfego pago da {m['nome']} ({m['segmento']}). Escreva o relatório semanal de concorrentes "
        "a partir deste ranking (score estimado por dias no ar, variações, posicionamentos, reativações e engajamento).\n\n"
        f"TOP {len(top)}\n" + "\n".join(linhas) +
        f"\n\nAnúncios novos nos últimos 7 dias: {novos or 'nenhum'}\nTotal monitorado: {total}\n\n"
        "Use só os dados acima, sem inventar números. Responda só com JSON em português:\n"
        '{"resumo":"2 frases com a principal conclusão","padroes":["até 4"],"alertas":["até 4"],'
        f'"proximo_criativo":"o criativo que a {m["nome"]} deveria produzir esta semana, em 2 frases"}}'
    )
    return _perguntar([{"type": "text", "text": pedido}], max_tokens=1500)
