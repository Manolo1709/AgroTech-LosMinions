# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Formatos JSON de entrada y salida de la API."""

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field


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
    sensor_count: int = 0


class SensorOut(BaseModel):
    id: str
    parcel_id: int
    type: str
    unit: str
    description: str
    threshold_low: Optional[float]
    threshold_high: Optional[float]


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
    message: str
    value: Optional[float]
    acknowledged: bool


class DataPostOut(BaseModel):
    data: DataOut
    alert: Optional[AlertOut] = None


class SensorSummary(BaseModel):
    id: str
    type: str
    unit: str
    last: Optional[DataOut] = None
    status: str = Field(description="OK, LOW, HIGH o SIN_DATOS")


class ParcelSummary(BaseModel):
    id: int
    name: str
    location: str
    sensors: list[SensorSummary]


class DashboardOut(BaseModel):
    generated_at: str
    parcels: list[ParcelSummary]
    open_alerts: list[AlertOut]
