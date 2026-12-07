# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Carga datos de ejemplo: usuarios, parcelas y sensores.

Uso:
    python -m backend.seed            # crea lo que falte
    python -m backend.seed --history  # además, 24 h de lecturas simuladas
"""

import argparse
import json
import math
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from backend import db, limits
from backend.cultivos import kc_de
from backend.models import AccessGrant, Parcel, Sensor, User
from backend.organization import default_holding, lock_permissions
from backend.security import hash_password
from backend.services import add_reading
from simulator.model import SENSOR_BIAS, SENSOR_PROFILES, simulated_value

USERS = [
    ("admin", "admin123", "admin"),
    ("tecnico", "tecnico123", "tecnico"),
    ("simulador", "simulador123", "simulator"),
]

# Las 6 parcelas de la maqueta de la landing:
# id, nombre, superficie (ha), latitud, longitud, cultivo, suelo, invernadero.
# Posiciones, cultivos y suelos son de ejemplo; el admin los cambia en la pantalla de gestión.
PARCELS = [
    (1, "Olivar", 3.1, 36.7420, -3.6850, "olivo", "franco_arcilloso", False),
    (2, "Almendros", 2.2, 36.7510, -3.6620, "almendro", "franco_arenoso", False),
    (3, "Aguacates", 1.6, 36.7330, -3.6480, "aguacate", "franco_arenoso", False),
    (4, "Maíz", 2.8, 36.7580, -3.6310, "maiz", "franco", False),
    (5, "Tierra labrada", 2.4, 36.7460, -3.6100, "cereal", "arcilloso", False),
    (6, "Finca del sur", 1.7, 36.7270, -3.6230, "chirimoyo", "franco_arenoso", False),
]
LOCATION = "Costa Tropical (Granada)"
# Zona (sitio) de cada parcela, para agruparlas. Son de ejemplo.
ZONAS = {1: "Jaén", 2: "Granada", 3: "Costa Tropical", 4: "Granada", 5: "Jaén", 6: "Costa Tropical"}

# Cada parcela lleva 3 sensores: temperatura (t), humedad del suelo (hs) y luz (l).
# Ids: t001..t006, hs001..hs006, l001..l006 (el número es el de la parcela).
def rectangulo(lat: float, lon: float, area_ha: float) -> list[list[float]]:
    """Contorno de ejemplo: un rectángulo 3:2 de la superficie dada, centrado en la posición."""
    m2 = area_ha * 10_000
    ancho = math.sqrt(m2 * 1.5)
    alto = m2 / ancho
    dlat = alto / 2 / 110_540
    dlon = ancho / 2 / (111_320 * math.cos(math.radians(lat)))
    return [
        [round(lat + dlat, 6), round(lon - dlon, 6)],
        [round(lat + dlat, 6), round(lon + dlon, 6)],
        [round(lat - dlat, 6), round(lon + dlon, 6)],
        [round(lat - dlat, 6), round(lon - dlon, 6)],
    ]


# Dónde queda cada tipo de sensor dentro del contorno (fracción del ancho y del alto desde el centro).
POSICION_SENSOR = {"temperatura": (-0.25, 0.25), "humedad_suelo": (0.1, -0.15), "luminosidad": (0.3, 0.2)}


def posicion_sensor(poligono: list[list[float]], tipo: str) -> tuple[float, float]:
    norte, sur = poligono[0][0], poligono[2][0]
    oeste, este = poligono[0][1], poligono[1][1]
    fx, fy = POSICION_SENSOR.get(tipo, (0.0, 0.0))
    return round((norte + sur) / 2 + fy * (norte - sur), 6), round((oeste + este) / 2 + fx * (este - oeste), 6)


SENSORS = [
    (f"{prefix}{pid:03d}", pid, kind)
    for pid, *_ in PARCELS
    for prefix, kind in (("t", "temperatura"), ("hs", "humedad_suelo"), ("l", "luminosidad"))
]


def seed(session: Session) -> None:
    lock_permissions(session)
    nuevo_tecnico = session.exec(select(User.id).where(User.username == "tecnico")).first() is None
    for username, password, role in USERS:
        if not session.exec(select(User).where(User.username == username)).first():
            session.add(User(username=username, password_hash=hash_password(password), role=role))
    holding = default_holding(session)
    for pid, name, area, lat, lon, cultivo, suelo, invernadero in PARCELS:
        if session.get(Parcel, pid) is None:
            session.add(
                Parcel(
                    id=pid, holding_id=holding.id, name=name, location=LOCATION, zone=ZONAS.get(pid, ""),
                    area_ha=area, lat=lat, lon=lon,
                    polygon=json.dumps(rectangulo(lat, lon, area)),
                    crop=cultivo, soil_type=suelo, kc=kc_de(cultivo), indoor_cover=invernadero,
                )
            )
    session.commit()
    for sid, pid, kind in SENSORS:
        parcela = session.get(Parcel, pid)
        if parcela.holding_id == holding.id and session.get(Sensor, sid) is None:
            prof = SENSOR_PROFILES[kind]
            lat_s, lon_s = posicion_sensor(json.loads(parcela.polygon), kind) if parcela and parcela.polygon else (None, None)
            session.add(
                Sensor(
                    lat=lat_s,
                    lon=lon_s,
                    id=sid,
                    parcel_id=pid,
                    type=kind,
                    unit=prof["unit"],
                    description=prof["description"],
                    threshold_low=prof["low"],
                    threshold_high=prof["high"],
                    range_low=prof["range_low"],
                    range_high=prof["range_high"],
                )
            )
    technician = session.exec(select(User).where(User.username == "tecnico")).one()
    # Solo concede acceso al crear la cuenta de demostración.
    if nuevo_tecnico:
        for parcel_id, *_ in PARCELS:
            if session.get(Parcel, parcel_id).holding_id == holding.id:
                session.add(AccessGrant(user_id=technician.id, parcel_id=parcel_id, role="editor"))
    session.commit()
    limits.migrate(session)


def seed_history(session: Session, hours: int = 24, step_minutes: int = 15) -> int:
    """Rellena lecturas pasadas para que las gráficas tengan algo que enseñar."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    n = 0
    for sensor in session.exec(select(Sensor)).all():
        t = now - timedelta(hours=hours)
        while t <= now:
            add_reading(
                session, sensor, simulated_value(sensor.type, t, bias=SENSOR_BIAS.get(sensor.id, 0.0)), timestamp=t
            )
            t += timedelta(minutes=step_minutes)
            n += 1
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--history", action="store_true", help="genera 24 h de lecturas de ejemplo")
    args = parser.parse_args()
    db.init_db()
    with Session(db.engine) as session:
        seed(session)
        print("Usuarios, parcelas y sensores listos.")
        if args.history:
            print(f"Lecturas generadas: {seed_history(session)}")


if __name__ == "__main__":
    main()
