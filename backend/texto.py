# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Textos en español para tarjetas y avisos (sin acceso a la base de datos).

Siguen la guía de marca/DESIGN.md: números con coma decimal, espacio antes de
la unidad, frases cortas y serias en los avisos.
"""

from typing import Optional

LABELS = {
    "temperatura": "Temperatura",
    "humedad_suelo": "Humedad del suelo",
    "luminosidad": "Luminosidad",
    "humedad_ambiente": "Humedad del aire",
}

# (tipo de alerta, tipo de sensor) -> título corto del aviso
TITLES = {
    ("HIGH", "temperatura"): "Temperatura alta",
    ("LOW", "temperatura"): "Temperatura baja",
    ("LOW", "humedad_suelo"): "Riego recomendado",
    ("HIGH", "humedad_suelo"): "Suelo encharcado",
    ("LOW", "humedad_ambiente"): "Aire seco",
    ("HIGH", "humedad_ambiente"): "Humedad del aire alta",
    ("HIGH", "luminosidad"): "Exceso de luz",
    ("LOW", "luminosidad"): "Poca luz",
}


def label(kind: str) -> str:
    return LABELS.get(kind, kind.replace("_", " ").capitalize())


def alert_title(alert_type: str, sensor_kind: str) -> str:
    if alert_type == "CAIDO":
        return "Sensor sin señal"
    if (alert_type, sensor_kind) in TITLES:
        return TITLES[(alert_type, sensor_kind)]
    return f"{label(sensor_kind)} {'baja' if alert_type == 'LOW' else 'alta'}"


def fmt(n: float) -> str:
    """23.4 -> '23,4'; 41.0 -> '41'; 82000.4 -> '82 000'. Las cifras grandes van sin decimales."""
    n = round(n) if abs(n) >= 100 else round(n, 1)
    if n == int(n):
        text = f"{int(n):,}".replace(",", " ")
    else:
        text = f"{n:,.1f}".replace(",", " ").replace(".", ",")
    return text


def with_unit(n: float, unit: str) -> str:
    # Los porcentajes van enteros ("19 %"), como en la tarjeta de sensor.
    return f"{fmt(round(n) if unit == '%' else n)} {unit}"


def delta_unit(unit: str, delta: float) -> str:
    """Los porcentajes se cuentan en 'puntos' (uno, dos... puntos)."""
    if unit == "%":
        return "punto" if abs(round(delta)) == 1 else "puntos"
    return unit


def trend_sentence(direction: str, delta: Optional[float], unit: str, hours: int) -> str:
    horas = f"{hours} hora" if hours == 1 else f"{hours} horas"
    if direction == "sin_datos" or delta is None:
        return "Sin datos suficientes"
    if direction == "estable":
        return f"Estable en las últimas {horas}"
    verbo = "Sube" if direction == "sube" else "Baja"
    amount = abs(round(delta)) if unit == "%" else abs(delta)
    return f"{verbo} {fmt(amount)} {delta_unit(unit, delta)} en las últimas {horas}"


def alert_message(
    parcel: str,
    kind: str,
    value: float,
    unit: str,
    direction: str,
    delta: Optional[float],
    hours: int,
) -> str:
    """'Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h.'"""
    prep = "al" if unit == "%" else "a"
    msg = f"{parcel} · {label(kind)} {prep} {with_unit(value, unit)}"
    if direction in ("sube", "baja") and delta is not None:
        gerundio = "subiendo" if direction == "sube" else "bajando"
        amount = abs(round(delta)) if unit == "%" else abs(delta)
        msg += f" y {gerundio} {fmt(amount)} {delta_unit(unit, delta)} en {hours} h"
    return msg + "."


def stale_message(parcel: str, kind: str, minutes: int) -> str:
    """'Olivar · Humedad del suelo sin enviar datos desde hace 2 h.'"""
    return f"{parcel} · {label(kind)} sin enviar datos {hace(minutes * 60)}."


# Palabra corta del estado "alerta" según el sensor y hacia dónde se ha salido.
ALERTA_TEXTOS = {
    ("humedad_suelo", "LOW"): "Seco",
    ("humedad_suelo", "HIGH"): "Encharcado",
    ("temperatura", "LOW"): "Helada",
    ("temperatura", "HIGH"): "Calor",
    ("humedad_ambiente", "LOW"): "Aire seco",
    ("humedad_ambiente", "HIGH"): "Muy húmedo",
    ("luminosidad", "LOW"): "Poca luz",
    ("luminosidad", "HIGH"): "Exceso de luz",
}


def estado_texto(state: str, kind: str, side: Optional[str] = None) -> str:
    """Una o dos palabras para la tarjeta: 'En su punto', 'Vigilar', 'Seco'..."""
    if state == "ok":
        return "En su punto"
    if state == "vigilar":
        return "Vigilar"
    if state == "alerta":
        return ALERTA_TEXTOS.get((kind, side or ""), "Alerta")
    return "Sin datos"


def hace(segundos: float) -> str:
    """'hace 5 min', 'hace 2 h', 'hace 3 días'."""
    s = max(0, int(segundos))
    if s < 60:
        return "ahora"
    if s < 3600:
        return f"hace {s // 60} min"
    if s < 86400:
        return f"hace {s // 3600} h"
    d = s // 86400
    return f"hace {d} día" + ("" if d == 1 else "s")
