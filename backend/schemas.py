# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Formatos JSON de entrada y salida de la API."""

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


def iso(dt: datetime) -> str:
    """Fecha en ISO 8601 UTC con 'Z', como en el ejemplo de las bases."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.replace(microsecond=0, tzinfo=None).isoformat() + "Z"


class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class ParcelOut(BaseModel):
    id: int
    name: str
    location: str
    area_ha: Optional[float] = None
    sensor_count: int = 0


class SensorOut(BaseModel):
    id: str
    parcel_id: int
    type: str
    unit: str
    description: str
    threshold_low: Optional[float]
    threshold_high: Optional[float]
    range_low: Optional[float] = None
    range_high: Optional[float] = None


class ParcelIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    location: str = Field("", max_length=120)
    area_ha: Optional[float] = Field(None, gt=0, le=100000)


class ParcelUpdate(BaseModel):
    """Todos los campos son opcionales: solo cambia lo que se envía."""

    name: Optional[str] = Field(None, min_length=1, max_length=80)
    location: Optional[str] = Field(None, max_length=120)
    area_ha: Optional[float] = Field(None, gt=0, le=100000)


def _check_orden(low: Optional[float], high: Optional[float], nombre: str) -> None:
    if low is not None and high is not None and low >= high:
        raise ValueError(f"{nombre}: el mínimo debe ser menor que el máximo")


class SensorUpdate(BaseModel):
    """Cambios de un sensor. Para quitar un umbral, envía null."""

    parcel_id: Optional[int] = None
    type: Optional[str] = Field(None, min_length=1, max_length=40)
    unit: Optional[str] = Field(None, min_length=1, max_length=12)
    description: Optional[str] = Field(None, max_length=200)
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    range_low: Optional[float] = None
    range_high: Optional[float] = None

    @model_validator(mode="after")
    def _orden(self):
        _check_orden(self.threshold_low, self.threshold_high, "umbrales")
        _check_orden(self.range_low, self.range_high, "rango bueno")
        return self


class SensorIn(SensorUpdate):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,19}$", description="Identificador, p. ej. t007")
    parcel_id: int
    type: str = Field(min_length=1, max_length=40)
    unit: str = Field(min_length=1, max_length=12)
    description: str = Field("", max_length=200)


class DataIn(BaseModel):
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


class ParcelSummary(BaseModel):
    id: int
    name: str
    location: str
    area_ha: Optional[float] = None
    sensors: list[SensorSummary]


class DashboardOut(BaseModel):
    generated_at: str
    parcels: list[ParcelSummary]
    open_alerts: list[AlertOut]
