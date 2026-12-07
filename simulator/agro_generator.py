# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generador agronómico híbrido: clima real (Open-Meteo / RIA) + balance hídrico del suelo.

Modos de uso:
  1) Descargar clima real y exportar dataset multi-escenario en CSV:
     python -m simulator.agro_generator --mode dataset --days 60 --out ml/data/synthetic_agro.csv

  2) Precargar histórico y emitir lecturas en tiempo real hacia la API de Tilth:
     python -m simulator.agro_generator --mode stream --parcel 1 --scenario normal --backfill-hours 4 --interval 5
"""

import argparse
import csv
import json
import math
import random
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import httpx

from ml.features import compute_dew_point, compute_vpd

GENERATOR_VERSION = "2.1.0"
CACHE_DIR = Path(__file__).resolve().parent.parent / "ml" / "data"

SCENARIOS = (
    "normal",
    "ola_calor",
    "sequia",
    "lluvia_intensa",
    "riego_excesivo",
    "fallo_sensor",
)


@dataclass(frozen=True)
class ParcelProfile:
    parcel_id: int
    name: str
    latitude: float
    longitude: float
    crop: str
    soil_type: str
    kc: float                 # Coeficiente de cultivo (FAO-56)
    field_capacity: float     # Capacidad de campo (% humedad suelo)
    wilting_point: float      # Punto de marchitez permanente (%)
    drainage_rate: float      # Fracción de drenaje por hora sobre capacidad de campo
    indoor_cover: bool        # Invernadero (atenúa luz y amortigua viento/lluvia)
    sensor_ids: dict[str, str]


PARCEL_PROFILES: dict[int, ParcelProfile] = {
    1: ParcelProfile(
        parcel_id=1,
        name="Finca El Aguacate",
        latitude=36.7435,
        longitude=-3.5179,
        crop="aguacate",
        soil_type="franco_arenoso",
        kc=0.85,
        field_capacity=46.0,
        wilting_point=16.0,
        drainage_rate=0.14,
        indoor_cover=False,
        sensor_ids={
            "temperatura": "t001",
            "humedad_suelo": "hs001",
            "luminosidad": "l001",
            "humedad_ambiente": "ha001",
        },
    ),
    2: ParcelProfile(
        parcel_id=2,
        name="Invernadero La Chirimoya",
        latitude=36.7339,
        longitude=-3.6907,
        crop="chirimoyo",
        soil_type="franco_arcilloso",
        kc=0.75,
        field_capacity=54.0,
        wilting_point=20.0,
        drainage_rate=0.07,
        indoor_cover=True,
        sensor_ids={
            "temperatura": "t002",
            "humedad_suelo": "hs002",
            "luminosidad": "l002",
            "humedad_ambiente": "ha002",
        },
    ),
}


def agronomic_risk_rule(
    soil_moisture_4h: float,
    current_soil: float,
    vpd_kpa: float,
    dew_point_diff: float,
    profile: ParcelProfile,
) -> str:
    """Regla agronómica independiente basada en el balance hídrico del cultivo y suelo."""
    upper_limit = profile.field_capacity + 10.0
    urgent_limit = profile.wilting_point + 6.0
    watch_limit = profile.wilting_point + 13.0

    if soil_moisture_4h > upper_limit or current_soil > upper_limit + 2.0:
        return "ENCHARCADO"
    if soil_moisture_4h < urgent_limit or (soil_moisture_4h < urgent_limit + 3.0 and vpd_kpa > 1.75):
        return "RIEGO_URGENTE"
    if (
        soil_moisture_4h < watch_limit
        or vpd_kpa > 1.50
        or (dew_point_diff < 1.5 and current_soil > profile.field_capacity)
    ):
        return "VIGILAR"
    return "OPTIMO"


def fetch_historical_weather(
    profile: ParcelProfile,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Descarga datos horarios reales de Open-Meteo Archive con caché local en JSON."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"weather_p{profile.parcel_id}_{start_date}_{end_date}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={profile.latitude}&longitude={profile.longitude}"
        f"&start_date={start_date.isoformat()}&end_date={end_date.isoformat()}"
        "&hourly=temperature_2m,relative_humidity_2m,precipitation,shortwave_radiation"
        "&timezone=UTC"
    )
    try:
        resp = httpx.get(url, timeout=15.0)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
        records = []
        for idx, ts_str in enumerate(hourly["time"]):
            temp = hourly["temperature_2m"][idx]
            rh = hourly["relative_humidity_2m"][idx]
            rain = hourly["precipitation"][idx]
            rad = hourly["shortwave_radiation"][idx]
            if temp is None or rh is None:
                continue
            records.append(
                {
                    "timestamp": ts_str,
                    "temperatura": float(temp),
                    "humedad_ambiente": float(rh),
                    "rain_mm": float(rain or 0.0),
                    # Conversión física estándar W/m² -> lux (~115 lux por W/m²)
                    "luminosidad": round(float(rad or 0.0) * 115.0, 2),
                }
            )
        if records:
            cache_file.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        return records
    except Exception:
        return []


def fetch_realtime_weather(profile: ParcelProfile) -> Optional[dict[str, float]]:
    """Consulta el clima real actual de la parcela en Open-Meteo."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={profile.latitude}&longitude={profile.longitude}"
        "&current=temperature_2m,relative_humidity_2m,precipitation,shortwave_radiation"
    )
    try:
        resp = httpx.get(url, timeout=5.0)
        resp.raise_for_status()
        cur = resp.json()["current"]
        return {
            "temperatura": float(cur["temperature_2m"]),
            "humedad_ambiente": float(cur["relative_humidity_2m"]),
            "rain_mm": float(cur["precipitation"]),
            "luminosidad": round(float(cur["shortwave_radiation"]) * 115.0, 2),
        }
    except Exception:
        return None


