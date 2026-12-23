"""Coletores de anúncios: Meta (via Apify), TikTok (via Apify) e importação de CSV.

A Meta não libera anúncios comerciais do Brasil na API oficial, então a coleta usa um ator
da Apify (https://apify.com) que lê a Biblioteca de Anúncios. É preciso um APIFY_TOKEN no .env.
Cada resposta original fica gravada no campo "bruto" para você conferir o mapeamento.
"""
import csv
import hashlib
import math
import os
from datetime import date, datetime, timezone

import requests

APIFY_URL = "https://api.apify.com/v2/acts/{ator}/run-sync-get-dataset-items"
NOMES_POSICIONAMENTO = {
    "FACEBOOK": "Facebook", "INSTAGRAM": "Instagram", "MESSENGER": "Messenger",
    "AUDIENCE_NETWORK": "Audience Network", "THREADS": "Threads",
}


class ErroColeta(Exception):
    pass


class ErroConfig(ErroColeta):
    """Problema de configuração (chave faltando): não adianta tentar de novo."""


# ---------------------------------------------------------------- utilidades
def _g(obj, *caminhos, padrao=None):
    """Lê o primeiro caminho que existir: _g(x, 'snapshot.title', 'title')."""
    for caminho in caminhos:
        atual = obj
        for parte in caminho.split("."):
            if isinstance(atual, dict) and atual.get(parte) not in (None, "", []):
                atual = atual[parte]
            else:
                atual = None
                break
        if atual is not None:
            return atual
    return padrao


