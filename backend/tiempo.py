# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""El tiempo en la posición de una parcela, con datos de Open-Meteo.

Dos usos: la previsión de los próximos días (`semana`) y la serie por horas del
pasado reciente y del futuro cercano (`horas`) para pintarla en la misma gráfica
que los sensores. Las respuestas se guardan 3 h por posición; si Open-Meteo no
responde, se devuelve None y quien llama sigue sin el tiempo.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

import httpx
from pydantic import BaseModel

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SEGUNDOS = 3 * 3600
REINTENTO_SEGUNDOS = 600
MAX_PASADO_DIAS = 92  # lo que ofrece Open-Meteo hacia atrás con la previsión
MAX_FUTURO_DIAS = 16

# Código WMO del tiempo -> palabra corta para la ficha.
CODIGOS = {
    0: "Despejado", 1: "Casi despejado", 2: "Parcialmente nublado", 3: "Nublado",
    45: "Niebla", 48: "Niebla",
    51: "Llovizna", 53: "Llovizna", 55: "Llovizna", 56: "Llovizna helada", 57: "Llovizna helada",
    61: "Lluvia débil", 63: "Lluvia", 65: "Lluvia fuerte", 66: "Lluvia helada", 67: "Lluvia helada",
    71: "Nieve débil", 73: "Nieve", 75: "Nieve fuerte", 77: "Granizo fino",
    80: "Chubascos", 81: "Chubascos", 82: "Chubascos fuertes",
    85: "Chubascos de nieve", 86: "Chubascos de nieve",
    95: "Tormenta", 96: "Tormenta con granizo", 99: "Tormenta con granizo",
}


def descripcion(codigo: Optional[int]) -> str:
    return CODIGOS.get(int(codigo), "—") if codigo is not None else "—"


class DiaTiempo(BaseModel):
    fecha: str  # AAAA-MM-DD
    codigo: Optional[int] = None
    descripcion: str = "—"
    temp_max: Optional[float] = None
    temp_min: Optional[float] = None
    lluvia_mm: float = 0.0
    prob_lluvia: Optional[int] = None  # % máximo del día
    et0_mm: Optional[float] = None


class HoraTiempo(BaseModel):
    t: str  # ISO 8601 UTC con Z
    temp: Optional[float] = None
    lluvia_mm: float = 0.0
    et0_mm: Optional[float] = None


_cache: dict[tuple, tuple[float, object]] = {}
_fallos: dict[tuple, float] = {}


def _con_cache(clave: tuple, descargar: Callable[[], object]) -> Optional[object]:
    ahora = time.time()
    guardada = _cache.get(clave)
    if guardada and ahora - guardada[0] < CACHE_SEGUNDOS:
        return guardada[1]
    vieja = guardada[1] if guardada and ahora - guardada[0] < 24 * 3600 else None
    if ahora - _fallos.get(clave, 0) < REINTENTO_SEGUNDOS:
        return vieja
    try:
        dato = descargar()
        if not dato:
            raise ValueError("respuesta vacía")
    except Exception:
        _fallos[clave] = ahora
        return vieja
    _cache[clave] = (ahora, dato)
    _fallos.pop(clave, None)
    return dato


def _pedir(params: dict) -> dict:
    r = httpx.get(OPEN_METEO_URL, params={**params, "timezone": "UTC"}, timeout=6.0)
    r.raise_for_status()
    return r.json()


def _valor(lista, i, defecto=None):
    try:
        v = lista[i]
    except (TypeError, IndexError):
        return defecto
    return defecto if v is None else v


def lluvia_horaria(lat: float, lon: float) -> dict[str, float]:
    """Descarga una nueva prevision sin sustituir fallos por datos antiguos."""
    data = _pedir({"latitude": lat, "longitude": lon, "hourly": "precipitation", "forecast_days": 4})["hourly"]
    return {f"{stamp}:00Z": float(value) for stamp, value in zip(data["time"], data["precipitation"])
            if value is not None}


def semana(lat: float, lon: float, dias: int = 7, pedir: Optional[Callable] = None) -> Optional[list[DiaTiempo]]:
    """Previsión diaria de hoy y los siguientes días."""
    dias = max(1, min(dias, MAX_FUTURO_DIAS))

    def descargar():
        d = (pedir or _pedir)(
            {
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
                "precipitation_probability_max,et0_fao_evapotranspiration",
                "forecast_days": dias,
            }
        )["daily"]
        out = []
        for i, fecha in enumerate(d["time"]):
            codigo = _valor(d.get("weather_code"), i)
            prob = _valor(d.get("precipitation_probability_max"), i)
            out.append(
                DiaTiempo(
                    fecha=fecha,
                    codigo=codigo,
                    descripcion=descripcion(codigo),
                    temp_max=_valor(d.get("temperature_2m_max"), i),
                    temp_min=_valor(d.get("temperature_2m_min"), i),
                    lluvia_mm=float(_valor(d.get("precipitation_sum"), i, 0.0)),
                    prob_lluvia=int(prob) if prob is not None else None,
                    et0_mm=_valor(d.get("et0_fao_evapotranspiration"), i),
                )
            )
        return out

    return _con_cache(("semana", round(lat, 2), round(lon, 2), dias), descargar)  # type: ignore[return-value]


def horas(
    lat: float,
    lon: float,
    inicio: datetime,
    fin: datetime,
    ahora: Optional[datetime] = None,
    pedir: Optional[Callable] = None,
) -> Optional[list[HoraTiempo]]:
    """Temperatura, lluvia y ET0 por horas entre `inicio` y `fin` (pasado y futuro).

    None si el rango no lo cubre Open-Meteo (más de 92 días atrás o 16 adelante)
    o si no responde.
    """
    ahora = ahora or datetime.now(timezone.utc)
    pasado = max(0, (ahora - inicio).days + 1)
    futuro = max(1, (fin - ahora).days + 1)
    if pasado > MAX_PASADO_DIAS or futuro > MAX_FUTURO_DIAS:
        return None

    def descargar():
        d = (pedir or _pedir)(
            {
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "hourly": "temperature_2m,precipitation,et0_fao_evapotranspiration",
                "past_days": pasado,
                "forecast_days": futuro,
            }
        )["hourly"]
        out = []
        for i, t in enumerate(d["time"]):
            out.append(
                HoraTiempo(
                    t=t + ":00Z" if len(t) == 16 else t,
                    temp=_valor(d.get("temperature_2m"), i),
                    lluvia_mm=float(_valor(d.get("precipitation"), i, 0.0)),
                    et0_mm=_valor(d.get("et0_fao_evapotranspiration"), i),
                )
            )
        return out

    todas = _con_cache(("horas", round(lat, 2), round(lon, 2), pasado, futuro), descargar)
    if not todas:
        return None
    lo, hi = inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)
    return [
        h for h in todas  # type: ignore[union-attr]
        if lo <= datetime.fromisoformat(h.t.replace("Z", "+00:00")) <= hi
    ]
