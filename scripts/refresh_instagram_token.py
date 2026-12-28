#!/usr/bin/env python3
"""
refresh_instagram_token.py — tenta renovar o token do Instagram e confere se a renovação funcionou.

Lição de out–dez/2026: `fb_exchange_token` aplicado a um token que JÁ é de longa duração
devolve um token com a MESMA data de expiração. O workflow ficava verde todo mês e o token
expirou em 26/10/2026 sem ninguém ver. Agora o script compara as datas e falha se o prazo não
aumentou. A solução definitiva é um token de Página, que não expira (expires_at = 0): com ele,
o script só confere a validade e sai sem renovar.

Env vars obrigatórias:
  META_APP_ID, META_APP_SECRET, INSTAGRAM_ACCESS_TOKEN

Saída (última linha, lida pelo workflow):
  NEW_TOKEN=<valor>   renovação estendeu o prazo → atualizar o secret
  SEM_RENOVACAO=1     token não expira → nada a fazer
Sai com código 1 em qualquer outro caso (token inválido, renovação sem efeito, erro de API).
"""
import datetime
import os
import sys

import requests

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

GRAPH = "https://graph.facebook.com"
# A renovação só conta se der pelo menos isso de prazo a mais que o token atual.
GANHO_MINIMO_S = 24 * 3600


def _fmt(ts: int) -> str:
    if not ts:
        return "não expira"
    dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
    dias = (dt - datetime.datetime.now(tz=datetime.timezone.utc)).days
    return f"{dt:%Y-%m-%d} ({dias} dias)"


def avaliar_renovacao(exp_atual: int, exp_novo: int) -> tuple[bool, str]:
    """(ok, mensagem). expires_at = 0 significa token que não expira."""
    if exp_novo == 0:
        return True, "novo token não expira"
    if exp_atual == 0:
        return False, "o token atual não expira e o novo expira: mantendo o atual"
    if exp_novo - exp_atual < GANHO_MINIMO_S:
        return False, (f"a renovação NÃO estendeu o prazo (atual {_fmt(exp_atual)}, novo {_fmt(exp_novo)}). "
                       "Gere um token de Página no Graph API Explorer (não expira) e salve em INSTAGRAM_ACCESS_TOKEN.")
    return True, f"prazo estendido de {_fmt(exp_atual)} para {_fmt(exp_novo)}"


def debug_token(token: str, app_token: str) -> dict:
    r = requests.get(f"{GRAPH}/debug_token", params={"input_token": token, "access_token": app_token}, timeout=15)
    r.raise_for_status()
    return r.json().get("data", {})


def main() -> int:
    app_id = os.environ.get("META_APP_ID", "").strip()
    app_secret = os.environ.get("META_APP_SECRET", "").strip()
    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    if not all([app_id, app_secret, token]):
        print("✗ Env vars obrigatórias: META_APP_ID, META_APP_SECRET, INSTAGRAM_ACCESS_TOKEN")
        return 1
    app_token = f"{app_id}|{app_secret}"

    print("Verificando token atual...")
    try:
        atual = debug_token(token, app_token)
    except requests.RequestException as exc:
        print(f"✗ Não foi possível inspecionar o token: {exc}")
        return 1
    if not atual.get("is_valid"):
        msg = (atual.get("error") or {}).get("message", "token inválido")
        print(f"✗ Token atual inválido: {msg}. Gere um token de Página no Graph API Explorer.")
        return 1
    exp_atual = int(atual.get("expires_at") or 0)
    print(f"  Token válido · expira: {_fmt(exp_atual)}")

    if exp_atual == 0:
        print("  ✓ Token não expira (token de Página) — nada a renovar.")
        print("SEM_RENOVACAO=1")
        return 0

    print("Tentando renovar (fb_exchange_token)...")
    r = requests.get(f"{GRAPH}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": token,
    }, timeout=15)
    if not r.ok:
        print(f"✗ Erro ao renovar token: HTTP {r.status_code}")
        return 1
    novo = (r.json().get("access_token") or "").strip()
    if not novo:
        print("✗ Resposta da API sem access_token")
        return 1

    try:
        exp_novo = int(debug_token(novo, app_token).get("expires_at") or 0)
    except requests.RequestException as exc:
        print(f"✗ Não foi possível inspecionar o novo token: {exc}")
        return 1

    ok, msg = avaliar_renovacao(exp_atual, exp_novo)
    if not ok:
        print(f"✗ {msg}")
        return 1
    print(f"  ✓ {msg}")
    print(f"NEW_TOKEN={novo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
