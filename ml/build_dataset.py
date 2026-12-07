"""Construye un dataset diario de meteorología observada y etiquetas de suelo simuladas.

No lee datos de SensorData/Tilth ni de Arduino. No entrena ningún estimador.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from backend import db
from backend.models import Parcel, ParcelRiaStation, WeatherObservation

LOCAL_ZONE = ZoneInfo("Europe/Madrid")
OUT = Path("ml/data/weather_soil_synthetic.csv")
RIA_VARIABLES = (
    "air_temperature_max", "air_temperature_mean", "air_temperature_min",
    "relative_humidity_max", "relative_humidity_mean", "relative_humidity_min",
    "et0", "precipitation", "solar_radiation", "wind_speed_mean", "wind_speed_max",
)


def _day(row: WeatherObservation) -> date:
    if row.local_date:
        return date.fromisoformat(row.local_date)
    stamp = row.valid_to or row.valid_from
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(LOCAL_ZONE).date()


def _simulate_next_soil(current: float, rainfall_mm: float, et0_mm: float, kc: float,
                        soil_type: str, indoor: bool) -> float:
    """Regla sintética simplificada; no es una medición ni un modelo agronómico validado."""
    # Conversión didáctica estimada: balance mm -> puntos porcentuales de humedad.
    rain_factor = 0.20 if indoor else 0.35
    drain_limit = {"arenoso": 65.0, "franco_arenoso": 70.0, "franco": 75.0,
                   "franco_arcilloso": 80.0, "arcilloso": 85.0}.get(soil_type, 72.0)
    next_value = current + rain_factor * max(0.0, rainfall_mm) - 0.35 * max(0.0, et0_mm) * kc
    if next_value > drain_limit:
        next_value -= (next_value - drain_limit) * 0.25
    return round(min(95.0, max(5.0, next_value)), 2)


def build_rows(session: Session) -> tuple[list[dict], dict]:
    parcels = {p.id: p for p in session.exec(select(Parcel).where(Parcel.lat.is_not(None), Parcel.lon.is_not(None))).all()}
    assignments = {a.parcel_id: a.station_id for a in session.exec(select(ParcelRiaStation)).all()}
    observations = session.exec(
        select(WeatherObservation).where(
            ((WeatherObservation.source == "open_meteo") & (WeatherObservation.data_kind == "reanalysis"))
            | ((WeatherObservation.source == "ifapa_ria") & (WeatherObservation.data_kind == "observation"))
        ).order_by(WeatherObservation.valid_from)
    ).all()

    open_daily: dict[tuple[int, date], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    ria_daily: dict[tuple[int, date], dict[str, float]] = defaultdict(dict)
    for obs in observations:
        if obs.source == "open_meteo":
            if obs.parcel_id not in parcels:
                continue
            open_daily[(obs.parcel_id, _day(obs))][obs.variable].append(obs.value)
        elif obs.source == "ifapa_ria":
            for parcel_id, station_id in assignments.items():
                if station_id == obs.point_id and parcel_id in parcels:
                    ria_daily[(parcel_id, _day(obs))][obs.variable] = obs.value

    rows: list[dict] = []
    for parcel_id, parcel in parcels.items():
        days = sorted(day for pid, day in open_daily if pid == parcel_id)
        if not days:
            continue
        # Las horas meteorológicas deben cubrir suficientemente la jornada; los null no llegan a la tabla.
        daily: list[tuple[date, dict[str, float]]] = []
        required = ("air_temperature", "relative_humidity", "precipitation", "solar_radiation", "et0")
        for day in days:
            values = open_daily[(parcel_id, day)]
            # No rellenar huecos meteorol?gicos con ceros: se descarta el d?a incompleto.
            if any(not values.get(variable) for variable in required):
                continue
            met = {
                "openmeteo_temperature_mean_c": sum(values["air_temperature"]) / len(values["air_temperature"]),
                "openmeteo_relative_humidity_mean_pct": sum(values["relative_humidity"]) / len(values["relative_humidity"]),
                "openmeteo_precipitation_sum_mm": sum(values["precipitation"]),
                "openmeteo_solar_radiation_mean_wm2": sum(values["solar_radiation"]) / len(values["solar_radiation"]),
                "openmeteo_et0_sum_mm": sum(values["et0"]),
            }
            for variable in RIA_VARIABLES:
                met[f"ifapa_{variable}"] = ria_daily.get((parcel_id, day), {}).get(variable, "")
            daily.append((day, met))

        # Las etiquetas se generan secuencialmente con el balance sint?tico y el
        # clima del propio d?a. El predictor del d?a t no recibe meteorolog?a de t+1.
        soil_end_by_day: list[float] = []
        soil_state = 55.0  # Estado inicial sint?tico, no medido.
        for _day_value, met in daily:
            soil_state = _simulate_next_soil(
                soil_state, met["openmeteo_precipitation_sum_mm"], met["openmeteo_et0_sum_mm"],
                parcel.kc or 0.85, parcel.soil_type or "franco_arenoso", bool(parcel.indoor_cover),
            )
            soil_end_by_day.append(soil_state)

        for idx in range(len(daily) - 1):
            day, met = daily[idx]
            next_day, _next_met = daily[idx + 1]
            if (next_day - day).days != 1:
                continue
            rows.append({
                "parcel_id": parcel_id, "parcel_name": parcel.name, "local_date": day.isoformat(),
                "crop": parcel.crop, "soil_type": parcel.soil_type, "kc": parcel.kc,
                "indoor_cover": bool(parcel.indoor_cover),
                "ifapa_station_id": assignments.get(parcel_id, ""),
                "simulated_soil_moisture_current_end_of_day_pct": soil_end_by_day[idx],
                **met,
                "simulated_soil_moisture_next_day_end_pct": soil_end_by_day[idx + 1],
                "label_origin": "synthetic_water_balance",
                "label_assumptions": "initial=55%; rain factor estimated; ET0*Kc; no irrigation; bounded 5-95%",
                "weather_sources": "open_meteo_reanalysis" + ("+ifapa_ria_observation" if ria_daily.get((parcel_id, day)) else ""),
            })

    summary = {
        "rows": len(rows),
        "parcels": len({r["parcel_id"] for r in rows}),
        "label": "simulated_soil_moisture_next_day_end_pct",
        "meteorology": "Open-Meteo reanalysis + IFAPA daily observations when assigned/available",
        "excluded": ["Tilth sensor observations", "Open-Meteo forecasts", "Arduino", "all irrigation data"],
        "label_rule": "soil_next = clamp(soil_current + rain_mm*rain_factor - ET0_mm*Kc*0.35 - drainage, 5, 95)",
        "synthetic_parameters": {"initial_soil_pct": 55.0, "rain_factor_outdoor": 0.35,
                                 "rain_factor_indoor": 0.20, "et0_conversion": 0.35,
                                 "drainage_limits_by_soil_pct": {"arenoso": 65, "franco_arenoso": 70,
                                     "franco": 75, "franco_arcilloso": 80, "arcilloso": 85}},
        "disclaimer": "Synthetic labels from a simplified balance, not measured soil moisture; not validated for agronomic decisions.",
    }
    return rows, summary


def export_dataset(output: Path = OUT) -> dict:
    with Session(db.engine) as session:
        rows, summary = build_rows(session)
    if not rows:
        raise ValueError("No hay días consecutivos de reanálisis Open-Meteo para construir filas.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata_path = output.with_suffix(".metadata.json")
    metadata_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    summary["csv"] = str(output)
    summary["metadata"] = str(metadata_path)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(export_dataset(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
