# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulador de sensores: envía lecturas a la API igual que lo haría un dispositivo.

Uso:
    python -m simulator.simulate                      # cada 5 s, todos los sensores
    python -m simulator.simulate --interval 2 --spike 0.1
    python -m simulator.simulate --url http://localhost:8000 --once

--spike es la probabilidad de forzar un valor fuera de umbral, para ver alertas
en la demo sin esperar a que haga calor de verdad.
"""

import argparse
import random
import time
from datetime import datetime, timezone

import httpx

from simulator.model import SENSOR_BIAS, SENSOR_PROFILES, simulated_value


def login(client: httpx.Client, user: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    r.raise_for_status()
    return r.json()["access_token"]


def all_sensors(client: httpx.Client) -> list[dict]:
    sensors = []
    for parcel in client.get("/api/parcels").json():
        sensors += client.get(f"/api/parcels/{parcel['id']}/sensors").json()
    return sensors


def spike_value(sensor: dict) -> float | None:
    low, high = sensor.get("threshold_low"), sensor.get("threshold_high")
    options = []
    if low is not None:
        options.append(round(low - abs(low) * 0.2 - 1, 2))
    if high is not None:
        options.append(round(high + abs(high) * 0.1 + 1, 2))
    return random.choice(options) if options else None


def tick(client: httpx.Client, sensors: list[dict], spike: float) -> None:
    now = datetime.now(timezone.utc)
    for s in sensors:
        if s["type"] not in SENSOR_PROFILES:
            continue
        value = simulated_value(s["type"], now, bias=SENSOR_BIAS.get(s["id"], 0.0))
        if random.random() < spike:
            value = spike_value(s) or value
        body = {
            "value": value,
            "timestamp": now.isoformat().replace("+00:00", "Z"),
            "raw": {"device": f"sim-{s['id']}", "battery": random.randint(70, 100)},
        }
        r = client.post(f"/api/sensors/{s['id']}/data", json=body)
        r.raise_for_status()
        alert = r.json().get("alert")
        mark = f"  ALERTA {alert['type']}" if alert else ""
        print(f"{now:%H:%M:%S} {s['id']:<6} {value:>10} {s['unit']}{mark}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--user", default="simulador")
    ap.add_argument("--password", default="simulador123")
    ap.add_argument("--interval", type=float, default=5.0, help="segundos entre envíos")
    ap.add_argument("--spike", type=float, default=0.03, help="probabilidad de valor fuera de umbral")
    ap.add_argument("--once", action="store_true", help="envía una sola ronda y termina")
    args = ap.parse_args()

    with httpx.Client(base_url=args.url, timeout=10) as client:
        token = login(client, args.user, args.password)
        client.headers["Authorization"] = f"Bearer {token}"
        sensors = all_sensors(client)
        print(f"Simulando {len(sensors)} sensores contra {args.url} (Ctrl+C para parar)")
        try:
            while True:
                tick(client, sensors, args.spike)
                if args.once:
                    break
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\nSimulador parado.")


if __name__ == "__main__":
    main()
