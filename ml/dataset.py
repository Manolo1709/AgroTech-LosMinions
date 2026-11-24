# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Construcción de matrices de entrenamiento y validación desde el generador híbrido."""

from typing import Sequence

import numpy as np

from ml.features import ANOMALY_COLUMNS, FEATURE_COLUMNS, build_feature_dict
from simulator.agro_generator import (
    PARCEL_PROFILES,
    agronomic_risk_rule,
    simulate_parcel_series,
)


def build_matrices_for_scenarios(
    scenarios: Sequence[str],
    days_per_scenario: int = 45,
    step_minutes: int = 15,
    seed: int = 42,
    use_real_weather: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Construye (X_agro, y_soil_4h, y_risk, X_anomaly, y_is_fault) desde el generador híbrido."""
    horizon_steps = (4 * 60) // step_minutes  # 4 horas = 16 pasos de 15 min
    window_steps = (2 * 60) // step_minutes   # Ventana de 2 horas para pendientes

    X_agro: list[list[float]] = []
    y_soil_4h: list[float] = []
    y_risk: list[str] = []
    X_anomaly: list[list[float]] = []
    y_is_fault: list[int] = []

    for pid, profile in PARCEL_PROFILES.items():
        for sc in scenarios:
            series = simulate_parcel_series(
                parcel_id=pid,
                scenario=sc,
                days=days_per_scenario,
                step_minutes=step_minutes,
                seed=seed,
                use_real_weather=use_real_weather,
            )
            limit = len(series) - horizon_steps
            for i in range(window_steps, limit):
                curr = series[i]
                future = series[i + horizon_steps]
                window = series[i - window_steps : i + 1]

                latest = {
                    "temperatura": curr["temperatura"],
                    "humedad_suelo": curr["humedad_suelo"],
                    "luminosidad": curr["luminosidad"],
                    "humedad_ambiente": curr["humedad_ambiente"],
                }
                recent = {
                    "temperatura": [(r["timestamp"], r["temperatura"]) for r in window],
                    "humedad_suelo": [(r["timestamp"], r["humedad_suelo"]) for r in window],
                }
                feats = build_feature_dict(latest, recent, curr["timestamp"])

                risk_label = agronomic_risk_rule(
                    soil_moisture_4h=future["humedad_suelo"],
                    current_soil=curr["humedad_suelo"],
                    vpd_kpa=feats["vpd_kpa"],
                    dew_point_diff=feats["dew_point_diff"],
                    profile=profile,
                )

                X_agro.append([feats[col] for col in FEATURE_COLUMNS])
                y_soil_4h.append(future["humedad_suelo"])
                y_risk.append(risk_label)
                X_anomaly.append([feats[col] for col in ANOMALY_COLUMNS])
                y_is_fault.append(1 if curr["is_sensor_fault"] else 0)

    return (
        np.array(X_agro, dtype=float),
        np.array(y_soil_4h, dtype=float),
        np.array(y_risk, dtype=str),
        np.array(X_anomaly, dtype=float),
        np.array(y_is_fault, dtype=int),
    )