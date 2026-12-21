import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from radar import coletores, relatorio
from radar.alertas import detectar
from radar.db import Banco
from radar.score import calcular, dias_no_ar, ranking

RAIZ = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((RAIZ / "config.yaml").read_text(encoding="utf-8"))
HOJE = date(2026, 12, 18)


def anuncio(**kw):
    base = {"id": "meta:1", "plataforma": "Meta", "concorrente": "X", "inicio": "2026-10-01", "fim": None,
            "ativo": True, "variacoes": 6, "posicionamentos": ["Facebook", "Instagram", "Messenger"], "engajamento": None}
    base.update(kw)
    return base


def test_dias_no_ar():
    assert dias_no_ar(anuncio(inicio="2026-12-18"), HOJE) == 1
    assert dias_no_ar(anuncio(inicio="2026-12-01", fim="2026-12-10"), HOJE) == 10


def test_score_maximo_e_minimo():
    alto = calcular(anuncio(engajamento=100), CFG, reativacoes=2, hoje=HOJE)
    baixo = calcular(anuncio(inicio="2026-12-18", variacoes=1, posicionamentos=["Facebook"], engajamento=0), CFG, hoje=HOJE)
    assert alto == 100
    assert baixo < 20


def test_normalizar_meta():
    item = {"adArchiveID": "123", "isActive": True, "startDateFormatted": "2026-11-01T07:00:00.000Z",
            "collationCount": 4, "publisherPlatform": ["FACEBOOK", "INSTAGRAM"],
            "snapshot": {"body": {"text": "Kimono novo\nTexto"}, "displayFormat": "VIDEO",
                         "videos": [{"videoPreviewImageUrl": "https://x/capa.jpg"}]}}
    a = coletores.normalizar_meta(item, "Marca X")
    assert a["id"] == "meta:123" and a["inicio"] == "2026-11-01" and a["variacoes"] == 4
    assert a["posicionamentos"] == ["Facebook", "Instagram"] and a["imagens"] == ["https://x/capa.jpg"]
    assert a["headline"] == "Kimono novo" and a["formato"] == "Vídeo"


def test_importar_e_relatorio(tmp_path):
    banco = Banco(str(tmp_path / "t.db"))
    lote = coletores.importar_csv(RAIZ / "dados" / "exemplo_anuncios.csv")
    assert len(lote) == 10
    for a in lote:
        banco.salvar(a)
    r = ranking(banco, CFG)
    assert r[0][1] >= r[-1][1]
    caminho = relatorio.gerar(r, detectar(banco, r, CFG), None, CFG, pasta=str(tmp_path))
    assert caminho.exists() and "Radar de" in caminho.read_text(encoding="utf-8")


def test_reativacao_e_alerta(tmp_path):
    banco = Banco(str(tmp_path / "t.db"))
    a = anuncio(variacoes=2)
    banco.salvar(a)
    banco.registrar_dia(a["id"], True, 2, 40, dia="2026-12-15")
    banco.registrar_dia(a["id"], False, 2, 40, dia="2026-12-16")
    banco.registrar_dia(a["id"], True, 2, 40, dia="2026-12-17")
    assert banco.reativacoes(a["id"]) == 1
    banco.salvar(anuncio(variacoes=5))
    r = ranking(banco, CFG)
    tipos = [k for k, _ in detectar(banco, r, CFG)]
    assert "escalando" in tipos


def test_referencias_e_coleta_por_anuncio(tmp_path, monkeypatch):
    lote = coletores.importar_csv(RAIZ / "dados" / "referencias_2026-12-21.csv")
    assert len(lote) == 27 and lote[0]["id"] == "meta:815556990159016"
    chamadas = []
    item = {"adArchiveID": "815556990159016", "pageID": "999", "pageName": "Vouk", "isActive": True,
            "startDateFormatted": "2023-08-29T07:00:00.000Z", "snapshot": {"body": {"text": "x"}}}
    monkeypatch.setattr(coletores, "_apify", lambda ator, entrada: chamadas.append(entrada) or [item])
    monkeypatch.chdir(tmp_path)
    conc = {"nome": "Voūk", "meta_url": "", "meta_anuncios": ["https://www.facebook.com/ads/library/?id=815556990159016"]}
    r = coletores.coletar_meta(conc, CFG)
    assert r[0]["id"] == lote[0]["id"]  # a coleta casa com o anúncio importado do CSV
    assert chamadas[0]["startUrls"][0]["url"].endswith("815556990159016")
    assert "view_all_page_id=999" in (tmp_path / "dados" / "paginas_descobertas.txt").read_text(encoding="utf-8")


def test_config_e_csv_mercadolivre():
    nomes = {c["nome"]: c for c in CFG["concorrentes"]}
    assert nomes["Voūk"]["tiktok_conta"] == "voukbrasil" and "Akira" in nomes and "Dragão" in nomes
    lote = coletores.importar_csv(RAIZ / "dados" / "mercadolivre_2026-12-21.csv")
    assert len(lote) == 12 and all(a["plataforma"] == "Mercado Livre" for a in lote)
