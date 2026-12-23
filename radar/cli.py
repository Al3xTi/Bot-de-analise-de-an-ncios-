"""Linha de comando do Radar de concorrentes. Rode: python main.py --help"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from datetime import date, timedelta
from pathlib import Path

import yaml
from dotenv import load_dotenv

from . import alertas as al
from . import coletores, ia, relatorio
from .db import Banco
from .score import calcular, dias_no_ar, leitura, ranking

RAIZ = Path(__file__).resolve().parent.parent


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f)


def salvar_lote(banco, cfg, anuncios):
    novos = []
    for a in anuncios:
        if banco.salvar(a):
            novos.append(a["id"])
        salvo = banco.um(a["id"])
        banco.registrar_dia(a["id"], salvo["ativo"], salvo["variacoes"],
                            calcular(salvo, cfg, banco.reativacoes(a["id"])))
    return novos


# ---------------------------------------------------------------- comandos
def _coletar_com_tentativas(func, conc, cfg):
    tentativas = max(1, int(cfg["coleta"].get("tentativas", 2)))
    for n in range(1, tentativas + 1):
        try:
            return func(conc, cfg), None
        except coletores.ErroConfig as e:
            raise
        except coletores.ErroColeta as e:
            if n == tentativas:
                return None, str(e)
            print(f"  {conc['nome']}: falhou ({e}); nova tentativa em 30 s")
            time.sleep(30)


def cmd_coletar(banco, cfg, args):
    novos, pausados, falhas = [], [], []
    minimo = float(cfg["coleta"].get("cobertura_minima_pausa", 0.8))
    desligadas = {}
    for conc in cfg["concorrentes"]:
        for nome, func in (("Meta", coletores.coletar_meta), ("TikTok", coletores.coletar_tiktok)):
            if nome in desligadas:
                continue
            try:
                lote, erro = _coletar_com_tentativas(func, conc, cfg)
            except coletores.ErroConfig as e:
                desligadas[nome] = str(e)
                print(f"  {nome}: coleta desligada nesta rodada. {e}")
                falhas.append(f"{nome}: {e}")
                continue
            if erro:
                print(f"  {conc['nome']} · {nome}: {erro}")
                falhas.append(f"{conc['nome']} · {nome}: {erro}")
                continue
            if not lote:
                continue
            ativos_antes = len(banco.todos(concorrente=conc["nome"], plataforma=nome, apenas_ativos=True))
            print(f"  {conc['nome']} · {nome}: {len(lote)} anúncios")
            novos += salvar_lote(banco, cfg, lote)
            if nome != "Meta":  # só a Meta lista todos os anúncios do concorrente
                continue
            vistos_ativos = sum(1 for a in lote if a["ativo"])
            if ativos_antes and vistos_ativos < minimo * ativos_antes:
                aviso = (f"{conc['nome']}: a coleta trouxe {vistos_ativos} ativos de {ativos_antes} da anterior; "
                         "nenhum anúncio foi marcado como pausado")
                print(f"  ⚠ {aviso}")
                falhas.append(aviso)
            else:
                pausados += banco.marcar_pausados(nome, conc["nome"], {a["id"] for a in lote})
    print(f"Coleta concluída: {len(novos)} novos, {len(pausados)} pausados, {len(falhas)} problemas.")
    return novos, pausados, falhas


def fazer_backup(banco_path, cfg):
    """Copia o banco para dados/backup/ a cada N dias e guarda só os mais recentes."""
    origem = Path(banco_path)
    if not origem.exists():
        return None
    pasta = origem.parent / "backup"
    pasta.mkdir(exist_ok=True)
    copias = sorted(pasta.glob("radar-*.db"))
    a_cada = int(cfg["coleta"].get("backup_a_cada_dias", 7))
    if copias:
        ultima = date.fromisoformat(copias[-1].stem.replace("radar-", ""))
        if (date.today() - ultima).days < a_cada:
            return None
    destino = pasta / f"radar-{date.today().isoformat()}.db"
    shutil.copy2(origem, destino)
    for velha in sorted(pasta.glob("radar-*.db"))[: -int(cfg["coleta"].get("backups_guardados", 8))]:
        velha.unlink()
    print(f"Backup do banco: {destino.name}")
    return destino


def cmd_importar(banco, cfg, args):
    lote = coletores.importar_csv(args.arquivo)
    novos = salvar_lote(banco, cfg, lote)
    print(f"{len(lote)} anúncios lidos, {len(novos)} novos.")


def cmd_ranking(banco, cfg, args):
    r = ranking(banco, cfg, concorrente=args.concorrente, plataforma=args.plataforma)[: args.top]
    if not r:
        print("Nenhum anúncio no banco. Rode 'coletar' ou 'importar'.")
        return
    print(f"{'#':>3} {'score':>5}  {'concorrente':<18} {'plataf.':<8} {'dias':>4} {'var':>3}  headline")
    for i, (a, s) in enumerate(r, 1):
        print(f"{i:>3} {s:>5}  {a['concorrente'][:18]:<18} {a['plataforma'][:8]:<8} {dias_no_ar(a):>4} "
              f"{a['variacoes']:>3}  {(a.get('headline') or '')[:60]}  [{a['id']}]")


def _alvos(banco, cfg, args):
    if args.id:
        a = banco.um(args.id)
        if not a:
            sys.exit(f"Anúncio {args.id} não encontrado.")
        return [(a, calcular(a, cfg, banco.reativacoes(a["id"])))]
    return ranking(banco, cfg)[: args.top or cfg["ia"]["analisar_top"]]


def cmd_analisar(banco, cfg, args):
    limite = (date.today() - timedelta(days=cfg["ia"]["reanalisar_apos_dias"])).isoformat()
    feitos = 0
    for a, s in _alvos(banco, cfg, args):
        if a.get("ia") and a.get("ia_em", "") >= limite and not args.forcar:
            continue
        print(f"  analisando {a['concorrente']} · {a.get('headline', '')[:50]} (score {s})…")
        try:
            banco.guardar_ia(a["id"], ia.analisar(a, s, cfg))
            feitos += 1
        except Exception as e:
            print(f"    erro: {e}")
            if isinstance(e, ia.ErroIA):
                break
    print(f"{feitos} anúncios analisados.")


def cmd_roteiro(banco, cfg, args):
    pasta = RAIZ / "saida" / "roteiros"
    pasta.mkdir(parents=True, exist_ok=True)
    for a, s in _alvos(banco, cfg, args if args.id else argparse.Namespace(id=None, top=args.top or 3)):
        print(f"  roteiro a partir de {a['concorrente']} · {a.get('headline', '')[:50]}…")
        try:
            r = ia.roteiro(a, s, cfg)
        except Exception as e:
            print(f"    erro: {e}")
            if isinstance(e, ia.ErroIA):
                break
            continue
        banco.guardar_roteiro(a["id"], r)
        nome = re.sub(r"[^a-z0-9]+", "-", (r.get("titulo") or a["id"]).lower()).strip("-")[:50] or "roteiro"
        arq = pasta / f"{date.today().isoformat()}-{nome}.json"
        arq.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"    salvo em {arq.relative_to(RAIZ)}")
        if getattr(args, "video", False):
            renderizar(arq, cfg)


def cmd_relatorio(banco, cfg, args, novos=(), pausados=()):
    r = ranking(banco, cfg)
    if not r:
        print("Nenhum anúncio no banco.")
        return None
    alertas = al.detectar(banco, r, cfg, novos, pausados)
    resumo = None
    if not args.sem_ia:
        semana = (date.today() - timedelta(days=7)).isoformat()
        novos_txt = "; ".join(f"{a['concorrente']}: \"{a.get('headline')}\"" for a, _ in r if a["inicio"] >= semana)
        try:
            resumo = ia.relatorio(r[:10], novos_txt, len(r), cfg)
        except Exception as e:
            print(f"  relatório sem resumo da IA: {e}")
    caminho = relatorio.gerar(r, alertas, resumo, cfg, pasta=str(RAIZ / "saida"))
    print(f"Relatório: {caminho}")
    if not args.nao_abrir:
        webbrowser.open(caminho.resolve().as_uri())
    return caminho, alertas, resumo


def cmd_rodar(banco, cfg, args):
    """Rotina diária completa: backup, coleta, análise do topo, relatório e aviso. Avisa também quando falha."""
    try:
        fazer_backup(args.banco, cfg)
        novos, pausados, falhas = cmd_coletar(banco, cfg, args)
        if not args.sem_ia:
            cmd_analisar(banco, cfg, argparse.Namespace(id=None, top=None, forcar=False))
        saida = cmd_relatorio(banco, cfg, args, novos, pausados)
    except Exception as e:
        print(f"ERRO na rotina diária: {e!r}")
        al.enviar_telegram(f"Radar de concorrentes: a rotina diária falhou.\n{e!r}\nVeja o log em dados/logs/.")
        raise
    texto = "Radar de concorrentes\n"
    if saida:
        _, alertas, resumo = saida
        texto += (f"{resumo['resumo']}\n\n" if resumo else "") + "\n".join(f"• {t}" for _, t in alertas[:15])
    if falhas:
        texto += "\n\nProblemas na coleta:\n" + "\n".join(f"⚠ {f}" for f in falhas[:10])
    if al.enviar_telegram(texto):
        print("Resumo enviado pelo Telegram.")


def _id_site(a):
    """Mesmo id que o site usa: ref-<id da Biblioteca> para a Meta, ml-... para o Mercado Livre."""
    plat, _, orig = a["id"].partition(":")
    if plat == "meta":
        return f"ref-{orig}"
    if orig.startswith("ml-"):
        return orig
    return re.sub(r"[^a-z0-9-]+", "-", f"{plat}-{orig}".lower()).strip("-")[:80]


def cmd_exportar(banco, cfg, args):
    """Gera saida/radar-export.json no formato do site de teste (botão "Importar do bot")."""
    itens = []
    for a, s in ranking(banco, cfg):
        ultimo = (banco.historico(a["id"]) or [{}])[-1].get("dia")
        itens.append({
            "id": _id_site(a), "conc": a["concorrente"], "plat": a["plataforma"], "form": a.get("formato") or "",
            "link": a.get("link") or "", "head": a.get("headline") or "", "txt": (a.get("texto") or "")[:1500],
            "of": a.get("oferta") or "", "ini": a["inicio"], "fim": a.get("fim"), "vars": a.get("variacoes") or 1,
            "re": banco.reativacoes(a["id"]), "eng": a.get("engajamento"), "pos": a.get("posicionamentos") or [],
            "com": a.get("comentarios") or "", "conferido": None if a.get("fim") else (ultimo or a.get("atualizado_em")),
            "ia": a.get("ia"), "roteiro": a.get("roteiro"), "score_bot": s, "fonte": "bot",
        })
    pasta = RAIZ / "saida"
    pasta.mkdir(exist_ok=True)
    arq = pasta / "radar-export.json"
    arq.write_text(json.dumps({"versao": 1, "gerado_em": date.today().isoformat(), "anuncios": itens},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(itens)} anúncios exportados para {arq.relative_to(RAIZ)} (use 'Importar do bot' no site).")
    return arq


def renderizar(roteiro_json, cfg):
    """Chama o motor de vídeo (render3.py) com o roteiro, se motor_video.comando estiver preenchido."""
    mv = cfg.get("motor_video") or {}
    if not mv.get("comando"):
        return None
    video = Path(roteiro_json).with_suffix(".mp4")
    cmd = mv["comando"].format(roteiro=str(Path(roteiro_json).resolve()), video=str(video.resolve()),
                               catalogo=mv.get("catalogo", ""))
    print(f"    renderizando: {video.name}")
    r = subprocess.run(cmd, shell=True, cwd=mv.get("pasta") or None)
    if r.returncode != 0:
        print(f"    o motor de vídeo terminou com erro ({r.returncode}); o roteiro continua salvo")
        return None
    return video


def cmd_testar_api(banco, cfg, args):
    from . import meta_api
    meta_api.testar(cfg)


def cmd_exemplo(banco, cfg, args):
    cmd_importar(banco, cfg, argparse.Namespace(arquivo=str(RAIZ / "dados" / "exemplo_anuncios.csv")))
    cmd_ranking(banco, cfg, argparse.Namespace(top=20, concorrente=None, plataforma=None))
    cmd_relatorio(banco, cfg, args)


# ---------------------------------------------------------------- entrada
class _Tee:
    """Escreve no terminal e no arquivo de log ao mesmo tempo."""
    def __init__(self, *saidas):
        self.saidas = saidas

    def write(self, texto):
        for s in self.saidas:
            s.write(texto)
            s.flush()

    def flush(self):
        for s in self.saidas:
            s.flush()


def _registrar_log(comando):
    pasta = RAIZ / "dados" / "logs"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = open(pasta / f"{date.today().isoformat()}.log", "a", encoding="utf-8")
    arq.write(f"\n===== {comando} · {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    sys.stdout = _Tee(sys.__stdout__, arq)


def main(argv=None):
    load_dotenv(RAIZ / ".env")
    p = argparse.ArgumentParser(prog="radar", description="Radar de concorrentes: coleta, score, IA e relatório.")
    p.add_argument("--config", default=str(RAIZ / "config.yaml"))
    p.add_argument("--banco", default=str(RAIZ / "dados" / "radar.db"))
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("coletar", help="Coleta os anúncios dos concorrentes do config.yaml")
    sub.add_parser("testar-api", help="Testa a API oficial da Biblioteca de Anúncios da Meta com o seu token")
    s = sub.add_parser("importar", help="Importa anúncios de um CSV (cadastro manual)")
    s.add_argument("arquivo")
    s = sub.add_parser("ranking", help="Mostra o ranking no terminal")
    s.add_argument("--top", type=int, default=30)
    s.add_argument("--concorrente")
    s.add_argument("--plataforma")
    s = sub.add_parser("analisar", help="Analisa com IA os anúncios do topo")
    s.add_argument("--top", type=int)
    s.add_argument("--id")
    s.add_argument("--forcar", action="store_true", help="Reanalisa mesmo os já analisados")
    s = sub.add_parser("roteiro", help="Gera roteiro JSON para o motor de vídeo")
    s.add_argument("--id", help="ID do anúncio de referência (veja em 'ranking')")
    s.add_argument("--top", type=int, help="Gera para os N primeiros do ranking (padrão 3)")
    s.add_argument("--video", action="store_true", help="Também renderiza o MP4 com o motor de vídeo (motor_video no config)")
    sub.add_parser("exportar", help="Gera saida/radar-export.json para o botão 'Importar do bot' do site")
    for nome, ajuda in (("relatorio", "Gera o relatório HTML"), ("rodar", "Rotina diária completa"),
                        ("exemplo", "Testa com dados de exemplo, sem precisar de chaves")):
        s = sub.add_parser(nome, help=ajuda)
        s.add_argument("--sem-ia", action="store_true", help="Não chama a IA")
        s.add_argument("--nao-abrir", action="store_true", help="Não abre o relatório no navegador")

    args = p.parse_args(argv)
    cfg = carregar_config(args.config)
    if args.comando == "exemplo":
        args.banco = str(RAIZ / "dados" / "exemplo.db")
    if args.comando in ("coletar", "rodar"):
        _registrar_log(args.comando)
    banco = Banco(args.banco)
    {"coletar": cmd_coletar, "importar": cmd_importar, "ranking": cmd_ranking, "analisar": cmd_analisar,
     "roteiro": cmd_roteiro, "relatorio": cmd_relatorio, "rodar": cmd_rodar, "exemplo": cmd_exemplo, "testar-api": cmd_testar_api, "exportar": cmd_exportar}[args.comando](banco, cfg, args)


if __name__ == "__main__":
    main()
