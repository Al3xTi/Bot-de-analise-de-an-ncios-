"""Gera o relatório em HTML (abre em qualquer navegador) e em JSON."""
import json
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path

from .score import dias_no_ar, leitura, partes

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#f3f6f8,#0a1226);--card:light-dark(#fff,#111c36);--ink:light-dark(#0d1b3d,#e8eef7);
--mut:light-dark(#56627c,#9aa8c2);--line:light-dark(#d6dee7,#24324f);--tq:#17b3b5;--hot:#ff6a3d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
header{background:#0d1b3d;color:#fff;padding:26px 0}.w{max-width:1180px;margin:0 auto;padding:0 18px}
h1,h2{font-family:"Barlow Condensed","Arial Narrow",sans-serif;font-style:italic;text-transform:uppercase;margin:0;line-height:1.05}
h1{font-size:44px}h1 b{color:var(--tq)}h2{font-size:28px;margin:28px 0 12px}
.kp{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:16px}.kp div{border-top:3px solid var(--tq);padding-top:6px}
.kp b{display:block;font-size:34px;font-style:italic}.kp span{color:#b9c6dd;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.res{font-size:19px;font-weight:600}.note{background:light-dark(#e8f8f8,#0d2b33);border-radius:8px;padding:10px 12px;margin-top:10px}
.al{border-left:4px solid var(--hot);padding:4px 0 4px 12px;margin:8px 0}.al small{color:var(--mut);display:block}
.ad{display:grid;grid-template-columns:90px 1fr 70px;gap:14px;align-items:start;border-bottom:1px solid var(--line);padding:12px 0}
.ad img,.ph{width:90px;aspect-ratio:9/16;object-fit:cover;border-radius:6px;background:#1f3a8a}
.m{font-size:13px;color:var(--mut)}.sc{font-size:32px;font-weight:800;font-style:italic;text-align:center}.sc.top{color:var(--hot)}
.bars{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin-top:6px}.bars div{font-size:12px;color:var(--mut)}
.bt{height:6px;background:var(--line);border-radius:3px;overflow:hidden}.bt i{display:block;height:100%;background:var(--tq)}
.chip{display:inline-block;font-size:13px;background:light-dark(#fff1ec,#3a1d14);color:light-dark(#9a3412,#ffb59a);padding:2px 9px;border-radius:99px;margin:2px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media(max-width:800px){.two,.kp{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}}
.pr{display:grid;grid-template-columns:1fr 2em;font-size:15px;margin:6px 0}.pr .bt{grid-column:1/3;height:10px}
"""


def gerar(ranking, alertas, analise_ia, cfg, pasta="saida"):
    Path(pasta).mkdir(exist_ok=True)
    hoje = date.today().isoformat()
    vencedor = cfg["score"]["vencedor"]
    ativos = sum(1 for a, _ in ranking if a["ativo"])
    vencedores = sum(1 for _, s in ranking if s >= vencedor)
    analisados = sum(1 for a, _ in ranking if a.get("ia"))
    tipos = Counter(a["ia"]["tipo"] for a, _ in ranking[:10] if a.get("ia"))
    termo = Counter(a["concorrente"] for a, _ in ranking if a["ativo"])
    e = escape

    blocos = [f"""<header><div class="w"><h1>Radar de <b>concorrentes</b></h1>
<div style="color:#b9c6dd">Relatório de {hoje.split('-')[2]}/{hoje.split('-')[1]}/{hoje.split('-')[0]} · score estimado por sinais públicos</div>
<div class="kp"><div><b>{len(ranking)}</b><span>anúncios monitorados</span></div><div><b>{ativos}</b><span>ativos</span></div>
<div><b>{vencedores}</b><span>com score {vencedor}+</span></div><div><b>{analisados}</b><span>analisados pela IA</span></div></div></div></header><main class="w">"""]

    if analise_ia:
        lst = lambda xs: "".join(f"<li>{e(str(x))}</li>" for x in xs or [])
        blocos.append(f"""<h2>Resumo da semana</h2><div class="card"><div class="res">{e(str(analise_ia.get('resumo', '')))}</div>
<div class="two"><div><h3>Padrões</h3><ul>{lst(analise_ia.get('padroes'))}</ul></div><div><h3>Alertas da IA</h3><ul>{lst(analise_ia.get('alertas'))}</ul></div></div>
<div class="note"><b>Próximo criativo:</b> {e(str(analise_ia.get('proximo_criativo', '')))}</div></div>""")

    blocos.append('<div class="two"><div><h2>Alertas de hoje</h2><div class="card">')
    blocos.append("".join(f'<div class="al">{e(t)}<small>{e(k)}</small></div>' for k, t in alertas) or
                  '<p class="m">Nenhum movimento novo desde a última coleta.</p>')
    blocos.append('</div></div><div><h2>Padrões e termômetro</h2><div class="card"><div class="m">Tipos no top 10 (analisados)</div>')
    mx = max(tipos.values(), default=1)
    blocos.append("".join(f'<div class="pr"><span>{e(t)}</span><span>{n}</span><div class="bt"><i style="width:{n / mx * 100:.0f}%"></i></div></div>'
                          for t, n in tipos.most_common()) or '<p class="m">Rode "analisar" para ver os padrões.</p>')
    blocos.append('<div class="m" style="margin-top:12px">Anúncios ativos por concorrente</div>')
    mx = max(termo.values(), default=1)
    blocos.append("".join(f'<div class="pr"><span>{e(c)}</span><span>{n}</span><div class="bt"><i style="width:{n / mx * 100:.0f}%;background:var(--hot)"></i></div></div>'
                          for c, n in termo.most_common()))
    blocos.append("</div></div></div><h2>Ranking</h2><div class=\"card\">")

    nomes = {"dias": "Dias", "relativo": "Vs. marca", "variacoes": "Versões", "posicionamentos": "Posic.", "reativacoes": "Reativ.", "engajamento": "Engaj."}
    from .score import grupos_por_anunciante
    grupos = grupos_por_anunciante([a for a, _ in ranking])
    for i, (a, s) in enumerate(ranking, 1):
        img = next((u for u in a.get("imagens") or [] if u.startswith("http")), None)
        ia = a.get("ia") or {}
        p = partes(a, cfg, grupo=grupos.get(a["concorrente"].lower()))
        barras = "".join(f'<div>{nomes[k]}<div class="bt"><i style="width:{v:.0f}%"></i></div></div>' if v is not None
                         else f'<div>{nomes[k]}<div class="m">sem dado</div></div>' for k, v in p.items())
        obj = "".join(f'<span class="chip">{e(o)}</span>' for o in ia.get("objecoes") or [])
        link = f' · <a href="{e(a["link"])}">ver</a>' if (a.get("link") or "").startswith("https://") else ""
        blocos.append(f"""<div class="ad">{f'<img src="{e(img)}" alt="" loading="lazy">' if img else '<div class="ph"></div>'}
<div><div class="m">#{i} · {e(a['concorrente'])} · {e(a['plataforma'])} · {e(a.get('formato') or '')}{link}</div>
<b>{e(a.get('headline') or '(sem título)')}</b>
<div class="m">{dias_no_ar(a)} dias {'ativo' if a['ativo'] else 'pausado'} · {a.get('variacoes')} variações · {e(', '.join(a.get('posicionamentos') or []))}{(' · ' + e(a['oferta'])) if a.get('oferta') else ''}</div>
{f"<div style='margin-top:4px'><b>{e(ia.get('tipo', ''))}</b> · gancho: {e(ia.get('gancho', ''))}</div><div class='m'>{e(ia.get('porque', ''))}</div>{obj}" if ia else ''}
<div class="bars">{barras}</div></div>
<div><div class="sc {'top' if s >= vencedor else ''}">{s}</div><div class="m" style="text-align:center">{leitura(s, cfg)}</div></div></div>""")
    blocos.append("</div><p class='m' style='margin:24px 0'>Gerado pelo Radar de concorrentes. O score é uma estimativa: nenhuma plataforma divulga vendas ou gasto de terceiros.</p></main>")

    html = f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Radar de concorrentes · {hoje}</title><style>{CSS}</style></head><body>{"".join(blocos)}</body></html>'
    caminho = Path(pasta) / f"relatorio-{hoje}.html"
    caminho.write_text(html, encoding="utf-8")
    dados = {"data": hoje, "resumo_ia": analise_ia, "alertas": [{"tipo": k, "texto": t} for k, t in alertas],
             "ranking": [{"posicao": i, "score": s, "id": a["id"], "concorrente": a["concorrente"], "plataforma": a["plataforma"],
                          "headline": a.get("headline"), "dias_no_ar": dias_no_ar(a), "variacoes": a.get("variacoes"),
                          "ativo": a["ativo"], "ia": a.get("ia")} for i, (a, s) in enumerate(ranking, 1)]}
    (Path(pasta) / f"relatorio-{hoje}.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return caminho
