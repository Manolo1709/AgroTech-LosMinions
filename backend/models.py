# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tablas de la base de datos, siguiendo el modelo de las bases técnicas del reto."""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import CheckConstraint, Column, Index, LargeBinary, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    display_name: str = ""
    password_hash: str
    role: str = "tecnico"  # "admin" | "tecnico" | "agricultor"
    session_version: Optional[str] = None
    email: str = ""
    avisos_email: bool = False
    email_enabled_at: Optional[datetime] = None
    email_google: str = ""  # cuenta de Google con la que puede entrar; solo la pone el administrador


class Holding(SQLModel, table=True):
    __tablename__ = "holdings"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    system_key: Optional[str] = Field(default=None, unique=True)


class RevokedSession(SQLModel, table=True):
    __tablename__ = "revoked_sessions"

    token_id: str = Field(primary_key=True)
    expires_at: datetime = Field(index=True)


class EmailDelivery(SQLModel, table=True):
    __tablename__ = "email_deliveries"

    alert_id: int = Field(primary_key=True)
    user_id: int = Field(primary_key=True)
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Parcel(SQLModel, table=True):
    __tablename__ = "parcels"

    id: Optional[int] = Field(default=None, primary_key=True)
    holding_id: int = Field(foreign_key="holdings.id", index=True)
    name: str
    location: str = ""
    zone: str = ""
    photo_url: Optional[str] = None
    open_meteo_example: Optional[bool] = None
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
    lat: Optional[float] = None
    lon: Optional[float] = None


class ParcelEvent(SQLModel, table=True):
    """Diario de la parcela: lo que se apunta a mano (notas, riegos)."""

    __tablename__ = "parcel_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", index=True)
    timestamp: datetime = Field(default_factory=utcnow, index=True)
    kind: str  # "nota" | "riego"
    text: str = ""
    mm: Optional[float] = None  # agua aportada, en riegos
    watered_area_ha: Optional[float] = None
    author: str = ""


