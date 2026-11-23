# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Carga datos de ejemplo: usuarios, parcelas y sensores.

Uso:
    python -m backend.seed            # crea lo que falte
    python -m backend.seed --history  # además, 24 h de lecturas simuladas
"""

import argparse
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from backend import db
from backend.models import Parcel, Sensor, User
from backend.security import hash_password
from backend.services import add_reading
from simulator.model import SENSOR_BIAS, SENSOR_PROFILES, simulated_value

USERS = [
    ("admin", "admin123", "admin"),
    ("tecnico", "tecnico123", "tecnico"),
    ("simulador", "simulador123", "tecnico"),
]

# Las 6 parcelas de la maqueta de la landing: id, nombre, superficie (ha)
PARCELS = [
    (1, "Olivar", 3.1),
    (2, "Almendros", 2.2),
    (3, "Aguacates", 1.6),
    (4, "Maíz", 2.8),
    (5, "Tierra labrada", 2.4),
    (6, "Finca del sur", 1.7),
]
LOCATION = "Costa Tropical (Granada)"

# Cada parcela lleva 3 sensores: temperatura (t), humedad del suelo (hs) y luz (l).
# Ids: t001..t006, hs001..hs006, l001..l006 (el número es el de la parcela).
SENSORS = [
    (f"{prefix}{pid:03d}", pid, kind)
    for pid, _, _ in PARCELS
    for prefix, kind in (("t", "temperatura"), ("hs", "humedad_suelo"), ("l", "luminosidad"))
]


def seed(session: Session) -> None:
    for username, password, role in USERS:
        if not session.exec(select(User).where(User.username == username)).first():
            session.add(User(username=username, password_hash=hash_password(password), role=role))
    for pid, name, area in PARCELS:
        if session.get(Parcel, pid) is None:
            session.add(Parcel(id=pid, name=name, location=LOCATION, area_ha=area))
    session.commit()
    for sid, pid, kind in SENSORS:
        if session.get(Sensor, sid) is None:
            prof = SENSOR_PROFILES[kind]
            session.add(
                Sensor(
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
    session.commit()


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
