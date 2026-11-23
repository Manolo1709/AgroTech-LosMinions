# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generador de dataset histórico agronómico para entrenar los modelos de ML."""

import math
import random
from datetime import datetime, timedelta, timezone

import numpy as np

from ml.features import ANOMALY_COLUMNS, FEATURE_COLUMNS, build_feature_dict, compute_vpd

RISK_LABELS = ["OPTIMO", "VIGILAR", "RIEGO_URGENTE", "ENCHARCADO"]


def _classify_agronomic_state(soil_4h: float, current_soil: float, vpd: float, dew_diff: float) -> str:
    """Determina la clase agronómica objetivo según humedad futura y condiciones microclimáticas."""
    if soil_4h > 58.0 or current_soil > 60.0:
        return "ENCHARCADO"
    if soil_4h < 22.0 or (soil_4h < 25.0 and vpd > 1.65):
        return "RIEGO_URGENTE"
    if soil_4h < 29.0 or vpd > 1.45 or (dew_diff < 1.5 and current_soil > 48.0):
        return "VIGILAR"
    return "OPTIMO"


def generate_training_data(
    days: int = 90,
    step_minutes: int = 15,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Genera matrices (X_agro, y_soil_4h, y_risk, X_anomaly) sobre una serie temporal continua."""
    rng = random.Random(seed)
    total_steps = (days * 24 * 60) // step_minutes
    horizon_steps = (4 * 60) // step_minutes  # 4 horas = 16 pasos de 15 min
    window_steps = (2 * 60) // step_minutes   # Ventana de 2 horas para pendientes

    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    timestamps: list[datetime] = []
    temps: list[float] = []
    soils: list[float] = []
    lights: list[float] = []
    air_hums: list[float] = []

    # Estado inicial del suelo (en tempero)
    soil = 38.0
    # Variación lenta multi-día (frentes cálidos / nublados)
    weather_wave = 0.0

    for step in range(total_steps + horizon_steps + 1):
        t = start + timedelta(minutes=step * step_minutes)
        timestamps.append(t)

        if step % (24 * 4) == 0:
            weather_wave = rng.uniform(-3.5, 4.5)

        hours = t.hour + t.minute / 60.0
        cycle = math.cos((hours - 15.0) / 24.0 * 2.0 * math.pi)

        # Nubes aleatorias suaves por día
        cloud_factor = 0.45 if (step // (24 * 4)) % 7 == 0 else 1.0
        sun = max(0.0, math.sin((hours - 7.0) / 13.0 * math.pi)) if 7.0 <= hours <= 20.0 else 0.0
        light = max(0.0, 82000.0 * sun * cloud_factor + (rng.gauss(0, 1200) if sun > 0 else 0.0))

        temp = 20.5 + weather_wave + 7.5 * cycle + rng.gauss(0, 0.45)
        temp = min(max(temp, 2.0), 44.0)

        air_hum = 62.0 - weather_wave * 1.8 - 14.0 * cycle + rng.gauss(0, 1.8)
        air_hum = min(max(air_hum, 22.0), 96.0)

        # Dinámica física de pérdida/ganancia de humedad del suelo
        vpd = compute_vpd(temp, air_hum)
        et_loss = (0.04 + 0.14 * max(0.0, vpd) + 0.12 * (light / 80000.0)) * (step_minutes / 60.0)
        drainage = max(0.0, (soil - 48.0) * 0.06) * (step_minutes / 60.0)
        soil = soil - et_loss - drainage + rng.gauss(0, 0.12)

        # Simulación de riego cuando baja el tempero o lluvia ocasional
        if soil < rng.uniform(20.5, 25.5) and 6 <= t.hour <= 20:
            soil += rng.uniform(16.0, 24.0)
        elif rng.random() < 0.0025:
            # Lluvia puntual o riego excesivo
            soil += rng.uniform(14.0, 26.0)

        soil = min(max(soil, 8.0), 72.0)

        temps.append(round(temp, 2))
        soils.append(round(soil, 2))
        lights.append(round(light, 2))
        air_hums.append(round(air_hum, 2))

    X_agro: list[list[float]] = []
    y_soil_4h: list[float] = []
    y_risk: list[str] = []
    X_anomaly: list[list[float]] = []

    for i in range(window_steps, total_steps):
        t = timestamps[i]
        latest = {
            "temperatura": temps[i],
            "humedad_suelo": soils[i],
            "luminosidad": lights[i],
            "humedad_ambiente": air_hums[i],
        }
        recent = {
            "temperatura": list(zip(timestamps[i - window_steps : i + 1], temps[i - window_steps : i + 1])),
            "humedad_suelo": list(zip(timestamps[i - window_steps : i + 1], soils[i - window_steps : i + 1])),
        }
        feats = build_feature_dict(latest, recent, t)

        soil_future = soils[i + horizon_steps]
        risk_label = _classify_agronomic_state(
            soil_4h=soil_future,
            current_soil=soils[i],
            vpd=feats["vpd_kpa"],
            dew_diff=feats["dew_point_diff"],
        )

        X_agro.append([feats[col] for col in FEATURE_COLUMNS])
        y_soil_4h.append(soil_future)
        y_risk.append(risk_label)
        X_anomaly.append([feats[col] for col in ANOMALY_COLUMNS])

    return (
        np.array(X_agro, dtype=float),
        np.array(y_soil_4h, dtype=float),
        np.array(y_risk, dtype=str),
        np.array(X_anomaly, dtype=float),
    )