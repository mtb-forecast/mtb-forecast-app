"""
funcionalidades.py — interruptores das funcionalidades isoladas (26/12/2026).

Liga e desliga sem commit nem deploy, pela tela /admin/funcionalidades, que grava na tabela
`funcionalidades` do Supabase. Todo script de funcionalidade isolada pergunta aqui antes de rodar:

    import funcionalidades as ff
    if not ff.ligado("noticia_clima"):
        return

Regras:
- Uma consulta por execução (cache em memória).
- Falha de leitura (Supabase fora, chave ausente, tabela sem a linha) = LIGADO. É o
  comportamento de antes da tabela: um problema de rede nunca desliga nada por acidente.
- A variável de ambiente antiga (ex.: NOTICIA_CLIMA_ENABLED=0) continua desligando, para teste
  local ou disparo manual: vale desligado se qualquer um dos dois disser desligado.
- Só biblioteca padrão: roda também no Hourly, que não instala dependências.
"""

import json
import os
import urllib.request

_cache: dict[str, bool] | None = None


def _url_chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
    chave = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
             or os.environ.get("SUPABASE_KEY") or "")
    return url, chave


def _carregar() -> dict[str, bool]:
    global _cache
    if _cache is not None:
        return _cache
    url, chave = _url_chave()
    if not url or not chave:
        print("[funcionalidades] sem SUPABASE_URL/chave — tudo ligado")
        _cache = {}
        return _cache
    try:
        req = urllib.request.Request(f"{url}/rest/v1/funcionalidades?select=chave,ligado",
                                     headers={"apikey": chave, "Authorization": f"Bearer {chave}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            _cache = {l["chave"]: bool(l["ligado"]) for l in json.loads(r.read())}
    except Exception as e:  # noqa: BLE001 — qualquer falha = ligado (ver docstring)
        print(f"[funcionalidades] leitura falhou ({e}) — tudo ligado")
        _cache = {}
    return _cache


def _env_desligado(nome: str | None) -> bool:
    if not nome:
        return False
    return os.environ.get(nome, "").strip().lower() in ("0", "false", "off", "nao", "não")


def ligado(chave: str, env: str | None = None) -> bool:
    """True se a funcionalidade `chave` está ligada na tabela e a variável `env` (opcional)
    não a desliga."""
    if _env_desligado(env):
        print(f"[funcionalidades] {chave}: desligado pela variável {env}")
        return False
    estado = _carregar().get(chave, True)
    if not estado:
        print(f"[funcionalidades] {chave}: desligado em /admin/funcionalidades")
    return estado
