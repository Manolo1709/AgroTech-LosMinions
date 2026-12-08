"""Predicciones ML demostrativas a partir del clima normalizado disponible."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from math import nan
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from backend.models import Parcel, WeatherObservation
from ml.predict import predict_soil_moisture
import hashlib

LOCAL_ZONE = ZoneInfo("Europe/Madrid")
REQUIRED_VARIABLES = {
    "air_temperature", "relative_humidity", "precipitation", "solar_radiation", "et0",
}
MODEL_NAME = "ridge"
def synthetic_soil_moisture(parcel: Parcel) -> float:
    """Genera una humedad sintética estable y diferente por parcela."""
    seed = f"{parcel.id}-{parcel.crop}-{parcel.soil_type}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    value = int(digest[:8], 16)

    # Humedad simulada entre 35 % y 70 %.
    return round(35 + (value / 0xFFFFFFFF) * 35, 2)


def _local_day(observation: WeatherObservation) -> date:
    if observation.local_date:
        return date.fromisoformat(observation.local_date)
    stamp = observation.valid_from
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(LOCAL_ZONE).date()


def _daily_weather(session: Session, parcels: list[Parcel], today: date) -> dict:
    if not parcels:
        return {}
    start = datetime.combine(today - timedelta(days=2), time.min, LOCAL_ZONE).astimezone(timezone.utc)
    end = datetime.combine(today + timedelta(days=8), time.min, LOCAL_ZONE).astimezone(timezone.utc)
    observations = session.exec(
        select(WeatherObservation).where(
            WeatherObservation.source == "open_meteo",
            WeatherObservation.parcel_id.in_([parcel.id for parcel in parcels]),
            WeatherObservation.data_kind.in_(["forecast", "reanalysis"]),
            WeatherObservation.valid_from >= start,
            WeatherObservation.valid_from < end,
            WeatherObservation.variable.in_(REQUIRED_VARIABLES),
        ).order_by(WeatherObservation.valid_from)
    ).all()

    grouped = defaultdict(lambda: defaultdict(list))
    for observation in observations:
        if observation.parcel_id is None:
            continue
        grouped[(observation.parcel_id, observation.data_kind, _local_day(observation))][
            observation.variable
        ].append(observation.value)

    daily = {}
    for (parcel_id, kind, day), values in grouped.items():
        if not REQUIRED_VARIABLES.issubset(values):
            continue
        daily[(parcel_id, kind, day)] = {
            "openmeteo_temperature_mean_c": sum(values["air_temperature"]) / len(values["air_temperature"]),
            "openmeteo_relative_humidity_mean_pct": sum(values["relative_humidity"]) / len(values["relative_humidity"]),
            "openmeteo_precipitation_sum_mm": sum(values["precipitation"]),
            "openmeteo_solar_radiation_mean_wm2": sum(values["solar_radiation"]) / len(values["solar_radiation"]),
            "openmeteo_et0_sum_mm": sum(values["et0"]),
        }
    return daily


def _select_weather(daily: dict, parcel_id: int, today: date):
    candidates = [(kind, day, values) for (pid, kind, day), values in daily.items() if pid == parcel_id]
    # Preferimos previsión del día actual. El modelo estima el estado al cierre del día siguiente.
    today_forecast = next((item for item in candidates if item[0] == "forecast" and item[1] == today), None)
    if today_forecast:
        return today_forecast
    past_reanalysis = [item for item in candidates if item[0] == "reanalysis" and item[1] <= today]
    if past_reanalysis:
        return max(past_reanalysis, key=lambda item: item[1])
    future_forecasts = [item for item in candidates if item[0] == "forecast" and item[1] >= today]
    return min(future_forecasts, key=lambda item: item[1]) if future_forecasts else None


def predictions_for_parcels(session: Session, visible_parcel_ids: set[int] | None = None) -> dict:
    """Devuelve una predicción por parcela visible, o un estado sin datos meteorológicos."""
    today = datetime.now(LOCAL_ZONE).date()
    query = select(Parcel).order_by(Parcel.id)
    if visible_parcel_ids is not None:
        if not visible_parcel_ids:
            parcels = []
        else:
            parcels = session.exec(query.where(Parcel.id.in_(visible_parcel_ids))).all()
    else:
        parcels = session.exec(query).all()
    daily = _daily_weather(session, parcels, today)
    predictions = []

    for parcel in parcels:
        synthetic_moisture = synthetic_soil_moisture(parcel)
        selected = _select_weather(daily, parcel.id, today)
        base = {
            "parcel_id": parcel.id,
            "parcel_name": parcel.name,
            "crop": parcel.crop,
            "soil_type": parcel.soil_type,
            "status": "ready_fallback",
            "predicted_soil_moisture_pct": None,
            "weather_date": None,
            "prediction_date": None,
            "weather_source": None,
            "weather_features": None,
            "synthetic_current_soil_moisture_pct": synthetic_moisture,
        }
        if selected is None:
            source = "training_median_fallback"
            weather_day = None
            weather_features = {
                "openmeteo_temperature_mean_c": nan,
                "openmeteo_relative_humidity_mean_pct": nan,
                "openmeteo_precipitation_sum_mm": nan,
                "openmeteo_solar_radiation_mean_wm2": nan,
                "openmeteo_et0_sum_mm": nan,
            }
        else:
            source, weather_day, weather_features = selected
    

    features = {
        "kc": parcel.kc,
        "simulated_soil_moisture_current_end_of_day_pct": synthetic_moisture,
        **weather_features,
        "crop": parcel.crop,
        "soil_type": parcel.soil_type,
        "indoor_cover": parcel.indoor_cover,
    }

    prediction = predict_soil_moisture(
        features,
        model_name=MODEL_NAME
    )

    base.update({
        "status": "ready" if weather_day is not None else "ready_fallback",
        "predicted_soil_moisture_pct": prediction[
            "predicted_next_day_soil_moisture_pct"
        ],
        "weather_date": weather_day.isoformat() if weather_day else None,
        "prediction_date": ((weather_day or today) + timedelta(days=1)).isoformat(),
        "weather_source": (
            source if source == "training_median_fallback"
            else f"open_meteo_{source}"
        ),
        "weather_features": weather_features if weather_day else None,
        "synthetic_current_soil_moisture_pct": synthetic_moisture,
    })

    predictions.append(base)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL_NAME,
        "label_origin": "synthetic_water_balance",
        "demo": True,
        "warning": (
            "Predicción demostrativa: el objetivo de entrenamiento y la humedad actual (55 %) "
            "son sintéticos. No es una medición ni una recomendación agronómica."
        ),
        "predictions": predictions,
    }
