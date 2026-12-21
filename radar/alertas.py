"""Detecta movimentos dos concorrentes comparando a coleta de hoje com a anterior."""
import os
from collections import Counter
from datetime import date

import requests


def detectar(banco, ranking, cfg, novos_ids=(), pausados_ids=()):
    alertas = []
    hoje = date.today().isoformat()
    vencedor = cfg["score"]["vencedor"]
    for a, s in ranking:
        ant = banco.dia_anterior(a["id"], hoje)
        if a["id"] in novos_ids:
            alertas.append(("novo", f"{a['concorrente']} lançou um anúncio novo no {a['plataforma']}: \"{a.get('headline')}\""))
        if ant and (a.get("variacoes") or 1) - ant["variacoes"] >= 2:
            alertas.append(("escalando", f"{a['concorrente']} está escalando \"{a.get('headline')}\": "
                                         f"{ant['variacoes']} para {a['variacoes']} variações"))
        if ant and ant.get("score") is not None and ant["score"] < vencedor <= s:
            alertas.append(("vencedor", f"\"{a.get('headline')}\" ({a['concorrente']}) passou de {vencedor} no score: agora {s}"))
        if ant and not ant["ativo"] and a["ativo"]:
            alertas.append(("reativado", f"{a['concorrente']} reativou \"{a.get('headline')}\""))
    for i in pausados_ids:
        a = banco.um(i)
        if a:
            alertas.append(("pausado", f"{a['concorrente']} pausou \"{a.get('headline')}\""))
    novos_por_conc = Counter(banco.um(i)["concorrente"] for i in novos_ids if banco.um(i))
    for conc, n in novos_por_conc.items():
        if n >= 5:
            alertas.append(("investimento", f"{conc} subiu {n} anúncios novos de uma vez: provável aumento de investimento"))
    return alertas


def enviar_telegram(texto):
    """Envia o resumo pelo Telegram se TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID estiverem no .env."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": texto[:4000]}, timeout=30)
    return r.ok
