#!/usr/bin/env python3
"""
alerta_admin.py — manda um e-mail de alerta para os admins (profiles.is_admin = true).

Substitui o antigo alerta pelo Telegram (integração removida em dez/2026). Usado nos
workflows quando algo falha e ninguém veria: o destinatário vem do banco, então nenhum
e-mail fica no código ou nos secrets (o repositório é público).

Uso:
  python scripts/alerta_admin.py --assunto "..." --mensagem "..." [--link URL]
  python scripts/alerta_admin.py --de-arquivo relatorio.json [--link URL]

Env vars: SUPABASE_URL, SUPABASE_SERVICE_KEY, SEND_EMAIL_SECRET.
Sai com código 1 se não conseguir enviar (o passo do workflow fica vermelho).
"""
import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.request

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

APP_URL = "https://www.mtbforecaster.com.br"


def _req(url, headers=None, data=None, method="GET", timeout=20):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


def emails_admins(sb_url: str, sb_key: str) -> list[str]:
    rows = _req(
        f"{sb_url}/rest/v1/profiles?select=email&is_admin=eq.true&email=not.is.null",
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
    ) or []
    return sorted({r["email"].strip() for r in rows if (r.get("email") or "").strip()})


# Logo em PNG com URL absoluta (cliente de e-mail não mostra SVG); fundo branco = versão clara
LOGO_PNG = "https://www.mtbforecaster.com.br/brand/horizontal-fundo-claro-1600.png"


def montar_email(assunto: str, mensagem: str, link: str | None, icone: str = "⚠️") -> dict:
    paragrafos = "".join(f"<p style='margin:0 0 12px'>{html.escape(p)}</p>" for p in mensagem.split("\n") if p.strip())
    botao = (f"<p style='margin:20px 0 0'><a href='{html.escape(link, quote=True)}' "
             "style='background:#1e2e1a;color:#fff;padding:10px 18px;border-radius:8px;"
             "text-decoration:none;font-weight:700'>Ver detalhes</a></p>") if link else ""
    corpo = (f"<div style='font-family:Arial,sans-serif;font-size:15px;color:#1f2418;max-width:560px'>"
             f"<img src='{LOGO_PNG}' width='156' height='45' alt='MTB Forecaster' "
             "style='display:block;border:0;width:156px;height:45px;margin:0 0 20px'>"
             f"<h2 style='margin:0 0 16px;font-size:18px'>{html.escape(icone + ' ' if icone and not assunto.startswith(icone) else '')}{html.escape(assunto)}</h2>{paragrafos}{botao}"
             f"<p style='margin:24px 0 0;font-size:12px;color:#6b7066'>Aviso automático do MTB Forecaster</p></div>")
    texto = f"{assunto}\n\n{mensagem}" + (f"\n\nDetalhes: {link}" if link else "")
    return {"subject": f"[MTB Forecaster] {assunto}", "html": corpo, "text": texto}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assunto")
    ap.add_argument("--mensagem")
    ap.add_argument("--link")
    ap.add_argument("--de-arquivo", help="JSON com assunto, mensagem e icone (opcional)")
    args = ap.parse_args(argv)
    icone = "⚠️"
    if args.de_arquivo:
        with open(args.de_arquivo, encoding="utf-8") as f:
            dados = json.load(f)
        args.assunto = args.assunto or dados.get("assunto")
        args.mensagem = args.mensagem or dados.get("mensagem")
        icone = dados.get("icone", icone)
    if not (args.assunto and args.mensagem):
        ap.error("informe --assunto e --mensagem, ou --de-arquivo")

    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    sb_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    segredo = os.getenv("SEND_EMAIL_SECRET", "")
    if not (sb_url and sb_key and segredo):
        print("✗ Faltam SUPABASE_URL, SUPABASE_SERVICE_KEY ou SEND_EMAIL_SECRET")
        return 1

    try:
        destinos = emails_admins(sb_url, sb_key)
    except (urllib.error.URLError, ValueError) as exc:
        print(f"✗ Não consegui ler os admins: {exc}")
        return 1
    if not destinos:
        print("✗ Nenhum admin com e-mail em profiles")
        return 1

    email = montar_email(args.assunto, args.mensagem, args.link, icone)
    try:
        _req(f"{APP_URL}/api/send-email", method="POST", data={"to": destinos, **email},
             headers={"Authorization": f"Bearer {segredo}", "Content-Type": "application/json"})
    except urllib.error.HTTPError as exc:
        print(f"✗ /api/send-email respondeu HTTP {exc.code}")
        return 1
    except urllib.error.URLError as exc:
        print(f"✗ Falha ao enviar: {exc}")
        return 1
    print(f"✓ E-mail enviado para {len(destinos)} admin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
