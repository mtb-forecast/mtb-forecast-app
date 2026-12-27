"""Chave do grupo de clima de uma trilha (27/12/2026).

Trilhas do mesmo grupo dividem as consultas de tempo (OWM, Open-Meteo, WeatherAPI)
e usam a coordenada da primeira trilha do grupo. Usado pelo pipeline completo
(`mtb-forecast.py`), pelo Hourly (`mtb-forecast-only.py`) e pelo
`scripts/clima_sem_favorito.py`: mudar só aqui.

A chave é a localidade (bairro) junto com a cidade. Antes era só o nome da
localidade, e bairros com o mesmo nome em cidades diferentes viravam um grupo só:
"Boa Vista" juntava a Asa Racing (São Vicente, litoral) com a DH42 (Mairiporã),
a 72 km, e "Centro" juntava Serra Negra, Vinhedo e Extrema. O litoral recebia o
tempo da Cantareira.

Só biblioteca padrão (o Hourly não instala dependências).
"""


def chave_grupo_clima(loc: dict | None) -> str | None:
    """Localidade + cidade da trilha (`localidades(cidade, localidade)`).

    - localidade e cidade diferentes → "Localidade (Cidade)"
    - localidade igual à cidade, ou só uma das duas → esse nome
    - nenhuma → None (quem chama decide o que fazer com a trilha sem localidade)
    """
    loc = loc or {}
    localidade = (loc.get("localidade") or "").strip()
    cidade = (loc.get("cidade") or "").strip()
    if localidade and cidade and localidade.casefold() != cidade.casefold():
        return f"{localidade} ({cidade})"
    return localidade or cidade or None
