# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recomendación de riego por parcela.

Combina tres cosas: la previsión de Open-Meteo para la posición de la parcela
(evapotranspiración de referencia ET0 y lluvia de los próximos días), el
coeficiente de cultivo kc (ETc = ET0 · kc, método FAO-56) y la humedad real que
miden los sensores del suelo. Si Open-Meteo no responde, se decide solo con los
sensores y se avisa de ello.

1 mm de agua sobre 1 ha son 10 m³ (10 000 litros).
"""

import time
from datetime import timedelta
from typing import Callable, Optional

import httpx
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from backend import services, texto
from backend.models import Parcel, Sensor, utcnow

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
DIAS = 3  # horizonte de la recomendación
CACHE_SEGUNDOS = 3 * 3600
REINTENTO_SEGUNDOS = 600  # tras un fallo no se vuelve a llamar hasta pasados 10 min
LLUVIA_UTIL = 0.8  # parte de la lluvia que llega a la raíz (el resto escurre o se evapora)
LLUVIA_MINIMA = 1.0  # por debajo de 1 mm/día no se cuenta (no moja el suelo)

# Dosis máxima por riego (mm): un suelo arenoso no aguanta más sin perder agua en profundidad.
DOSIS_MAXIMA_MM = {
    "arenoso": 10.0,
    "franco_arenoso": 15.0,
    "franco": 20.0,
    "franco_arcilloso": 25.0,
    "arcilloso": 30.0,
}
DOSIS_POR_DEFECTO_MM = 15.0


class DiaPrevision(BaseModel):
    fecha: str
    et0_mm: float
    lluvia_mm: float
    temp_max: Optional[float] = None


class RiegoOut(BaseModel):
    parcel_id: int
    parcel: str
    # regar, esperar_lluvia, no_regar, sin_ubicacion
    decision: str
    titulo: str = Field(description='Frase corta, p. ej. "Regar hoy"')
    detalle: str = Field(description="Una o dos frases con el porqué")
    fuente: str = Field(description="open-meteo o sensores (si no hay previsión)")
    mm: float = Field(0, description="Agua a aportar (mm = l/m²)")
    litros_total: float = Field(0, description="Litros para toda la parcela (si se conoce su superficie)")
    dosis_maxima_mm: float
    humedad_suelo: Optional[float] = None
    et0_mm_dia: Optional[float] = None
    etc_mm_dia: Optional[float] = None
    lluvia_mm: Optional[float] = None
    kc: float
    crop: str
    indoor_cover: bool
    dias: list[DiaPrevision] = []


# --- Previsión (con caché) -------------------------------------------------------

_cache: dict[tuple[float, float], tuple[float, list[DiaPrevision]]] = {}
_fallos: dict[tuple[float, float], float] = {}


def _descargar(lat: float, lon: float) -> list[DiaPrevision]:
    r = httpx.get(
        OPEN_METEO_URL,
        params={
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "daily": "et0_fao_evapotranspiration,precipitation_sum,temperature_2m_max",
            "forecast_days": DIAS,
            "timezone": "auto",
        },
        timeout=6.0,
    )
    r.raise_for_status()
    d = r.json()["daily"]
    dias = []
    for i, fecha in enumerate(d["time"]):
        dias.append(
            DiaPrevision(
                fecha=fecha,
                et0_mm=float(d["et0_fao_evapotranspiration"][i] or 0),
                lluvia_mm=float(d["precipitation_sum"][i] or 0),
                temp_max=d["temperature_2m_max"][i],
            )
        )
    return dias


def prevision(lat: float, lon: float, descargar: Optional[Callable] = None) -> Optional[list[DiaPrevision]]:
    """Previsión de los próximos días, o None si Open-Meteo no responde.

    Se guarda 3 h por posición para no llamar a Open-Meteo en cada refresco.
    Si falla pero hay una copia vieja, se usa esa antes que nada.
    """
    clave = (round(lat, 2), round(lon, 2))
    ahora = time.time()
    guardada = _cache.get(clave)
    if guardada and ahora - guardada[0] < CACHE_SEGUNDOS:
        return guardada[1]
    vieja = guardada[1] if guardada and ahora - guardada[0] < 24 * 3600 else None
    if ahora - _fallos.get(clave, 0) < REINTENTO_SEGUNDOS:
        return vieja
    try:
        dias = (descargar or _descargar)(lat, lon)
        if not dias:
            raise ValueError("previsión vacía")
    except Exception:
        _fallos[clave] = ahora
        return vieja
    _cache[clave] = (ahora, dias)
    _fallos.pop(clave, None)
    return dias


# --- Decisión (sin red ni base de datos: fácil de probar) ------------------------


def decidir(
    parcel: Parcel,
    humedad: Optional[float],
    humedad_baja: Optional[float],
    humedad_ok_min: Optional[float],
    dias: Optional[list[DiaPrevision]],
) -> RiegoOut:
    """humedad: lectura actual del suelo (%); humedad_baja: umbral de alerta;
    humedad_ok_min: límite inferior del tempero. Cualquiera puede faltar."""
    dosis_max = DOSIS_MAXIMA_MM.get(parcel.soil_type, DOSIS_POR_DEFECTO_MM)
    base = dict(
        parcel_id=parcel.id,
        parcel=parcel.name,
        kc=parcel.kc,
        crop=parcel.crop,
        indoor_cover=parcel.indoor_cover,
        dosis_maxima_mm=dosis_max,
        humedad_suelo=humedad,
        fuente="open-meteo" if dias else "sensores",
    )

    seco = humedad is not None and humedad_baja is not None and humedad <= humedad_baja
    justo = humedad is not None and humedad_ok_min is not None and humedad < humedad_ok_min
    et0 = etc = lluvia = None
    necesidad = 0.0
    if dias:
        et0 = sum(d.et0_mm for d in dias) / len(dias)
        etc = et0 * parcel.kc
        # En invernadero no entra la lluvia.
        lluvia = 0.0 if parcel.indoor_cover else sum(
            d.lluvia_mm * LLUVIA_UTIL for d in dias if d.lluvia_mm >= LLUVIA_MINIMA
        )
        necesidad = max(0.0, etc * len(dias) - lluvia)
        base.update(
            dias=dias,
            et0_mm_dia=round(et0, 2),
            etc_mm_dia=round(etc, 2),
            lluvia_mm=round(lluvia, 1),
        )

    def litros(mm: float) -> float:
        return round(mm * (parcel.area_ha or 0) * 10_000, -1) if parcel.area_ha else 0.0

    def salida(decision: str, titulo: str, detalle: str, mm: float = 0.0) -> RiegoOut:
        return RiegoOut(decision=decision, titulo=titulo, detalle=detalle, mm=round(mm, 1), litros_total=litros(mm), **base)

    nombre = texto.label("humedad_suelo").lower()
    humedad_txt = f"{texto.fmt(round(humedad))} %" if humedad is not None else None

    if seco or justo:
        # El suelo ya lo pide. La dosis cubre lo que se evaporará, sin pasar de la que aguanta el suelo.
        mm = min(dosis_max, max(5.0, necesidad)) if dias else 0.0
        lluvia_pronto = bool(dias) and not parcel.indoor_cover and dias[0].lluvia_mm + (dias[1].lluvia_mm if len(dias) > 1 else 0) >= 8
        if lluvia_pronto and not seco:
            return salida(
                "esperar_lluvia",
                "Esperar a la lluvia",
                f"La {nombre} está al {humedad_txt}, algo baja, pero se esperan "
                f"{texto.fmt(sum(d.lluvia_mm for d in dias[:2]))} mm en 48 h.",
            )
        motivo = f"La {nombre} está al {humedad_txt}, " + ("por debajo del umbral" if seco else "por debajo del tempero") + "."
        if dias:
            motivo += f" Se evaporan unos {texto.fmt(etc)} mm al día ({parcel.crop}, kc {texto.fmt(parcel.kc)})."
        return salida("regar", "Regar hoy", motivo, mm)

    if not dias:
        if humedad is None:
            return salida("no_regar", "Sin datos para decidir", "Todavía no hay lecturas de humedad del suelo ni previsión del tiempo.")
        return salida("no_regar", "No hace falta regar", f"La {nombre} está al {humedad_txt}. No hay previsión del tiempo; se decide solo con el sensor.")

    if lluvia >= max(5.0, etc * len(dias)) and not parcel.indoor_cover:
        return salida(
            "esperar_lluvia",
            "La lluvia lo cubre",
            f"Se esperan {texto.fmt(lluvia)} mm útiles en {len(dias)} días, más de los {texto.fmt(etc * len(dias))} mm que evaporará el cultivo.",
        )

    estado = f"La {nombre} está al {humedad_txt}. " if humedad_txt else ""
    if humedad is not None and humedad_ok_min is not None:
        # Margen: puntos de humedad que faltan para llegar al límite bajo del tempero.
        margen = humedad - humedad_ok_min
        # Una pérdida diaria de ~1 punto por cada mm de ETc es una aproximación prudente.
        dias_aguante = margen / etc if etc else None
        if dias_aguante is not None and dias_aguante < DIAS:
            return salida(
                "regar",
                "Regar en 1-2 días",
                estado + f"Con {texto.fmt(etc)} mm de evaporación diaria llegará al límite del tempero en unos {max(1, round(dias_aguante))} días.",
                min(dosis_max, max(5.0, etc * 2)),
            )
    return salida("no_regar", "No hace falta regar", estado + f"Se evaporan {texto.fmt(etc)} mm al día y aún hay agua de sobra en el suelo.")


def sin_ubicacion(parcel: Parcel) -> RiegoOut:
    return RiegoOut(
        parcel_id=parcel.id,
        parcel=parcel.name,
        decision="sin_ubicacion",
        titulo="Falta la ubicación",
        detalle="Marca la parcela en el mapa de Gestión para consultar el tiempo en su zona.",
        fuente="sensores",
        dosis_maxima_mm=DOSIS_MAXIMA_MM.get(parcel.soil_type, DOSIS_POR_DEFECTO_MM),
        kc=parcel.kc,
        crop=parcel.crop,
        indoor_cover=parcel.indoor_cover,
        humedad_suelo=None,
    )


# --- Con base de datos -----------------------------------------------------------


def recomendar(session: Session, parcel: Parcel, descargar: Optional[Callable] = None) -> RiegoOut:
    """Recomendación para una parcela, leyendo sus sensores y la previsión."""
    sensors = session.exec(
        select(Sensor).where(Sensor.parcel_id == parcel.id, Sensor.type == "humedad_suelo").order_by(Sensor.id)
    ).all()
    recent = []
    for sensor in sensors:
        last = services.last_reading(session, sensor)
        if last is None or services.sensor_is_stale(sensor, last):
            continue
        if sensor.expected_seconds is None and utcnow() - services.to_utc(last.timestamp) > timedelta(hours=1):
            continue
        if sensor.unit == "%" and (sensor.threshold_low is not None or sensor.range_low is not None):
            recent.append((services.to_utc(last.timestamp), sensor, last.value))
    if not recent and (parcel.lat is None or parcel.lon is None):
        return sin_ubicacion(parcel)
    if not recent:
        return RiegoOut(
            parcel_id=parcel.id, parcel=parcel.name, decision="sin_datos", titulo="Faltan datos para decidir",
            detalle="Hace falta una lectura reciente de humedad del suelo y un límite inferior configurado.",
            fuente="sensores", dosis_maxima_mm=DOSIS_MAXIMA_MM.get(parcel.soil_type, DOSIS_POR_DEFECTO_MM),
            kc=parcel.kc, crop=parcel.crop, indoor_cover=parcel.indoor_cover,
        )
    _, sensor, humidity = max(recent, key=lambda reading: reading[0])
    if parcel.lat is None or parcel.lon is None:
        result = decidir(parcel, humidity, sensor.threshold_low, sensor.range_low, None)
        if result.decision == "no_regar":
            return sin_ubicacion(parcel).model_copy(update={"humedad_suelo": humidity})
        return result
    return decidir(parcel, humidity, sensor.threshold_low, sensor.range_low, prevision(parcel.lat, parcel.lon, descargar))