def _expand_hourly_to_15min(
    hourly_rows: list[dict[str, Any]],
    profile: ParcelProfile,
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Interpola linealmente las horas reales a pasos de 15 minutos con ruido de sensor."""
    out: list[dict[str, Any]] = []
    for i in range(len(hourly_rows) - 1):
        curr = hourly_rows[i]
        nxt = hourly_rows[i + 1]
        t0 = datetime.fromisoformat(curr["timestamp"]).replace(tzinfo=timezone.utc)
        for q in range(4):
            alpha = q / 4.0
            t = t0 + timedelta(minutes=15 * q)
            temp = curr["temperatura"] * (1 - alpha) + nxt["temperatura"] * alpha + rng.gauss(0, 0.2)
            rh = curr["humedad_ambiente"] * (1 - alpha) + nxt["humedad_ambiente"] * alpha + rng.gauss(0, 0.8)
            light = curr["luminosidad"] * (1 - alpha) + nxt["luminosidad"] * alpha
            if profile.indoor_cover:
                light *= 0.72
                temp += 1.5
            out.append(
                {
                    "timestamp": t,
                    "temperatura": round(min(max(temp, -2.0), 46.0), 2),
                    "humedad_ambiente": round(min(max(rh, 15.0), 99.0), 2),
                    "luminosidad": round(max(0.0, light), 2),
                    "rain_mm": round(curr["rain_mm"] / 4.0, 2) if not profile.indoor_cover else 0.0,
                    "weather_source": "open-meteo-archive",
                }
            )
    return out


def _fallback_weather_series(
    profile: ParcelProfile,
    days: int,
    step_minutes: int,
    rng: random.Random,
    start_time: datetime,
) -> list[dict[str, Any]]:
    """Generador climático de respaldo si no hay acceso a Open-Meteo."""
    total_steps = (days * 24 * 60) // step_minutes
    rows: list[dict[str, Any]] = []
    weather_offset = 0.0
    for step in range(total_steps):
        t = start_time + timedelta(minutes=step * step_minutes)
        if step % (48 * (60 // step_minutes)) == 0:
            weather_offset = rng.uniform(-2.5, 3.0)
        hours = t.hour + t.minute / 60.0
        diurnal = math.cos((hours - 15.0) / 24.0 * 2.0 * math.pi)
        sun = max(0.0, math.sin((hours - 6.8) / 13.4 * math.pi)) if 6.8 <= hours <= 20.2 else 0.0
        cover_factor = 0.72 if profile.indoor_cover else 1.0
        light = max(0.0, 84000.0 * sun * cover_factor + (rng.gauss(0, 900.0) if sun > 0 else 0.0))
        temp = (21.5 if not profile.indoor_cover else 23.0) + weather_offset + 7.0 * diurnal + rng.gauss(0, 0.35)
        rh = (62.0 if not profile.indoor_cover else 70.0) - weather_offset * 1.4 - 13.0 * diurnal + rng.gauss(0, 1.5)
        rain = round(rng.uniform(0.8, 3.5), 2) if (not profile.indoor_cover and rng.random() < 0.002) else 0.0
        rows.append(
            {
                "timestamp": t,
                "temperatura": round(min(max(temp, 1.0), 45.0), 2),
                "humedad_ambiente": round(min(max(rh, 18.0), 98.0), 2),
                "luminosidad": round(light, 2),
                "rain_mm": rain,
                "weather_source": "synthetic-fallback",
            }
        )
    return rows


def simulate_parcel_series(
    parcel_id: int,
    scenario: str = "normal",
    days: int = 30,
    step_minutes: int = 15,
    seed: int = 42,
    start_time: Optional[datetime] = None,
    use_real_weather: bool = True,
) -> list[dict[str, Any]]:
    """Combina clima real (o fallback) con balance hídrico físico del suelo por cultivo."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Escenario desconocido '{scenario}'. Opciones: {SCENARIOS}")

    profile = PARCEL_PROFILES[parcel_id]
    rng = random.Random(seed + parcel_id * 100 + SCENARIOS.index(scenario) * 17)
    dt_hours = step_minutes / 60.0

    base_weather: list[dict[str, Any]] = []
    if use_real_weather and start_time is None:
        # Periodo real consolidado en Motril / Almuñécar
        end_d = date(2026, 10, 31)
        start_d = end_d - timedelta(days=days)
        hourly = fetch_historical_weather(profile, start_d, end_d)
        if len(hourly) >= 48:
            base_weather = _expand_hourly_to_15min(hourly, profile, rng)

    if not base_weather:
        st = start_time or datetime(2026, 9, 1, 0, 0, tzinfo=timezone.utc)
        base_weather = _fallback_weather_series(profile, days, step_minutes, rng, st)

    soil = profile.field_capacity - 7.0
    if scenario == "sequia":
        soil = profile.wilting_point + 8.5
    elif scenario == "riego_excesivo":
        soil = profile.field_capacity + 8.0

    records: list[dict[str, Any]] = []
    frozen_temp: Optional[float] = None

    for step, w in enumerate(base_weather):
        t: datetime = w["timestamp"]
        day_index = step // (24 * (60 // step_minutes))

        temp = w["temperatura"]
        air_hum = w["humedad_ambiente"]
        light = w["luminosidad"]
        rain_mm = w["rain_mm"]

        # Perturbaciones controladas sobre el clima real para escenarios extremos
        if scenario == "ola_calor":
            temp = min(46.0, temp + 7.0)
            air_hum = max(16.0, air_hum - 15.0)
            rain_mm = 0.0
        elif scenario == "sequia":
            temp = min(45.0, temp + 3.0)
            air_hum = max(18.0, air_hum - 9.0)
            rain_mm = 0.0
        elif scenario == "lluvia_intensa":
            air_hum = min(98.0, air_hum + 14.0)
            light *= 0.4
            if not profile.indoor_cover and rng.random() < 0.05:
                rain_mm += round(rng.uniform(2.0, 9.0), 2)

        # Calendario agronómico explícito de riego (07:00 y 19:00 UTC)
        irrigation_mm = 0.0
        if t.hour in (7, 19) and t.minute == 0:
            if scenario == "riego_excesivo":
                irrigation_mm = round(rng.uniform(9.5, 14.0), 2)
            elif scenario == "sequia":
                if day_index % 4 == 0 and t.hour == 7:
                    irrigation_mm = 3.0
            elif soil < (profile.wilting_point + 10.0):
                irrigation_mm = round(rng.uniform(7.5, 11.5), 2)

        # Balance hídrico físico del suelo
        vpd = compute_vpd(temp, air_hum)
        dew_point = compute_dew_point(temp, air_hum)
        dew_diff = round(temp - dew_point, 2)

        et0 = 0.03 + 0.13 * max(0.0, vpd) + 0.11 * (light / 85000.0)
        etc_loss = et0 * profile.kc * dt_hours
        percolation = max(0.0, soil - profile.field_capacity) * profile.drainage_rate * dt_hours
        water_gain = (rain_mm + irrigation_mm) * (1.15 if profile.soil_type == "franco_arenoso" else 0.95)

        soil = min(max(soil - etc_loss - percolation + water_gain + rng.gauss(0, 0.1), 6.0), 75.0)

        # Fallos de hardware simulados en escenario 'fallo_sensor'
        is_fault = False
        if scenario == "fallo_sensor":
            if 40 <= (step % 120) <= 64:
                is_fault = True
                if frozen_temp is None:
                    frozen_temp = round(temp, 2)
                temp = frozen_temp
                if t.hour in (1, 2, 3):
                    light = 64000.0
            else:
                frozen_temp = None

        records.append(
            {
                "timestamp": t,
                "parcel_id": parcel_id,
                "parcel_name": profile.name,
                "crop": profile.crop,
                "soil_type": profile.soil_type,
                "scenario": scenario,
                "weather_source": w["weather_source"],
                "temperatura": round(temp, 2),
                "humedad_suelo": round(soil, 2),
                "luminosidad": round(light, 2),
                "humedad_ambiente": round(air_hum, 2),
                "vpd_kpa": vpd,
                "dew_point_diff": dew_diff,
                "rain_mm": round(rain_mm, 2),
                "irrigation_mm": irrigation_mm,
                "is_sensor_fault": is_fault,
            }
        )

    return records