class ParcelTreatment(SQLModel, table=True):
    __tablename__ = "parcel_treatments"
    __table_args__ = (UniqueConstraint("parcel_id", "product_key"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", index=True)
    product_key: str
    product: str
    applied_on: Optional[date] = None
    next_on: Optional[date] = None
    note: str = ""


class ScheduledIrrigation(SQLModel, table=True):
    """Riego programado: la app lo guarda y un dispositivo (la válvula) lo consulta y lo marca como hecho."""

    __tablename__ = "irrigations"

    id: Optional[int] = Field(default=None, primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", index=True)
    start: datetime = Field(index=True)  # UTC
    mm: float  # agua a aportar
    note: str = ""
    status: str = "pendiente"  # pendiente | hecho | cancelado
    created_by: str = ""
    done_at: Optional[datetime] = None
    done_mm: Optional[float] = None  # lo que dice el dispositivo que aplicó realmente


class RainForecast(SQLModel, table=True):
    __tablename__ = "rain_forecasts"
    id: Optional[int] = Field(default=None, primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", ondelete="CASCADE", index=True)
    captured_at: datetime = Field(index=True)
    coordinates: str
    hours_json: str


class SensorData(SQLModel, table=True):
    __tablename__ = "sensor_data"
    # Las consultas son "lecturas de ESTE sensor ordenadas por hora": sin este índice conjunto la base
    # tiene que ordenar todas las lecturas del sensor (cientos de miles) cada vez.
    __table_args__ = (Index("ix_sensor_data_sensor_ts", "sensor_id", "timestamp"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    sensor_id: str = Field(foreign_key="sensors.id", index=True)
    # Siempre en UTC; la API lo devuelve en ISO 8601 con "Z".
    timestamp: datetime = Field(default_factory=utcnow, index=True)
    value: float
    raw: Optional[str] = None  # JSON original recibido, opcional


class WeatherFetch(SQLModel, table=True):
    """Respuesta original de una fuente meteorológica, conservada para auditoría."""

    __tablename__ = "weather_fetches"

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str = Field(index=True)  # tilth_dashboard | open_meteo | ifapa_ria
    endpoint: str
    request_params: str = Field(sa_column=Column(Text, nullable=False))
    requested_at: datetime = Field(default_factory=utcnow, index=True)
    status_code: Optional[int] = None
    content_type: str = ""
    response_body: str = Field(sa_column=Column(Text, nullable=False))
    response_sha256: str = Field(index=True)
    scope: str = ""  # coordenadas o código de estación
    error: Optional[str] = None


class WeatherObservation(SQLModel, table=True):
    """Dato meteorológico o de sensor normalizado con origen y resolución."""

    __tablename__ = "weather_observations"
    __table_args__ = (Index("ix_weather_obs_source_point_time", "source", "point_id", "valid_from"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    observation_key: str = Field(unique=True, index=True)
    fetch_id: int = Field(foreign_key="weather_fetches.id", index=True)
    source: str = Field(index=True)
    point_id: str = Field(index=True)  # coordenadas Open-Meteo o provincia/estación IFAPA
    parcel_id: Optional[int] = Field(default=None, index=True)
    variable: str = Field(index=True)  # nombre normalizado
    source_variable: str
    value: float
    unit: str
    source_unit: str
    valid_from: datetime = Field(index=True)
    valid_to: Optional[datetime] = None
    local_date: Optional[str] = None
    resolution_seconds: int
    data_kind: str  # observation | forecast | reanalysis
    measurement_kind: str  # measured | modelled | provider_calculated
    issued_at: Optional[datetime] = Field(default=None, index=True)


class RiaStation(SQLModel, table=True):
    """Estación RIA que se usa para la selección automática por proximidad."""

    __tablename__ = "ria_stations"

    id: str = Field(primary_key=True)  # provincia:estación
    province_code: str
    station_code: str
    name: str = ""
    latitude: float
    longitude: float
    active: bool = True
    updated_at: datetime = Field(default_factory=utcnow)


class ParcelRiaStation(SQLModel, table=True):
    """Estación RIA activa más cercana, asignada automáticamente a una parcela."""

    __tablename__ = "parcel_ria_stations"

    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True)
    station_id: str = Field(foreign_key="ria_stations.id", index=True)
    distance_km: float
    assigned_at: datetime = Field(default_factory=utcnow)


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
    """Tabla anterior, conservada para importar bases de datos antiguas."""
    __tablename__ = "parcel_access"

    user_id: int = Field(foreign_key="users.id", primary_key=True)
    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True)
    edit_parcel: bool = False
    edit_limits: bool = False
    link_sensors: bool = False


class ParcelGroup(SQLModel, table=True):
    __tablename__ = "parcel_groups"

    id: Optional[int] = Field(default=None, primary_key=True)
    holding_id: int = Field(foreign_key="holdings.id", index=True)
    name: str


class GroupParcel(SQLModel, table=True):
    __tablename__ = "group_parcels"

    group_id: int = Field(foreign_key="parcel_groups.id", primary_key=True, ondelete="CASCADE")
    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True, index=True, ondelete="CASCADE")


class AccessGrant(SQLModel, table=True):
    __tablename__ = "access_grants"
    __table_args__ = (
        CheckConstraint("(CASE WHEN holding_id IS NULL THEN 0 ELSE 1 END) + "
                        "(CASE WHEN group_id IS NULL THEN 0 ELSE 1 END) + "
                        "(CASE WHEN parcel_id IS NULL THEN 0 ELSE 1 END) = 1"),
        CheckConstraint("(user_id IS NOT NULL AND email IS NULL) OR (user_id IS NULL AND email IS NOT NULL)"),
        CheckConstraint("role IN ('lector', 'revisor', 'editor', 'admin')"),
        *(UniqueConstraint(principal, scope) for principal in ("user_id", "email")
          for scope in ("holding_id", "group_id", "parcel_id")),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True, ondelete="CASCADE")
    email: Optional[str] = Field(default=None, index=True)
    holding_id: Optional[int] = Field(default=None, foreign_key="holdings.id", index=True, ondelete="CASCADE")
    group_id: Optional[int] = Field(default=None, foreign_key="parcel_groups.id", index=True, ondelete="CASCADE")
    parcel_id: Optional[int] = Field(default=None, foreign_key="parcels.id", index=True, ondelete="CASCADE")
    role: str


class PersonalFolder(SQLModel, table=True):
    __tablename__ = "personal_folders"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    parent_id: Optional[int] = Field(default=None, foreign_key="personal_folders.id", index=True)
    name: str


class FolderParcel(SQLModel, table=True):
    __tablename__ = "folder_parcels"

    user_id: int = Field(foreign_key="users.id", primary_key=True, ondelete="CASCADE")
    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True, index=True, ondelete="CASCADE")
    folder_id: int = Field(foreign_key="personal_folders.id", index=True, ondelete="CASCADE")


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


class IncidentReview(SQLModel, table=True):
    __tablename__ = "incident_reviews"
    id: str = Field(primary_key=True)
    alert_id: int = Field(foreign_key="alerts.id", ondelete="CASCADE", index=True)
    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE")
    author: str
    note: str = ""
    photo: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary))
    reviewed_at: datetime
    received_at: datetime = Field(default_factory=utcnow)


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


class ParcelImage(SQLModel, table=True):
    __tablename__ = "parcel_images"

    parcel_id: int = Field(foreign_key="parcels.id", primary_key=True)
    revision: str
    jpeg: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
