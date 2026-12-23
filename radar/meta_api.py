"""Coleta pela API oficial da Biblioteca de Anúncios da Meta (Graph API, endpoint ads_archive).

Desde o fim de 2026 a Biblioteca mostra anúncios comerciais veiculados no Brasil criados a partir de
22/10/2026. Este módulo usa a API oficial quando há META_ACCESS_TOKEN no .env e cai para a Apify
quando não há. Rode `python main.py testar-api` para ver se a API devolve anúncios comerciais do Brasil
com o seu token.

Como conseguir o token (uma vez):
1. Confirme sua identidade na Meta: https://www.facebook.com/ID
2. Crie um app em https://developers.facebook.com/apps (tipo "Empresa" ou "Outro").
3. No Graph API Explorer (https://developers.facebook.com/tools/explorer), escolha o app,
   gere um token de usuário e troque por um de longa duração.
4. Coloque o token em META_ACCESS_TOKEN no .env. Ele expira: gere outro quando a API responder erro 190.
"""
import os
import re
import time
from datetime import date

import requests

from .coletores import NOMES_POSICIONAMENTO, ErroColeta, ErroConfig, _data

CAMPOS = ",".join([
    "id", "page_id", "page_name", "ad_creation_time", "ad_delivery_start_time", "ad_delivery_stop_time",
    "ad_creative_bodies", "ad_creative_link_titles", "ad_creative_link_captions",
    "ad_creative_link_descriptions", "ad_snapshot_url", "publisher_platforms", "languages",
])


def _versao():
    return os.getenv("META_API_VERSION", "v23.0")


def _token():
    t = os.getenv("META_ACCESS_TOKEN")
    if not t:
        raise ErroConfig("Falta META_ACCESS_TOKEN no .env ou nos Secrets do GitHub. Veja como gerar no topo de radar/meta_api.py.")
    return t


def _get(params, url=None, tentativas=3):
    url = url or f"https://graph.facebook.com/{_versao()}/ads_archive"
    if not url.startswith("https://graph.facebook.com/"):
        raise ErroColeta("Endereço de paginação inesperado na resposta da API.")
    for n in range(tentativas):
        r = requests.get(url, params=params, timeout=60)
        dados = r.json() if r.headers.get("content-type", "").startswith(("application/json", "text/javascript")) else {}
        erro = dados.get("error") if isinstance(dados, dict) else None
        if r.ok and not erro:
            return dados
        codigo = (erro or {}).get("code")
        if codigo in (190, 10):  # token inválido ou sem permissão: não adianta repetir
            raise ErroConfig(f"API da Meta respondeu {r.status_code} (código {codigo}): {(erro or {}).get('message', '')}."
                             + (" O token expirou ou é inválido: gere outro." if codigo == 190 else
                                " Falta permissão: confirme sua identidade em facebook.com/ID e aceite os termos da API."))
        if codigo in (4, 17, 613) and n < tentativas - 1:  # limite de chamadas: espera e tenta de novo
            time.sleep(30 * (n + 1))
            continue
        msg = (erro or {}).get("message") or r.text[:300]
        dica = {190: " O token expirou ou é inválido: gere outro.",
                10: " Falta permissão: confirme sua identidade em facebook.com/ID e aceite os termos da API.",
                100: " Parâmetro recusado: pode ser que a API ainda não libere anúncios comerciais do Brasil."}.get(codigo, "")
        raise ErroColeta(f"API da Meta respondeu {r.status_code} (código {codigo}): {msg}.{dica}")
    raise ErroColeta("API da Meta sem resposta depois de várias tentativas.")


def buscar(cfg, page_ids=None, termos=None, limite=100, apenas_ativos=False):
    """Busca anúncios no Brasil de todas as categorias. Devolve a lista crua da API."""
    params = {
        "access_token": _token(),
        "ad_reached_countries": "['BR']",
        "ad_type": "ALL",
        "ad_active_status": "ACTIVE" if apenas_ativos else "ALL",
        "fields": CAMPOS,
        "limit": min(limite, 100),
    }
    if page_ids:
        params["search_page_ids"] = ",".join(str(p) for p in page_ids[:10])
    elif termos:
        params["search_terms"] = termos
    else:
        raise ErroColeta("Informe page_ids ou termos para a busca.")
    itens, url = [], None
    while len(itens) < limite:
        dados = _get(None if url else params, url)
        itens += dados.get("data", [])
        url = (dados.get("paging") or {}).get("next")
        if not url:
            break
    return itens[:limite]