def export_dataset_csv(output_path: Path, days: int = 45, step_minutes: int = 15) -> Path:
    """Exporta a CSV el dataset híbrido multi-escenario."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, Any]] = []
    for pid in PARCEL_PROFILES:
        for sc in SCENARIOS:
            all_rows.extend(simulate_parcel_series(pid, scenario=sc, days=days, step_minutes=step_minutes))

    fieldnames = list(all_rows[0].keys())
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in all_rows:
            row_copy = dict(row)
            row_copy["timestamp"] = row_copy["timestamp"].isoformat().replace("+00:00", "Z")
            writer.writerow(row_copy)
    return output_path


def send_record_to_api(client: httpx.Client, profile: ParcelProfile, row: dict[str, Any]) -> None:
    """Envía las 4 lecturas a Tilth guardando la trazabilidad en el campo `raw`."""
    ts_iso = row["timestamp"].isoformat().replace("+00:00", "Z")
    metadata = {
        "synthetic": True,
        "generator_version": GENERATOR_VERSION,
        "weather_source": row["weather_source"],
        "scenario": row["scenario"],
        "crop": row["crop"],
        "soil_type": row["soil_type"],
        "rain_mm": row["rain_mm"],
        "irrigation_mm": row["irrigation_mm"],
        "vpd_kpa": row["vpd_kpa"],
    }
    for sensor_type, sensor_id in profile.sensor_ids.items():
        payload = {
            "value": row[sensor_type],
            "timestamp": ts_iso,
            "raw": metadata,
        }
        resp = client.post(f"/api/sensors/{sensor_id}/data", json=payload)
        resp.raise_for_status()


def run_api_stream(
    base_url: str,
    username: str,
    password: str,
    parcel_id: int,
    scenario: str,
    backfill_hours: int,
    interval_seconds: float,
) -> None:
    """Autentica en Tilth, precarga histórico y emite lecturas en vivo usando clima real actual."""
    profile = PARCEL_PROFILES[parcel_id]
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        auth = client.post("/api/auth/login", json={"username": username, "password": password})
        auth.raise_for_status()
        client.headers["Authorization"] = f"Bearer {auth.json()['access_token']}"

        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        if backfill_hours > 0:
            start = now - timedelta(hours=backfill_hours)
            series = simulate_parcel_series(
                parcel_id=parcel_id,
                scenario=scenario,
                days=max(1, math.ceil(backfill_hours / 24)),
                step_minutes=15,
                start_time=start,
                use_real_weather=False,
            )
            past_rows = [r for r in series if r["timestamp"] <= now]
            print(f"[Tilth Generator v{GENERATOR_VERSION}] Precargando {len(past_rows)} pasos ({scenario})...")
            for row in past_rows:
                send_record_to_api(client, profile, row)
            soil = past_rows[-1]["humedad_suelo"]
        else:
            soil = profile.field_capacity - 7.0

        if interval_seconds <= 0:
            print("Precarga histórica completada.")
            return

        print(f"Iniciando flujo en tiempo real cada {interval_seconds}s para {profile.name} [{scenario}]...")
        last_weather_fetch = 0.0
        cached_live_weather: Optional[dict[str, float]] = None
        rng = random.Random(123 + parcel_id)

        while True:
            # Refresca clima real de Open-Meteo cada 15 minutos
            if time.time() - last_weather_fetch > 900:
                cached_live_weather = fetch_realtime_weather(profile)
                last_weather_fetch = time.time()

            now_utc = datetime.now(timezone.utc)
            if cached_live_weather is not None:
                temp = cached_live_weather["temperatura"] + rng.gauss(0, 0.08)
                air_hum = cached_live_weather["humedad_ambiente"] + rng.gauss(0, 0.25)
                light = cached_live_weather["luminosidad"] * (0.72 if profile.indoor_cover else 1.0)
                rain_mm = 0.0 if profile.indoor_cover else cached_live_weather["rain_mm"]
                source = "open-meteo-live+soil-model"
            else:
                fallback = simulate_parcel_series(
                    parcel_id=parcel_id, scenario=scenario, days=1, start_time=now_utc, use_real_weather=False
                )[0]
                temp, air_hum, light, rain_mm = (
                    fallback["temperatura"],
                    fallback["humedad_ambiente"],
                    fallback["luminosidad"],
                    fallback["rain_mm"],
                )
                source = "synthetic-fallback"

            if scenario == "ola_calor":
                temp += 7.0
                air_hum = max(16.0, air_hum - 15.0)
            elif scenario == "sequia":
                temp += 3.0
                air_hum = max(18.0, air_hum - 9.0)

            vpd = compute_vpd(temp, air_hum)
            dt_h = interval_seconds / 3600.0
            et0 = 0.03 + 0.13 * max(0.0, vpd) + 0.11 * (light / 85000.0)
            soil = min(max(soil - et0 * profile.kc * dt_h + rain_mm * 0.05 + rng.gauss(0, 0.03), 6.0), 75.0)

            row = {
                "timestamp": now_utc,
                "parcel_id": parcel_id,
                "crop": profile.crop,
                "soil_type": profile.soil_type,
                "scenario": scenario,
                "weather_source": source,
                "temperatura": round(temp, 2),
                "humedad_suelo": round(soil, 2),
                "luminosidad": round(max(0.0, light), 2),
                "humedad_ambiente": round(min(max(air_hum, 15.0), 99.0), 2),
                "vpd_kpa": vpd,
                "rain_mm": round(rain_mm, 2),
                "irrigation_mm": 0.0,
            }
            send_record_to_api(client, profile, row)
            print(
                f"  -> {now_utc.strftime('%H:%M:%S')} [{source}] | "
                f"Suelo: {row['humedad_suelo']}% | T: {row['temperatura']}ºC | "
                f"HR: {row['humedad_ambiente']}% | VPD: {vpd} kPa"
            )
            time.sleep(interval_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generador agronómico híbrido para Tilth.")
    parser.add_argument("--mode", choices=["dataset", "stream"], default="stream")
    parser.add_argument("--parcel", type=int, choices=[1, 2], default=1)
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--days", type=int, default=45, help="Días históricos reales a descargar en modo dataset")
    parser.add_argument("--out", type=Path, default=Path("ml/data/synthetic_agro.csv"))
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--username", default="simulador")
    parser.add_argument("--password", default="simulador123")
    parser.add_argument("--backfill-hours", type=int, default=4)
    parser.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args()

    if args.mode == "dataset":
        out = export_dataset_csv(args.out, days=args.days)
        print(f"Dataset híbrido exportado en: {out}")
    else:
        run_api_stream(
            base_url=args.url,
            username=args.username,
            password=args.password,
            parcel_id=args.parcel,
            scenario=args.scenario,
            backfill_hours=args.backfill_hours,
            interval_seconds=args.interval,
        )


if __name__ == "__main__":
    main()