def _data(valor):
    """Aceita timestamp Unix, ISO ou AAAA-MM-DD e devolve AAAA-MM-DD."""
    if valor in (None, ""):
        return None
    if isinstance(valor, (int, float)):
        if valor > 1e12:  # milissegundos
            valor /= 1000
        return datetime.fromtimestamp(valor, tz=timezone.utc).date().isoformat()
    texto = str(valor).strip()
    if texto.isdigit():
        return _data(int(texto))
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(texto[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _apify(ator, entrada, timeout=600):
    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise ErroConfig("Falta APIFY_TOKEN no .env ou nos Secrets do GitHub (crie a conta em https://apify.com).")
    r = requests.post(APIFY_URL.format(ator=ator), params={"token": token}, json=entrada, timeout=timeout)
    if r.status_code >= 400:
        raise ErroColeta(f"Apify respondeu {r.status_code}: {r.text[:300]}")
    itens = r.json()
    if not isinstance(itens, list):
        raise ErroColeta(f"Resposta inesperada da Apify: {str(itens)[:300]}")
    return itens


# ---------------------------------------------------------------- Meta
def normalizar_meta(item, concorrente):
    snap = item.get("snapshot") or {}
    corpo = _g(snap, "body.text", "body") or ""
    if isinstance(corpo, dict):
        corpo = corpo.get("text", "")
    titulo = _g(snap, "title", "linkDescription") or (corpo.split("\n")[0][:120] if corpo else "")
    ativo = bool(item.get("isActive", True))
    inicio = _data(_g(item, "startDateFormatted", "startDate", "start_date")) or date.today().isoformat()
    fim = None if ativo else _data(_g(item, "endDateFormatted", "endDate", "end_date"))
    plataformas = item.get("publisherPlatform") or item.get("publisher_platforms") or []
    imagens = []
    for img in snap.get("images") or []:
        u = _g(img, "originalImageUrl", "resizedImageUrl", "url") if isinstance(img, dict) else img
        if u:
            imagens.append(u)
    for vid in snap.get("videos") or []:
        u = _g(vid, "videoPreviewImageUrl") if isinstance(vid, dict) else None
        if u:
            imagens.append(u)
    for card in snap.get("cards") or []:
        u = _g(card, "originalImageUrl", "resizedImageUrl", "videoPreviewImageUrl")
        if u:
            imagens.append(u)
    formato = {"VIDEO": "Vídeo", "IMAGE": "Estático", "CAROUSEL": "Carrossel", "DCO": "Dinâmico",
               "DPA": "Catálogo"}.get(str(snap.get("displayFormat", "")).upper(), snap.get("displayFormat") or "")
    preco = _g(item, "ecommerceData.offers.price")
    id_orig = str(_g(item, "adArchiveID", "adArchiveId", "adId", "id") or hashlib.md5(corpo.encode()).hexdigest()[:12])
    return {
        "id": f"meta:{id_orig}",
        "plataforma": "Meta",
        "concorrente": concorrente,
        "headline": titulo,
        "texto": corpo,
        "formato": formato,
        "cta": snap.get("ctaText") or "",
        "link": snap.get("linkUrl") or "",
        "oferta": f"R$ {preco}" if preco else "",
        "inicio": inicio,
        "fim": fim,
        "ativo": ativo,
        "variacoes": int(_g(item, "collationCount", padrao=1) or 1),
        "posicionamentos": [NOMES_POSICIONAMENTO.get(str(p).upper(), str(p).title()) for p in plataformas],
        "engajamento": None,  # a Meta não informa
        "imagens": imagens[:6],
        "comentarios": "",
        "bruto": item,
    }


def coletar_meta(concorrente, cfg):
    """Escolhe a fonte: API oficial da Meta (com META_ACCESS_TOKEN) ou Apify. Veja coleta.fonte_meta no config."""
    fonte = cfg["coleta"].get("fonte_meta", "auto")
    if fonte == "api" or (fonte == "auto" and os.getenv("META_ACCESS_TOKEN")):
        from . import meta_api
        lote = meta_api.coletar(concorrente, cfg)
        if not (concorrente.get("meta_url") or ""):
            _registrar_paginas(concorrente["nome"], [{"pageID": a["bruto"].get("page_id"), "pageName": a["bruto"].get("page_name")} for a in lote])
        return lote
    return coletar_meta_apify(concorrente, cfg)


def coletar_meta_apify(concorrente, cfg):
    """Coleta pela página do concorrente (meta_url) ou, se não houver, pelos links de anúncios (meta_anuncios)."""
    url = concorrente.get("meta_url") or ""
    urls = [url] if url and "COLOQUE" not in url else [u for u in concorrente.get("meta_anuncios") or [] if u]
    if not urls:
        return []
    c = cfg["coleta"]
    entrada = {
        # Nomes de campo do ator apify/facebook-ads-scraper. Se usar outro ator, ajuste aqui.
        "startUrls": [{"url": u} for u in urls],
        "resultsLimit": c["anuncios_por_concorrente"],
        "activeStatus": "active" if c.get("apenas_ativos") else "",
    }
    itens = [i for i in _apify(c["apify_ator_meta"], entrada) if isinstance(i, dict)]
    if not url:
        _registrar_paginas(concorrente["nome"], itens)
    return juntar_versoes([normalizar_meta(i, concorrente["nome"]) for i in itens])


def juntar_versoes(anuncios):
    """Versões do mesmo criativo (mesmo collationId) viram um anúncio só.

    Fica o anúncio mais antigo do grupo; variacoes = o maior entre collationCount e o tamanho do grupo;
    ativo se qualquer versão estiver ativa.
    """
    grupos, soltos = {}, []
    for a in anuncios:
        chave = (a.get("bruto") or {}).get("collationId") or (a.get("bruto") or {}).get("collation_id")
        (grupos.setdefault(str(chave), []) if chave else soltos).append(a)
    saida = list(soltos)
    for grupo in grupos.values():
        grupo.sort(key=lambda x: x["inicio"])
        base = dict(grupo[0])
        base["variacoes"] = max(len(grupo), *(g.get("variacoes") or 1 for g in grupo))
        base["ativo"] = any(g["ativo"] for g in grupo)
        base["fim"] = None if base["ativo"] else max((g["fim"] for g in grupo if g.get("fim")), default=None)
        base["posicionamentos"] = sorted({p for g in grupo for p in g.get("posicionamentos") or []})
        base["imagens"] = [u for g in grupo for u in g.get("imagens") or []][:6]
        saida.append(base)
    return saida


def _registrar_paginas(nome, itens, arquivo="dados/paginas_descobertas.txt"):
    """Anota o link da página de cada concorrente achado a partir de um anúncio, para colar no meta_url."""
    paginas = {}
    for i in itens:
        pid = _g(i, "pageID", "pageId")
        if pid:
            paginas[str(pid)] = _g(i, "pageName", "snapshot.pageName") or nome
    if not paginas:
        return
    from pathlib import Path
    Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
    with open(arquivo, "a", encoding="utf-8") as f:
        for pid, pnome in paginas.items():
            link = ("https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=ALL"
                    f"&view_all_page_id={pid}")
            f.write(f"{date.today().isoformat()} | {nome} | página: {pnome} | meta_url: \"{link}\"\n")
            print(f"    página descoberta para {nome} ({pnome}): {link}")


# ---------------------------------------------------------------- TikTok
def _eng_tiktok(item):
    """Converte CTR ou curtidas do TikTok para 0 a 100."""
    ctr = _g(item, "ctr", "ctr_rank", "metrics.ctr")
    if isinstance(ctr, str) and "%" in ctr:  # "Top 25%"
        try:
            return max(0.0, 100 - float(ctr.lower().replace("top", "").replace("%", "").strip()))
        except ValueError:
            pass
    if isinstance(ctr, (int, float)):
        taxa = ctr if ctr <= 1 else ctr / 100
        return min(taxa / 0.03, 1) * 100  # CTR de 3% ou mais = 100
    likes = _g(item, "like", "likes", "metrics.likes", "digg_count")
    if isinstance(likes, (int, float)) and likes >= 0:
        return min(math.log10(likes + 1) / 5, 1) * 100  # 100 mil curtidas = 100
    return None


def normalizar_tiktok(item, concorrente):
    titulo = _g(item, "ad_title", "title", "caption", "desc") or ""
    id_orig = str(_g(item, "id", "ad_id", "material_id") or hashlib.md5(titulo.encode()).hexdigest()[:12])
    capa = _g(item, "video_info.cover", "cover", "thumbnail", "video_cover")
    return {
        "id": f"tiktok:{id_orig}",
        "plataforma": "TikTok",
        "concorrente": _g(item, "brand_name", "brand") or concorrente,
        "headline": titulo[:120],
        "texto": titulo,
        "formato": "Vídeo 9:16",
        "cta": _g(item, "cta", "call_to_action") or "",
        "link": _g(item, "landing_page", "landingPage") or "",
        "oferta": "",
        "inicio": _data(_g(item, "first_shown_date", "start_date", "create_time")) or date.today().isoformat(),
        "fim": None,
        "ativo": True,
        "variacoes": 1,
        "posicionamentos": ["TikTok"],
        "engajamento": _eng_tiktok(item),
        "imagens": [capa] if capa else [],
        "comentarios": "",
        "bruto": item,
    }


def coletar_tiktok(concorrente, cfg):
    c = cfg["coleta"]
    busca = concorrente.get("tiktok_busca") or concorrente.get("tiktok_conta")
    if not c.get("apify_ator_tiktok") or not busca:
        return []
    entrada = {"keyword": busca, "country": c.get("tiktok_pais", "BR"), "maxItems": c["anuncios_por_concorrente"]}
    itens = _apify(c["apify_ator_tiktok"], entrada)
    return [normalizar_tiktok(i, concorrente["nome"]) for i in itens if isinstance(i, dict)]


# ---------------------------------------------------------------- CSV
COLUNAS_CSV = ["id", "plataforma", "concorrente", "headline", "texto", "formato", "inicio", "fim",
               "variacoes", "posicionamentos", "engajamento", "oferta", "link", "imagem", "comentarios"]


def importar_csv(caminho):
    """Lê anúncios cadastrados à mão (qualquer plataforma). Veja dados/exemplo_anuncios.csv."""
    anuncios = []
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        amostra = f.read(2048)
        f.seek(0)
        sep = ";" if amostra.count(";") > amostra.count(",") else ","
        for n, linha in enumerate(csv.DictReader(f, delimiter=sep), start=2):
            linha = {k.strip().lower(): (v or "").strip() for k, v in linha.items() if isinstance(k, str) and isinstance(v, (str, type(None)))}
            if not linha.get("concorrente") or not linha.get("inicio"):
                print(f"  linha {n} ignorada: falta concorrente ou início")
                continue
            inicio = _data(linha["inicio"])
            if not inicio:
                print(f"  linha {n} ignorada: data de início inválida ({linha['inicio']})")
                continue
            fim = _data(linha.get("fim"))
            plataforma = linha.get("plataforma") or "Meta"
            base = linha.get("id") or hashlib.md5(
                f"{linha['concorrente']}|{linha.get('headline')}|{inicio}".encode()).hexdigest()[:12]
            eng = linha.get("engajamento")
            anuncios.append({
                "id": f"{plataforma.lower().replace(' ', '')}:{base}",
                "plataforma": plataforma,
                "concorrente": linha["concorrente"],
                "headline": linha.get("headline", ""),
                "texto": linha.get("texto", ""),
                "formato": linha.get("formato", ""),
                "cta": "",
                "link": linha.get("link", ""),
                "oferta": linha.get("oferta", ""),
                "inicio": inicio,
                "fim": fim,
                "ativo": not fim,
                "variacoes": int(float(linha.get("variacoes") or 1)),
                "posicionamentos": [p.strip() for p in (linha.get("posicionamentos") or "Feed").split("|") if p.strip()],
                "engajamento": float(eng.replace(",", ".")) if eng else None,
                "imagens": [linha["imagem"]] if linha.get("imagem") else [],
                "comentarios": "\n".join(c.strip() for c in (linha.get("comentarios") or "").split("|") if c.strip()),
                "bruto": linha,
            })
    return anuncios
