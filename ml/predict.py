"""Carga un modelo guardado y predice el objetivo sintético para una parcela."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np

from ml.features import FEATURES

ARTIFACTS = Path("ml/artifacts")


def predict_soil_moisture(features: dict, model_name: str = "random_forest",
                          artifacts_dir: Path = ARTIFACTS) -> dict:
    missing = [name for name in FEATURES if name not in features]
    if missing:
        raise ValueError(f"Faltan variables requeridas: {', '.join(missing)}")
    artifact = joblib.load(artifacts_dir / f"{model_name}.joblib")
    row_values = [str(features[name]) if name in {"crop", "soil_type", "indoor_cover"}
                  else features[name] for name in FEATURES]
    row = np.asarray([row_values], dtype=object)
    value = float(artifact["pipeline"].predict(row)[0])
    return {
        "model": model_name,
        "predicted_next_day_soil_moisture_pct": round(value, 2),
        "label_origin": "synthetic_water_balance",
        "warning": "Predicción de demostración sobre etiquetas simuladas; no representa medición ni recomendación agronómica.",
    }

