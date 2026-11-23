# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ingeniería de características agronómicas y de salud de sensores."""

import math
from datetime import datetime
from typing import Sequence

import numpy as np

FEATURE_COLUMNS = [
    "temperatura",
    "humedad_suelo",
    "luminosidad",
    "humedad_ambiente",
    "vpd_kpa",
    "dew_point_diff",
    "soil_slope_per_hour",
    "temp_slope_per_hour",
    "hour_sin",
    "hour_cos",
]

ANOMALY_COLUMNS = [
    "temperatura",
    "humedad_suelo",
    "luminosidad",
    "humedad_ambiente",
    "soil_std_window",
    "temp_std_window",
    "temp_max_step",
    "soil_max_step",
    "night_light_flag",
]


def compute_vpd(temp_c: float, rh_percent: float) -> float:
    """Calcula el Déficit de Presión de Vapor (VPD) en kPa (ecuación de Tetens)."""
    rh = min(max(rh_percent, 1.0), 100.0)
    svp = 0.61078 * math.exp((17.27 * temp_c) / (temp_c + 237.3))
    avp = svp * (rh / 100.0)
    return round(max(0.0, svp - avp), 3)


def compute_dew_point(temp_c: float, rh_percent: float) -> float:
    """Calcula el punto de rocío (ºC) mediante la aproximación de Magnus-Tetens."""
    rh = min(max(rh_percent, 1.0), 100.0)
    a, b = 17.27, 237.3
    gamma = ((a * temp_c) / (b + temp_c)) + math.log(rh / 100.0)
    return round((b * gamma) / (a - gamma), 2)


def _linear_slope_per_hour(timestamps: Sequence[datetime], values: Sequence[float]) -> float:
    """Pendiente lineal (unidades/hora) sobre una ventana ordenada cronológicamente."""
    if len(values) < 2:
        return 0.0
    t0 = timestamps[0]
    xs = np.array([(ts - t0).total_seconds() / 3600.0 for ts in timestamps], dtype=float)
    ys = np.array(values, dtype=float)
    if np.ptp(xs) < 1e-4:
        return 0.0
    slope, _ = np.polyfit(xs, ys, 1)
    return float(round(slope, 4))


def build_feature_dict(
    latest_by_type: dict[str, float],
    recent_series: dict[str, list[tuple[datetime, float]]],
    ref_time: datetime,
) -> dict[str, float]:
    """Construye el vector completo de características a partir de las lecturas recientes.

    Args:
        latest_by_type: Último valor de cada tipo de sensor.
        recent_series: Diccionario {tipo_sensor: [(timestamp_asc, valor), ...]}.
        ref_time: Timestamp de referencia en UTC.
    """
    temp = float(latest_by_type.get("temperatura", 20.0))
    soil = float(latest_by_type.get("humedad_suelo", 35.0))
    light = float(latest_by_type.get("luminosidad", 0.0))
    air_hum = float(latest_by_type.get("humedad_ambiente", 60.0))

    vpd = compute_vpd(temp, air_hum)
    dew_point = compute_dew_point(temp, air_hum)
    dew_diff = round(temp - dew_point, 2)

    soil_hist = recent_series.get("humedad_suelo", [])
    temp_hist = recent_series.get("temperatura", [])

    soil_slope = _linear_slope_per_hour(
        [x[0] for x in soil_hist], [x[1] for x in soil_hist]
    )
    temp_slope = _linear_slope_per_hour(
        [x[0] for x in temp_hist], [x[1] for x in temp_hist]
    )

    hour_float = ref_time.hour + ref_time.minute / 60.0
    hour_sin = round(math.sin(2 * math.pi * hour_float / 24.0), 4)
    hour_cos = round(math.cos(2 * math.pi * hour_float / 24.0), 4)

    soil_vals = np.array([x[1] for x in soil_hist], dtype=float) if soil_hist else np.array([soil])
    temp_vals = np.array([x[1] for x in temp_hist], dtype=float) if temp_hist else np.array([temp])

    soil_std = float(np.std(soil_vals)) if len(soil_vals) >= 3 else 0.5
    temp_std = float(np.std(temp_vals)) if len(temp_vals) >= 3 else 0.5
    temp_max_step = float(np.max(np.abs(np.diff(temp_vals)))) if len(temp_vals) >= 2 else 0.0
    soil_max_step = float(np.max(np.abs(np.diff(soil_vals)))) if len(soil_vals) >= 2 else 0.0

    # Luz intensa en plena noche (entre 23:00 y 05:00) indica fallo de sensor o foco anómalo
    is_night = ref_time.hour >= 23 or ref_time.hour <= 5
    night_light_flag = 1.0 if (is_night and light > 5000.0) else 0.0

    return {
        "temperatura": temp,
        "humedad_suelo": soil,
        "luminosidad": light,
        "humedad_ambiente": air_hum,
        "vpd_kpa": vpd,
        "dew_point": dew_point,
        "dew_point_diff": dew_diff,
        "soil_slope_per_hour": soil_slope,
        "temp_slope_per_hour": temp_slope,
        "hour_sin": hour_sin,
        "hour_cos": hour_cos,
        "soil_std_window": round(soil_std, 4),
        "temp_std_window": round(temp_std, 4),
        "temp_max_step": round(temp_max_step, 4),
        "soil_max_step": round(soil_max_step, 4),
        "night_light_flag": night_light_flag,
    }