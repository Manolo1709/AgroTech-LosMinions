"""Carga un modelo guardado y predice el objetivo sintético para una parcela."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

from ml.features import FEATURES

ARTIFACTS = Path(__file__).resolve().parent / "artifacts"
MODEL_NAMES = {"linear_regression", "ridge", "random_forest"}


@lru_cache(maxsize=3)
def _load_artifact(model_name: str, artifacts_dir: str) -> dict:
    if model_name not in MODEL_NAMES:
        raise ValueError(f"Modelo no permitido: {model_name}")
    return joblib.load(Path(artifacts_dir) / f"{model_name}.joblib")


def predict_soil_moisture(features: dict, model_name: str = "random_forest",
                          artifacts_dir: Path = ARTIFACTS) -> dict:
    missing = [name for name in FEATURES if name not in features]
    if missing:
        raise ValueError(f"Faltan variables requeridas: {', '.join(missing)}")
    artifact = _load_artifact(model_name, str(artifacts_dir.resolve()))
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

