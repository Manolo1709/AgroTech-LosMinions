"""Audita duplicados, categorías, rangos y ausencias del dataset exportado."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from ml.features import TARGET

DEFAULT_DATA = Path("ml/data/weather_soil_synthetic.csv")
DEFAULT_REPORT = Path("ml/data/weather_soil_synthetic.audit.json")


def audit(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"El dataset está vacío: {path}")

    key_counts = Counter((row["parcel_id"], row["local_date"]) for row in rows)
    numeric = [key for key in rows[0] if key in {
        "kc", "simulated_soil_moisture_current_end_of_day_pct", TARGET,
        "openmeteo_temperature_mean_c", "openmeteo_relative_humidity_mean_pct",
        "openmeteo_precipitation_sum_mm", "openmeteo_solar_radiation_mean_wm2",
        "openmeteo_et0_sum_mm",
    } or (key.startswith("ifapa_") and key != "ifapa_station_id")]
    ranges = {}
    missing = {}
    invalid_ranges = {}
    allowed_bounds = {
        "kc": (0.0, 5.0),
        "simulated_soil_moisture_current_end_of_day_pct": (0.0, 100.0),
        TARGET: (0.0, 100.0),
        "openmeteo_temperature_mean_c": (-80.0, 60.0),
        "openmeteo_relative_humidity_mean_pct": (0.0, 100.0),
        "openmeteo_precipitation_sum_mm": (0.0, 1000.0),
        "openmeteo_solar_radiation_mean_wm2": (0.0, 2000.0),
        "openmeteo_et0_sum_mm": (0.0, 100.0),
    }
    for column in numeric:
        present = [float(row[column]) for row in rows if row.get(column, "") != ""]
        missing[column] = len(rows) - len(present)
        if present:
            ranges[column] = {"min": min(present), "max": max(present)}
        if column in allowed_bounds:
            low, high = allowed_bounds[column]
            invalid_ranges[column] = sum(value < low or value > high for value in present)

    ifapa_by_parcel = defaultdict(lambda: {"rows": 0, "ifapa_rows": 0})
    for row in rows:
        stats = ifapa_by_parcel[row["parcel_id"]]
        stats["rows"] += 1
        stats["ifapa_rows"] += bool(row.get("ifapa_et0", ""))
    by_station = defaultdict(lambda: {"rows": 0, "ifapa_rows": 0})
    for row in rows:
        station = row.get("ifapa_station_id", "") or "sin_asignacion"
        stats = by_station[station]
        stats["rows"] += 1
        stats["ifapa_rows"] += bool(row.get("ifapa_et0", ""))

    return {
        "dataset": str(path),
        "rows": len(rows),
        "parcels": len({row["parcel_id"] for row in rows}),
        "dates": sorted({row["local_date"] for row in rows}),
        "duplicate_parcel_date_keys": sum(count - 1 for count in key_counts.values() if count > 1),
        "invalid_values_outside_broad_sanity_ranges": invalid_ranges,
        "structurally_valid": (sum(count - 1 for count in key_counts.values() if count > 1) == 0
                               and not any(invalid_ranges.values())),
        "crops": dict(Counter(row["crop"] for row in rows)),
        "soil_types": dict(Counter(row["soil_type"] for row in rows)),
        "numeric_ranges": ranges,
        "missing_values": missing,
        "ifapa_missing_rows": missing.get("ifapa_et0", 0),
        "ifapa_coverage_by_parcel": {
            key: {"rows": value["rows"], "ifapa_rows": value["ifapa_rows"]}
            for key, value in sorted(ifapa_by_parcel.items())
        },
        "ifapa_coverage_by_station": {
            key: value for key, value in sorted(by_station.items())
        },
        "category_review": {
            "crop_values": sorted({row["crop"] for row in rows}),
            "soil_values": sorted({row["soil_type"] for row in rows}),
            "note": "Categorías consistentes con los valores guardados en Parcel; no se renombran para no alterar códigos sin una tabla de equivalencias.",
        },
        "label_origins": dict(Counter(row["label_origin"] for row in rows)),
        "label_disclaimer": "Etiquetas simuladas; no son mediciones ni validación agronómica.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    report = audit(args.data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

