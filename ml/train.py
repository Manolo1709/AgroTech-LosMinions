# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entrena y evalúa los modelos de ML usando clima real + balance hídrico multi-escenario.

Uso:
    python -m ml.train
"""

import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import f1_score, mean_absolute_error, r2_score

from ml.dataset import build_matrices_for_scenarios
from ml.features import ANOMALY_COLUMNS, FEATURE_COLUMNS

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"

TRAIN_SCENARIOS = ("normal", "ola_calor", "riego_excesivo")
TEST_SCENARIOS = ("sequia", "lluvia_intensa")


def train_and_save() -> dict:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Cargando clima real y generando escenarios de entrenamiento {TRAIN_SCENARIOS}...")
    X_train, y_soil_train, y_risk_train, X_anom_train, _ = build_matrices_for_scenarios(
        scenarios=TRAIN_SCENARIOS, days_per_scenario=45, step_minutes=15, seed=42, use_real_weather=True
    )

    print(f"Cargando clima real y generando escenarios inéditos de validación {TEST_SCENARIOS}...")
    X_test, y_soil_test, y_risk_test, _, _ = build_matrices_for_scenarios(
        scenarios=TEST_SCENARIOS, days_per_scenario=30, step_minutes=15, seed=99, use_real_weather=True
    )

    print("Entrenando regresor de humedad del suelo a 4h vista...")
    regressor = RandomForestRegressor(
        n_estimators=140,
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
        n_estimators=140,
        max_depth=10,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    classifier.fit(X_train, y_risk_train)
    risk_preds = classifier.predict(X_test)
    f1_macro = float(f1_score(y_risk_test, risk_preds, average="macro"))

    print("Entrenando y validando detector de anomalías de hardware (IsolationForest)...")
    anomaly_detector = IsolationForest(
        n_estimators=120,
        contamination=0.02,
        random_state=42,
        n_jobs=-1,
    )
    anomaly_detector.fit(X_anom_train)

    _, _, _, X_anom_eval, y_fault_eval = build_matrices_for_scenarios(
        scenarios=("normal", "fallo_sensor"), days_per_scenario=25, step_minutes=15, seed=77, use_real_weather=True
    )
    raw_anom = anomaly_detector.predict(X_anom_eval)
    pred_fault = np.where(raw_anom == -1, 1, 0)
    anomaly_f1 = float(f1_score(y_fault_eval, pred_fault, zero_division=0))

    joblib.dump(regressor, ARTIFACTS_DIR / "soil_regressor.joblib")
    joblib.dump(classifier, ARTIFACTS_DIR / "risk_classifier.joblib")
    joblib.dump(anomaly_detector, ARTIFACTS_DIR / "anomaly_detector.joblib")

    metrics = {
        "weather_context": "Open-Meteo Archive (Motril & Almuñécar) + Soil Water Balance",
        "train_scenarios": list(TRAIN_SCENARIOS),
        "test_scenarios": list(TEST_SCENARIOS),
        "samples_train": int(len(X_train)),
        "samples_test": int(len(X_test)),
        "feature_columns": FEATURE_COLUMNS,
        "anomaly_columns": ANOMALY_COLUMNS,
        "soil_regressor_mae_percent": round(mae, 3),
        "soil_regressor_r2": round(r2, 4),
        "risk_classifier_f1_macro": round(f1_macro, 4),
        "anomaly_detector_f1": round(anomaly_f1, 4),
    }
    (ARTIFACTS_DIR / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Modelos y métricas guardados en ml/artifacts/:")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    return metrics


if __name__ == "__main__":
    train_and_save()