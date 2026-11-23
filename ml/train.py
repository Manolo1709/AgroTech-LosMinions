# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entrena y serializa los modelos de predicción agronómica y detección de anomalías.

Uso:
    python -m ml.train
"""

import json
from pathlib import Path

import joblib
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import f1_score, mean_absolute_error, r2_score

from ml.dataset import generate_training_data
from ml.features import ANOMALY_COLUMNS, FEATURE_COLUMNS

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def train_and_save() -> dict:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    print("Generando histórico agronómico (90 días, pasos de 15 min)...")
    X, y_soil_4h, y_risk, X_anom = generate_training_data(days=180, step_minutes=15, seed=42)

    # Split temporal (80% pasado para entrenar, 20% futuro para validar sin fuga de datos)
    split_idx = int(len(X) * 0.8)
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_soil_train, y_soil_test = y_soil_4h[:split_idx], y_soil_4h[split_idx:]
    y_risk_train, y_risk_test = y_risk[:split_idx], y_risk[split_idx:]

    print("Entrenando regresor de humedad del suelo a 4h vista...")
    regressor = RandomForestRegressor(
        n_estimators=120,
        max_depth=12,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    regressor.fit(X_train, y_soil_train)
    soil_preds = regressor.predict(X_test)
    mae = float(mean_absolute_error(y_soil_test, soil_preds))
    r2 = float(r2_score(y_soil_test, soil_preds))

    print("Entrenando clasificador de riesgo agronómico...")
    classifier = RandomForestClassifier(
        n_estimators=120,
        max_depth=10,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    classifier.fit(X_train, y_risk_train)
    risk_preds = classifier.predict(X_test)
    f1_macro = float(f1_score(y_risk_test, risk_preds, average="macro"))

    print("Entrenando detector de anomalías de sensores (IsolationForest)...")
    anomaly_detector = IsolationForest(
        n_estimators=100,
        contamination=0.02,
        random_state=42,
        n_jobs=-1,
    )
    anomaly_detector.fit(X_anom[:split_idx])

    joblib.dump(regressor, ARTIFACTS_DIR / "soil_regressor.joblib")
    joblib.dump(classifier, ARTIFACTS_DIR / "risk_classifier.joblib")
    joblib.dump(anomaly_detector, ARTIFACTS_DIR / "anomaly_detector.joblib")

    metrics = {
        "samples_total": int(len(X)),
        "samples_train": int(len(X_train)),
        "samples_test": int(len(X_test)),
        "feature_columns": FEATURE_COLUMNS,
        "anomaly_columns": ANOMALY_COLUMNS,
        "soil_regressor_mae_percent": round(mae, 3),
        "soil_regressor_r2": round(r2, 4),
        "risk_classifier_f1_macro": round(f1_macro, 4),
    }
    (ARTIFACTS_DIR / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Modelos guardados en ml/artifacts/:")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    return metrics


if __name__ == "__main__":
    train_and_save()