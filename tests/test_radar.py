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
    alto = calcular(anuncio(inicio="2024-01-01", engajamento=100), CFG, reativacoes=2, hoje=HOJE, grupo=[10, 20, 1083])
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
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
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


def test_api_oficial_meta(tmp_path, monkeypatch):
    from radar import meta_api
    monkeypatch.setenv("META_ACCESS_TOKEN", "teste")
    monkeypatch.chdir(tmp_path)
    pedidos = []
    pagina = {"data": [{"id": "111", "page_id": "999", "page_name": "KVRA Oficial", "ad_creation_time": "2026-11-02",
                        "ad_delivery_start_time": "2026-11-03", "ad_creative_bodies": ["Kimono novo", "Kimono novo 2"],
                        "ad_creative_link_titles": ["Gold Preto"], "publisher_platforms": ["facebook", "instagram"],
                        "ad_snapshot_url": "https://www.facebook.com/ads/archive/render_ad/?id=111&access_token=teste"},
                       {"id": "222", "page_id": "555", "page_name": "Outra Marca", "ad_delivery_start_time": "2026-11-05"}]}
    monkeypatch.setattr(meta_api, "_get", lambda params, url=None: pedidos.append(params) or pagina)
    lote = coletores.coletar_meta({"nome": "KVRA", "meta_url": ""}, CFG)
    assert pedidos[0]["ad_reached_countries"] == "['BR']" and pedidos[0]["ad_type"] == "ALL"
    assert [a["id"] for a in lote] == ["meta:111"]  # sem página, filtra pelo nome
    a = lote[0]
    assert a["headline"] == "Gold Preto" and a["variacoes"] == 2 and a["posicionamentos"] == ["Facebook", "Instagram"]
    assert "access_token" not in a["link"] and "ad_snapshot_url" not in a["bruto"]
    assert "view_all_page_id=999" in (tmp_path / "dados" / "paginas_descobertas.txt").read_text(encoding="utf-8")


def test_score_novo():
    from radar.score import partes
    # escala logarítmica: 60 dias ≈ 70 e 3 anos > 60 dias
    p60 = partes(anuncio(inicio="2026-10-20"), CFG, hoje=HOJE)
    p3a = partes(anuncio(inicio="2023-08-29"), CFG, hoje=HOJE)
    assert 65 <= p60["dias"] <= 75 and p3a["dias"] == 100
    # sem engajamento e sem grupo, esses sinais ficam fora da conta
    assert p60["engajamento"] is None and p60["relativo"] is None
    com = calcular(anuncio(inicio="2026-10-20", engajamento=0), CFG, hoje=HOJE)
    sem = calcular(anuncio(inicio="2026-10-20"), CFG, hoje=HOJE)
    assert sem > com
    # ativo conta os dias só até a última conferência
    assert dias_no_ar(anuncio(inicio="2026-12-01", conferido="2026-12-10"), HOJE) == 10


def test_juntar_versoes():
    base = {"plataforma": "Meta", "concorrente": "X", "ativo": True, "fim": None, "posicionamentos": ["Facebook"], "imagens": []}
    a = dict(base, id="meta:1", inicio="2026-11-05", variacoes=1, bruto={"collationId": "c1"})
    b = dict(base, id="meta:2", inicio="2026-11-01", variacoes=3, posicionamentos=["Instagram"], bruto={"collationId": "c1"})
    c = dict(base, id="meta:3", inicio="2026-11-02", variacoes=1, bruto={})
    r = {x["id"]: x for x in coletores.juntar_versoes([a, b, c])}
    assert set(r) == {"meta:2", "meta:3"}
    assert r["meta:2"]["variacoes"] == 3 and r["meta:2"]["posicionamentos"] == ["Facebook", "Instagram"]


def test_pausa_so_com_coleta_completa(tmp_path, monkeypatch):
    import argparse
    from radar import cli
    banco = Banco(str(tmp_path / "t.db"))
    for i in range(10):
        banco.salvar(anuncio(id=f"meta:{i}", concorrente="X"))
    cfg = dict(CFG, concorrentes=[{"nome": "X"}])
    poucos = [anuncio(id="meta:0", concorrente="X")]
    monkeypatch.setattr(cli.coletores, "coletar_meta", lambda c, g: poucos)
    monkeypatch.setattr(cli.coletores, "coletar_tiktok", lambda c, g: [])
    novos, pausados, falhas = cli.cmd_coletar(banco, cfg, argparse.Namespace())
    assert pausados == [] and falhas and len(banco.todos(apenas_ativos=True)) == 10
    muitos = [anuncio(id=f"meta:{i}", concorrente="X") for i in range(9)]
    monkeypatch.setattr(cli.coletores, "coletar_meta", lambda c, g: muitos)
    novos, pausados, falhas = cli.cmd_coletar(banco, cfg, argparse.Namespace())
    assert pausados == ["meta:9"]


def test_backup(tmp_path):
    from radar import cli
    db = tmp_path / "radar.db"
    Banco(str(db))
    assert cli.fazer_backup(str(db), CFG).exists()
    assert cli.fazer_backup(str(db), CFG) is None  # já tem backup recente


def test_exportar_para_o_site(tmp_path, monkeypatch):
    import argparse, json as js
    from radar import cli
    monkeypatch.setattr(cli, "RAIZ", tmp_path)
    banco = Banco(str(tmp_path / "t.db"))
    for a in coletores.importar_csv(RAIZ / "dados" / "referencias_2026-12-21.csv")[:2]:
        banco.salvar(a)
    for a in coletores.importar_csv(RAIZ / "dados" / "mercadolivre_2026-12-21.csv")[:1]:
        banco.salvar(a)
    arq = cli.cmd_exportar(banco, CFG, argparse.Namespace())
    dados = js.loads(arq.read_text(encoding="utf-8"))
    ids = {x["id"] for x in dados["anuncios"]}
    assert "ref-815556990159016" in ids and "ml-koral-mkm3" in ids
    x = dados["anuncios"][0]
    assert {"conc", "plat", "head", "ini", "vars", "pos", "eng", "conferido"} <= set(x)


def test_renderizar(tmp_path):
    from radar import cli
    rot = tmp_path / "r.json"
    rot.write_text("{}", encoding="utf-8")
    cfg = dict(CFG, motor_video={"comando": 'python -c "import sys; open(sys.argv[1],\'w\').write(\'x\')" "{video}"'})
    assert cli.renderizar(rot, cfg).exists()
    assert cli.renderizar(rot, dict(CFG, motor_video={"comando": ""})) is None


def test_sem_chave_nao_fica_tentando(tmp_path, monkeypatch):
    import argparse, time as t
    from radar import cli
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(cli.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("não devia esperar")))
    banco = Banco(str(tmp_path / "t.db"))
    cfg = dict(CFG, concorrentes=[{"nome": "A", "meta_anuncios": ["https://www.facebook.com/ads/library/?id=1"]},
                                  {"nome": "B", "meta_anuncios": ["https://www.facebook.com/ads/library/?id=2"]}])
    novos, pausados, falhas = cli.cmd_coletar(banco, cfg, argparse.Namespace())
    assert len(falhas) == 1 and "APIFY_TOKEN" in falhas[0]
