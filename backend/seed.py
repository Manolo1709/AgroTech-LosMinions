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
from simulator.model import SENSOR_PROFILES, simulated_value

USERS = [
    ("admin", "admin123", "admin"),
    ("tecnico", "tecnico123", "tecnico"),
    ("simulador", "simulador123", "tecnico"),
]

PARCELS = [
    (1, "Finca El Aguacate", "Motril (Granada)"),
    (2, "Invernadero La Chirimoya", "Almuñécar (Granada)"),
]

# id, parcela, tipo  (unidad, descripción y umbrales salen del perfil)
SENSORS = [
    ("t001", 1, "temperatura"),
    ("hs001", 1, "humedad_suelo"),
    ("l001", 1, "luminosidad"),
    ("ha001", 1, "humedad_ambiente"),
    ("t002", 2, "temperatura"),
    ("hs002", 2, "humedad_suelo"),
    ("l002", 2, "luminosidad"),
    ("ha002", 2, "humedad_ambiente"),
]


def seed(session: Session) -> None:
    for username, password, role in USERS:
        if not session.exec(select(User).where(User.username == username)).first():
            session.add(User(username=username, password_hash=hash_password(password), role=role))
    for pid, name, location in PARCELS:
        if session.get(Parcel, pid) is None:
            session.add(Parcel(id=pid, name=name, location=location))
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
            add_reading(session, sensor, simulated_value(sensor.type, t), timestamp=t)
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