def normalizar(item, concorrente):
    corpo = " ".join(item.get("ad_creative_bodies") or [])
    titulo = (item.get("ad_creative_link_titles") or [""])[0] or corpo.split("\n")[0][:120]
    fim = _data(item.get("ad_delivery_stop_time"))
    hoje = date.today().isoformat()
    ativo = not fim or fim >= hoje
    return {
        "id": f"meta:{item['id']}",
        "plataforma": "Meta",
        "concorrente": concorrente,
        "headline": titulo,
        "texto": corpo,
        "formato": "",
        "cta": "",
        "link": f"https://www.facebook.com/ads/library/?id={item['id']}",  # o ad_snapshot_url leva o token: fica fora
        "oferta": "",
        "inicio": _data(item.get("ad_delivery_start_time")) or _data(item.get("ad_creation_time")) or hoje,
        "fim": None if ativo else fim,
        "ativo": ativo,
        "variacoes": max(1, len(item.get("ad_creative_bodies") or []) or 1),
        "posicionamentos": [NOMES_POSICIONAMENTO.get(str(p).upper(), str(p).title())
                            for p in item.get("publisher_platforms") or []],
        "engajamento": None,
        "imagens": [],
        "comentarios": "",
        "bruto": {k: v for k, v in item.items() if k != "ad_snapshot_url"},
    }


def _page_id(concorrente):
    achado = re.search(r"view_all_page_id=(\d+)", concorrente.get("meta_url") or "")
    return achado.group(1) if achado else None


def coletar(concorrente, cfg):
    """Coleta pela página do concorrente; sem página, busca pelo nome e fica com os anúncios dessa página."""
    c = cfg["coleta"]
    pid = _page_id(concorrente)
    if pid:
        itens = buscar(cfg, page_ids=[pid], limite=c["anuncios_por_concorrente"], apenas_ativos=c.get("apenas_ativos"))
    else:
        nome = concorrente["nome"]
        itens = buscar(cfg, termos=nome, limite=c["anuncios_por_concorrente"], apenas_ativos=c.get("apenas_ativos"))
        alvo = re.sub(r"[^a-z0-9]", "", nome.lower().replace("ū", "u"))
        itens = [i for i in itens if alvo and alvo in re.sub(r"[^a-z0-9]", "", str(i.get("page_name", "")).lower())]
    return [normalizar(i, concorrente["nome"]) for i in itens]


def testar(cfg):
    """Diagnóstico: confere token, cobertura do Brasil e campos devolvidos. Não grava nada."""
    print(f"API da Biblioteca de Anúncios ({_versao()})")
    try:
        _token()
    except ErroColeta as e:
        print(f"  ✗ {e}")
        return False
    print("  ✓ token encontrado no .env")
    ok = True
    for termo in ("kimono", "jiu jitsu"):
        try:
            itens = buscar(cfg, termos=termo, limite=25)
        except ErroColeta as e:
            print(f"  ✗ busca \"{termo}\" no Brasil: {e}")
            return False
        print(f"  ✓ busca \"{termo}\" no Brasil, todos os anúncios: {len(itens)} resultados")
        if itens:
            novos = [i for i in itens if (_data(i.get("ad_creation_time")) or "") >= "2026-10-22"]
            paginas = sorted({str(i.get("page_name")) for i in itens})[:8]
            print(f"    criados a partir de 22/10/2026: {len(novos)}")
            print(f"    páginas: {', '.join(paginas)}")
            campos = sorted({k for i in itens for k in i})
            print(f"    campos devolvidos: {', '.join(campos)}")
        else:
            ok = False
    concs = [c for c in cfg["concorrentes"] if _page_id(c)]
    for conc in concs[:3]:
        try:
            print(f"  ✓ {conc['nome']}: {len(coletar(conc, cfg))} anúncios pela página")
        except ErroColeta as e:
            print(f"  ✗ {conc['nome']}: {e}")
    if not concs:
        print("  · nenhum concorrente com meta_url ainda; rode 'coletar' para descobrir as páginas")
    print("Resultado:", "a API devolve anúncios comerciais do Brasil." if ok else
          "a API não devolveu anúncios comerciais do Brasil; o bot continua usando a Apify.")
    return ok
