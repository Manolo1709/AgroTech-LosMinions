# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tablas de la base de datos, siguiendo el modelo de las bases técnicas del reto."""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    role: str = "tecnico"  # "admin" | "tecnico" | "agricultor"


class Parcel(SQLModel, table=True):
    __tablename__ = "parcels"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    location: str = ""
    photo_url: Optional[str] = None
    area_ha: Optional[float] = None  # superficie en hectáreas (opcional)
    # Posición en el mapa (opcional). El contorno es una lista JSON de [lat, lon].
    lat: Optional[float] = None
    lon: Optional[float] = None
    polygon: Optional[str] = None
    # Datos agronómicos para el modelo de riego (ver backend/cultivos.py).
    crop: str = "aguacate"  # aguacate, chirimoyo, mango, tomate...
    soil_type: str = "franco_arenoso"  # arenoso, franco_arenoso, franco, franco_arcilloso, arcilloso
    kc: float = 0.85  # coeficiente de cultivo (FAO)
    indoor_cover: bool = False  # True si es invernadero


class Sensor(SQLModel, table=True):
    __tablename__ = "sensors"

    id: str = Field(primary_key=True)  # p. ej. "t001"
    parcel_id: int = Field(foreign_key="parcels.id", index=True)
    type: str  # temperatura, humedad_suelo, luminosidad, humedad_ambiente...
    unit: str
    description: str = ""
    # Umbrales de ALERTA: fuera de ellos se crea una alerta LOW/HIGH.
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    # Rango "tempero" (el bueno): dentro = "ok"; fuera pero sin pasar los
    # umbrales = "vigilar". Es opcional; sin rango, solo hay ok/alerta.
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    limit_override: Optional[bool] = None
    expected_seconds: Optional[int] = None
    device_user_id: Optional[int] = None
    linked_at: Optional[datetime] = None


class SensorData(SQLModel, table=True):
    __tablename__ = "sensor_data"

    id: Optional[int] = Field(default=None, primary_key=True)
    sensor_id: str = Field(foreign_key="sensors.id", index=True)
    # Siempre en UTC; la API lo devuelve en ISO 8601 con "Z".
    timestamp: datetime = Field(default_factory=utcnow, index=True)
    value: float
    raw: Optional[str] = None  # JSON original recibido, opcional


class Alert(SQLModel, table=True):
    __tablename__ = "alerts"

    id: Optional[int] = Field(default=None, primary_key=True)
    sensor_id: str = Field(foreign_key="sensors.id", index=True)
    timestamp: datetime = Field(default_factory=utcnow, index=True)
    type: str  # "LOW" | "HIGH"
    message: str
    value: Optional[float] = None
    acknowledged: bool = False
    resolved: bool = False

class ParcelAccess(SQLModel, table=True):
    __tablename__ = "parcel_access"

    user_id: int = Field(foreign_key="users.id", primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True)
    edit_parcel: bool = False
    edit_limits: bool = False
    link_sensors: bool = False


class ParcelLimit(SQLModel, table=True):
    __tablename__ = "parcel_limits"

    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True)
    sensor_type: str = Field(primary_key=True)
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    range_low: Optional[float] = None
    range_high: Optional[float] = None


class SensorClaim(SQLModel, table=True):
    __tablename__ = "sensor_claims"

    code_hash: str = Field(primary_key=True)
    sensor_id: str = Field(unique=True)
    sensor_type: str
    unit: str
    expected_seconds: int
    device_user_id: int = Field(foreign_key="users.id")
    used_at: Optional[datetime] = None


class AlertSeen(SQLModel, table=True):
    __tablename__ = "alert_seen"

    alert_id: int = Field(foreign_key="alerts.id", primary_key=True)
    user_id: int = Field(foreign_key="users.id", primary_key=True)


class PushDevice(SQLModel, table=True):
    __tablename__ = "push_devices"

    token: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)


class PushDelivery(SQLModel, table=True):
    __tablename__ = "push_deliveries"

    alert_id: int = Field(foreign_key="alerts.id", primary_key=True)
    token: str = Field(primary_key=True)
    user_id: int
    sent: bool = False
