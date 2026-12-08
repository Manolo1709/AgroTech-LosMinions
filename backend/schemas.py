# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Formatos JSON de entrada y salida de la API."""

import re
from datetime import date, datetime, timezone
from typing import Any, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.cultivos import SUELOS
from backend.tiempo import HoraTiempo


def iso(dt: datetime) -> str:
    """Fecha en ISO 8601 UTC con 'Z', como en el ejemplo de las bases."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.replace(microsecond=0, tzinfo=None).isoformat() + "Z"


class ApiInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LoginIn(ApiInput):
    username: str = Field(max_length=80)
    password: str = Field(max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class ParcelOut(BaseModel):
    id: int
    holding_id: int | None = None
    role: str | None = None
    name: str
    location: str
    zone: str = ""
    area_ha: Optional[float] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    # Contorno de la parcela: lista de [latitud, longitud].
    polygon: Optional[list[list[float]]] = None
    photo_url: Optional[str] = None
    crop: str = "aguacate"
    soil_type: str = "franco_arenoso"
    kc: float = 0.85
    indoor_cover: bool = False
    sensor_count: int = 0


class SensorOut(BaseModel):
    id: str
    parcel_id: int
    type: str
    unit: str
    description: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    threshold_low: Optional[float]
    threshold_high: Optional[float]
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    lat: Optional[float] = None
    lon: Optional[float] = None


def _check_agronomia(crop, soil_type):
    if crop is not None and not re.fullmatch(r"[a-z0-9_]{2,30}", crop):
        raise ValueError("cultivo: minúsculas, números o guion bajo (por ejemplo aguacate)")
    if soil_type is not None and soil_type not in SUELOS:
        raise ValueError("tipo de suelo no válido: " + ", ".join(SUELOS))


def _check_photo_url(value: str | None) -> None:
    if value is None:
        return
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or any(c.isspace() for c in value):
        raise ValueError("La foto necesita un enlace HTTPS sin credenciales")


def _check_polygon(polygon):
    if polygon is None:
        return polygon
    if len(polygon) < 3:
        raise ValueError("el contorno necesita al menos 3 puntos")
    if len(polygon) > 500:
        raise ValueError("el contorno tiene demasiados puntos (máximo 500)")
    for punto in polygon:
        if len(punto) != 2 or not (-90 <= punto[0] <= 90) or not (-180 <= punto[1] <= 180):
            raise ValueError("cada punto del contorno es [latitud, longitud] válido")
    return polygon


class ParcelIn(ApiInput):
    name: str = Field(min_length=1, max_length=80)
    holding_id: int | None = Field(default=None, gt=0)
    location: str = Field("", max_length=120)
    zone: str = Field("", max_length=60)
    area_ha: Optional[float] = Field(None, gt=0, le=100000)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)
    polygon: Optional[list[list[float]]] = None
    photo_url: Optional[str] = Field(None, max_length=2048)
    crop: str = "aguacate"
    soil_type: str = "franco_arenoso"
    # Si no se envía, se usa el kc típico del cultivo (backend/cultivos.py).
    kc: Optional[float] = Field(None, ge=0.1, le=1.6)
    indoor_cover: bool = False

    @model_validator(mode="after")
    def _posicion(self):
        _check_polygon(self.polygon)
        _check_agronomia(self.crop, self.soil_type)
        _check_photo_url(self.photo_url)
        if (self.lat is None) != (self.lon is None):
            raise ValueError("la posición necesita latitud y longitud")
        return self


class ParcelUpdate(ApiInput):
    """Todos los campos son opcionales: solo cambia lo que se envía."""

    name: Optional[str] = Field(None, min_length=1, max_length=80)
    location: Optional[str] = Field(None, max_length=120)
    zone: Optional[str] = Field(None, max_length=60)
    area_ha: Optional[float] = Field(None, gt=0, le=100000)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)
    polygon: Optional[list[list[float]]] = None
    photo_url: Optional[str] = Field(None, max_length=2048)
    crop: Optional[str] = None
    soil_type: Optional[str] = None
    kc: Optional[float] = Field(None, ge=0.1, le=1.6)
    indoor_cover: Optional[bool] = None

    @model_validator(mode="after")
    def _posicion(self):
        _check_polygon(self.polygon)
        _check_agronomia(self.crop, self.soil_type)
        _check_photo_url(self.photo_url)
        enviados = self.model_fields_set
        if ("lat" in enviados) != ("lon" in enviados) or (self.lat is None) != (self.lon is None):
            raise ValueError("la posición necesita latitud y longitud")
        return self


def _check_orden(low: Optional[float], high: Optional[float], nombre: str) -> None:
    if low is not None and high is not None and low >= high:
        raise ValueError(f"{nombre}: el mínimo debe ser menor que el máximo")


class SensorUpdate(ApiInput):
    """Cambios de un sensor. Para quitar un umbral, envía null."""

    parcel_id: Optional[int] = None
    type: Optional[str] = Field(None, min_length=1, max_length=40)
    unit: Optional[str] = Field(None, min_length=1, max_length=12)
    description: Optional[str] = Field(None, max_length=200)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    # Posición dentro de la finca: las dos o ninguna.
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def _orden(self):
        changed = self.model_fields_set
        if ("lat" in changed) != ("lon" in changed) or (self.lat is None) != (self.lon is None):
            raise ValueError("La posicion necesita latitud y longitud")
        _check_orden(self.threshold_low, self.threshold_high, "umbrales")
        _check_orden(self.range_low, self.range_high, "rango bueno")
        return self


class SensorIn(SensorUpdate):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,19}$", description="Identificador, p. ej. t007")
    parcel_id: int
    type: str = Field(min_length=1, max_length=40)
    unit: str = Field(min_length=1, max_length=12)
    description: str = Field("", max_length=200)


class DataIn(ApiInput):
    value: float
    # Si no se envía, se usa la hora del servidor.
    timestamp: Optional[datetime] = None
    # Mensaje original del dispositivo, se guarda tal cual en la columna raw.
    raw: Optional[dict[str, Any]] = None


class DataOut(BaseModel):
    """Mismo formato que el ejemplo de las bases técnicas."""

    sensor_id: str
    timestamp: str
    type: str
    value: float
    unit: str


class AlertOut(BaseModel):
    id: int
    sensor_id: str
    parcel_id: Optional[int] = None
    timestamp: str
    type: str
    # Título corto del aviso, p. ej. "Riego recomendado".
    title: str
    # Texto del aviso, p. ej. "Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h."
    message: str
    value: Optional[float]
    acknowledged: bool
    resolved: bool = False


class DataPostOut(BaseModel):
    data: DataOut
    alert: Optional[AlertOut] = None


class TrendPoint(BaseModel):
    timestamp: str
    value: float


class StatsBucket(BaseModel):
    """Resumen de las lecturas de una hora o de un día."""

    start: str
    count: int
    avg: float
    min: float
    max: float


class StatsOut(BaseModel):
    """Media, mínimo y máximo por hora o por día (para gráficas de más de 6 h)."""

    sensor_id: str
    type: str
    unit: str
    interval: str
    date_from: str
    date_to: str
    count: int
    avg: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    buckets: list[StatsBucket]


class TrendOut(BaseModel):
    """Datos de la tarjeta de sensor: últimas horas, cambio y rango bueno."""

    sensor_id: str
    type: str
    unit: str
    hours: int
    points: list[TrendPoint]
    delta: Optional[float] = None
    direction: str = Field(description="sube, baja, estable o sin_datos")
    text: str = Field(description='Frase lista para mostrar, p. ej. "Sube 3 puntos en las últimas 6 horas"')
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    state: str = Field(description="ok, vigilar, alerta o sin_datos")


class SensorSummary(BaseModel):
    source: str | None = None
    battery_pct: Optional[float] = None
    signal_dbm: Optional[float] = None
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    limit_override: bool = False
    stale: bool = False
    id: str
    type: str
    unit: str
    last: Optional[DataOut] = None
    # Estado de la tarjeta: ok, vigilar, alerta o sin_datos.
    state: str = "sin_datos"
    # Estado por umbrales: OK, LOW, HIGH o SIN_DATOS.
    status: str = Field(description="OK, LOW, HIGH o SIN_DATOS")
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    delta: Optional[float] = None
    trend_text: str = ""
    # True si el sensor lleva más de AGRO_STALE_MINUTES sin enviar lecturas.
    stale: bool = False
    minutes_since: Optional[int] = None


class ParcelSummary(BaseModel):
    photo_revision: Optional[str] = None
    permissions: dict[str, bool] = Field(default_factory=dict)
    id: int
    name: str
    location: str
    zone: str = ""
    area_ha: Optional[float] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    polygon: Optional[list[list[float]]] = None
    photo_url: Optional[str] = None
    crop: str = "aguacate"
    soil_type: str = "franco_arenoso"
    kc: float = 0.85
    indoor_cover: bool = False
    sensors: list[SensorSummary]


class DashboardOut(BaseModel):
    generated_at: str
    parcels: list[ParcelSummary]
    open_alerts: list[AlertOut]


class MLPredictionItem(BaseModel):
    parcel_id: int
    parcel_name: str
    crop: str
    soil_type: str
    status: str
    predicted_soil_moisture_pct: Optional[float] = None
    weather_date: Optional[str] = None
    prediction_date: Optional[str] = None
    weather_source: Optional[str] = None
    weather_features: Optional[dict[str, float]] = None
    synthetic_current_soil_moisture_pct: float


class MLPredictionsOut(BaseModel):
    generated_at: str
    model: str
    label_origin: str
    demo: bool
    warning: str
    predictions: list[MLPredictionItem]


class SeriesPoint(BaseModel):
    t: str = Field(description="Centro del tramo, ISO 8601 UTC")
    avg: float
    min: float
    max: float
    n: int = Field(description="Lecturas en ese tramo")


class SeriesSensor(BaseModel):
    sensor_id: str
    type: str
    label: str
    unit: str
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    points: list[SeriesPoint]


class SeriesAlert(BaseModel):
    t: str
    sensor_id: str
    type: str
    title: str
    message: str


class SeriesOut(BaseModel):
    """Todos los sensores de una parcela (y el tiempo exterior) para una sola gráfica."""

    parcel_id: int
    name: str
    date_from: str
    date_to: str
    now: str
    bucket_seconds: int = Field(description="Tamaño de cada tramo; baja al acercar el zoom")
    series: list[SeriesSensor]
    alerts: list[SeriesAlert]
    # Tiempo exterior por horas (Open-Meteo). None si la parcela no tiene posición,
    # el rango no lo cubre o el servicio no responde.
    weather: Optional[list[HoraTiempo]] = None


class MapSensor(BaseModel):
    id: str
    type: str
    unit: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    value: Optional[float] = None
    state: str = "sin_datos"  # ok, vigilar, alerta, sin_datos
    stale: bool = False


class MapParcel(BaseModel):
    id: int
    name: str
    can_edit_sensors: bool = False
    zone: str = ""
    crop: str = ""
    area_ha: Optional[float] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    polygon: Optional[list[list[float]]] = None
    # Peor estado de sus sensores: alerta, sin_senal, vigilar, ok o sin_datos.
    state: str = "sin_datos"
    soil_moisture: Optional[float] = Field(None, description="Última humedad del suelo (%) si hay lectura fiable")
    sensors: list[MapSensor] = []
    # Carpetas ("c12") y grupos ("g3") que la contienen, para buscarlas por carpeta en el mapa
    groups: list[str] = []


class MapGroup(BaseModel):
    """Carpeta personal o grupo de la explotación por el que se pueden encontrar fincas."""
    key: str
    name: str
    path: str
    kind: str  # carpeta o grupo
    count: int


class MapOut(BaseModel):
    generated_at: str
    parcels: list[MapParcel]
    groups: list[MapGroup] = []


class LogIn(ApiInput):
    kind: str = Field(description="nota o riego")
    text: str = Field("", max_length=500)
    mm: Optional[float] = Field(None, ge=0, le=500, description="Agua aportada (mm), solo en riegos")
    watered_area_ha: Optional[float] = Field(None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validar(self):
        self.text = self.text.strip()
        if self.kind not in ("nota", "riego"):
            raise ValueError("kind: nota o riego")
        if self.kind == "nota" and not self.text:
            raise ValueError("La nota no puede estar vacía")
        if self.kind == "riego" and self.mm is None and not self.text:
            raise ValueError("Indica los mm de agua o una nota")
        if self.watered_area_ha is not None and (self.kind != "riego" or self.mm is None):
            raise ValueError("La superficie regada requiere un riego con cantidad")
        return self


class LogEntry(BaseModel):
    t: str
    kind: str = Field(description="nota, riego o alerta")
    title: str
    text: str = ""
    mm: Optional[float] = None
    watered_area_ha: Optional[float] = None
    author: str = ""
    id: Optional[int] = None


class IrrigationIn(ApiInput):
    start: datetime = Field(description="Cuándo regar (ISO 8601; sin zona se entiende UTC)")
    mm: float = Field(gt=0, le=100, description="Agua a aportar (mm = l/m²)")
    note: str = Field("", max_length=200)


class IrrigationDone(ApiInput):
    mm: Optional[float] = Field(None, ge=0, le=100, description="Agua aplicada de verdad, si difiere de la programada")


class TreatmentIn(ApiInput):
    product: str = Field(max_length=100)
    applied_on: Optional[date] = None
    next_on: Optional[date] = None
    note: str = Field("", max_length=200)

    @model_validator(mode="after")
    def _validar(self):
        self.product = " ".join(self.product.split())
        self.note = self.note.strip()
        if not self.product or (self.applied_on is None and self.next_on is None):
            raise ValueError("Indica el producto y al menos una fecha")
        if self.applied_on and self.next_on and self.next_on <= self.applied_on:
            raise ValueError("La próxima aplicación debe ser posterior a la última")
        return self


class TreatmentOut(TreatmentIn):
    id: int
    parcel_id: int


class IrrigationOut(BaseModel):
    id: int
    parcel_id: int
    start: str
    mm: float
    note: str = ""
    status: str
    due: bool = Field(description="Pendiente y ya le toca")
    created_by: str = ""
    done_at: Optional[str] = None
    done_mm: Optional[float] = None
    liters: float = Field(0, description="Litros para toda la parcela (si se conoce su superficie)")


class ForecastChange(BaseModel):
    irrigation_id: int
    previous_mm: float
    current_mm: float
    previous_at: str
    current_at: str
    from_time: str
    to_time: str


class AgendaOut(BaseModel):
    irrigations: list[IrrigationOut]
    treatments: list[TreatmentOut]
    forecast_changes: list[ForecastChange] = Field(default_factory=list)
