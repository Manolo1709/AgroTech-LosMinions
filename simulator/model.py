# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo sencillo de cómo varía cada tipo de sensor a lo largo del día.

Cada valor = base + amplitud * ciclo diario + ruido. El ciclo diario tiene su
máximo a las 15:00 (hora solar aproximada) y su mínimo de madrugada.
"""

import math
import random
from datetime import datetime

SENSOR_PROFILES: dict[str, dict] = {
    "temperatura": {
        "unit": "ºC",
        "description": "Temperatura del aire",
        "base": 22.0, "amp": 6.0, "noise": 0.6, "min": -10, "max": 50,
        "low": 5.0, "high": 35.0,        # umbrales de alerta
        "range_low": 16.0, "range_high": 28.0,  # rango bueno ("tempero")
    },
    "humedad_suelo": {
        "unit": "%",
        "description": "Humedad volumétrica del suelo",
        # Baja cuando hace calor (evaporación), por eso amplitud negativa.
        "base": 35.0, "amp": -7.0, "noise": 1.2, "min": 0, "max": 100,
        "low": 20.0, "high": 70.0,
        "range_low": 30.0, "range_high": 60.0,
    },
    "luminosidad": {
        "unit": "lux",
        "description": "Iluminancia",
        "base": 0.0, "amp": 0.0, "noise": 1500.0, "min": 0, "max": 120000,
        "low": None, "high": 100000.0,
        "range_low": None, "range_high": None,
    },
    "humedad_ambiente": {
        "unit": "%",
        "description": "Humedad relativa del aire",
        "base": 60.0, "amp": -15.0, "noise": 2.0, "min": 0, "max": 100,
        "low": 30.0, "high": 90.0,
        "range_low": 40.0, "range_high": 75.0,
    },
}


# Desvío fijo por sensor para que la demo tenga parcelas en distintos estados:
# una encharcada, una seca y una con calor.
SENSOR_BIAS: dict[str, float] = {
    "hs005": 40.0,   # Tierra labrada: encharcada
    "hs006": -17.0,  # Finca del sur: seca
    "t003": 8.0,     # Aguacates: calor por la tarde
}


def daily_cycle(t: datetime) -> float:
    """Entre -1 (03:00) y 1 (15:00)."""
    hours = t.hour + t.minute / 60
    return math.cos((hours - 15) / 24 * 2 * math.pi)


def simulated_value(
    kind: str, t: datetime, rng: random.Random | None = None, bias: float = 0.0
) -> float:
    rng = rng or random
    p = SENSOR_PROFILES[kind]
    if kind == "luminosidad":
        # Noche = 0; de día una campana con máximo a mediodía (~80 000 lux).
        hours = t.hour + t.minute / 60
        sun = max(0.0, math.sin((hours - 7) / 13 * math.pi)) if 7 <= hours <= 20 else 0.0
        value = 80000 * sun + (rng.gauss(0, p["noise"]) if sun > 0 else 0)
    else:
        value = p["base"] + p["amp"] * daily_cycle(t) + rng.gauss(0, p["noise"]) + bias
    return round(min(max(value, p["min"]), p["max"]), 2)
