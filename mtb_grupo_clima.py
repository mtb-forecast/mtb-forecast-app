"""Grupos de clima por distância (27/12/2026).

Trilhas do mesmo grupo dividem as consultas de tempo (OWM, Open-Meteo, WeatherAPI, Windy)
e usam o mesmo ponto de previsão: o centro do grupo. Usado pelo pipeline completo
(`mtb-forecast.py`), pelo Hourly (`mtb-forecast-only.py`), pelo
`scripts/clima_sem_favorito.py` e pelo calor de `scripts/alertas_risco.py`: mudar só aqui.

Histórico:
- Até 27/12/2026 o grupo era o nome da localidade. Bairros de mesmo nome em cidades
  diferentes viravam um grupo ("Boa Vista" juntava São Vicente e Mairiporã, a 72 km).
- No mesmo dia passou a localidade + cidade, mas trilhas vizinhas em bairros diferentes
  ficavam em grupos diferentes, cada uma com um ponto de previsão: na Cantareira, a Hopi Hari
  (grip perfeito) e a Trilha dos Macacos 2026 (baixa aderência), a 770 m uma da outra.

Regra atual:
- Ligação: duas trilhas a até `LIGACAO_KM` (2 km) ficam sempre no mesmo grupo, encadeando.
- Trava: se o encadeamento fizer um grupo passar de `DIAMETRO_MAX_KM` (6 km) de ponta a
  ponta, ele é dividido em pedaços de até 3 km de raio, em ordem fixa.
- Ponto de previsão: centro da caixa que contém o grupo.
- O agrupamento usa todas as trilhas aprovadas, nos quatro scripts, para dar os mesmos
  grupos (o pipeline só processa as favoritas, mas agrupa com todas).
- Ordem fixa (latitude, longitude, id): o mesmo conjunto de trilhas dá sempre os mesmos
  grupos. Trilha nova pode mudar o grupo das vizinhas, o que é o esperado.

Só biblioteca padrão (o Hourly não instala dependências).
"""

import math

LIGACAO_KM = 2.0
DIAMETRO_MAX_KM = 6.0


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(a)))


def _diametro(pts: list) -> float:
    return max((distancia_km(a[1], a[2], b[1], b[2]) for i, a in enumerate(pts) for b in pts[i + 1:]),
               default=0.0)


def _dividir(pts: list, raio_km: float) -> list[list]:
    """Divide um grupo grande demais: sementes em ordem fixa, raio `raio_km` da semente."""
    sementes: list[list] = []
    for p in pts:
        for s in sementes:
            if distancia_km(p[1], p[2], s[0][1], s[0][2]) <= raio_km:
                s.append(p)
                break
        else:
            sementes.append([p])
    return sementes


def agrupar(trilhas: list, ligacao_km: float = LIGACAO_KM,
            diametro_max_km: float = DIAMETRO_MAX_KM, campo_id: str = "id") -> dict:
    """id → {"chave", "lat", "lon"} (ponto de previsão do grupo).

    `trilhas`: dicts com `campo_id`, "lat" e "lon". Trilha sem coordenada fica de fora.
    """
    pts = []
    for t in trilhas:
        if t.get("lat") is None or t.get("lon") is None:
            continue
        pts.append((str(t[campo_id]), float(t["lat"]), float(t["lon"])))
    pts.sort(key=lambda p: (p[1], p[2], p[0]))

    pai = list(range(len(pts)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            # Ordenado por latitude: passou de ~ligacao em latitude, nenhum j adiante liga.
            if (pts[j][1] - pts[i][1]) * 111.2 > ligacao_km:
                break
            if distancia_km(pts[i][1], pts[i][2], pts[j][1], pts[j][2]) <= ligacao_km:
                ri, rj = raiz(i), raiz(j)
                if ri != rj:
                    pai[max(ri, rj)] = min(ri, rj)

    componentes: dict[int, list] = {}
    for i, p in enumerate(pts):
        componentes.setdefault(raiz(i), []).append(p)

    saida: dict = {}
    for comp in componentes.values():
        partes = [comp] if _diametro(comp) <= diametro_max_km else _dividir(comp, diametro_max_km / 2)
        for parte in partes:
            lats = [p[1] for p in parte]
            lons = [p[2] for p in parte]
            lat_c = round((min(lats) + max(lats)) / 2, 4)
            lon_c = round((min(lons) + max(lons)) / 2, 4)
            g = {"chave": f"g{lat_c:.4f},{lon_c:.4f}", "lat": lat_c, "lon": lon_c}
            for p in parte:
                saida[p[0]] = g
    return saida


def aplicar(trilhas: list, todas: list | None = None, campo_id: str = "id") -> int:
    """Grava em cada trilha `local_key`, `clima_lat` e `clima_lon`.

    `todas`: trilhas aprovadas usadas para agrupar, cada uma com "id", "lat" e "lon". Sem elas,
    agrupa só `trilhas` (cujo id está em `campo_id`). Devolve quantos grupos `trilhas` ocupam.
    """
    def _pt(t, campo):
        return {"id": t[campo], "lat": t.get("lat"), "lon": t.get("lon")}

    grupos = agrupar([_pt(t, "id") for t in todas] if todas else [_pt(t, campo_id) for t in trilhas])
    # Trilha que não veio em `todas` (aprovada depois da consulta): agrupa só entre elas.
    faltam = [_pt(t, campo_id) for t in trilhas if str(t[campo_id]) not in grupos]
    if faltam:
        grupos.update(agrupar(faltam))
    usados = set()
    for t in trilhas:
        g = grupos.get(str(t[campo_id]))
        if g is None:
            t["local_key"] = None
            continue
        t["local_key"], t["clima_lat"], t["clima_lon"] = g["chave"], g["lat"], g["lon"]
        usados.add(g["chave"])
    return len(usados)


def coord_clima(trilha: dict) -> tuple[float, float]:
    """Ponto de previsão da trilha: o do grupo, ou a própria coordenada se não tiver grupo."""
    return (trilha.get("clima_lat", trilha["lat"]), trilha.get("clima_lon", trilha["lon"]))
