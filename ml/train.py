"""Entrena modelos de referencia y guarda pipelines completos para predicción."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.features import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, TARGET

DATA = Path("ml/data/weather_soil_synthetic.csv")
ARTIFACTS = Path("ml/artifacts")


def _read_dataset(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _to_frame(rows: list[dict]):
    # Matriz object para mezclar números y categorías sin añadir pandas.
    X = np.asarray([[row[name] for name in FEATURES] for row in rows], dtype=object)
    for column in NUMERIC_FEATURES:
        index = FEATURES.index(column)
        X[:, index] = [float(value) if value not in (None, "") else np.nan for value in X[:, index]]
    for column in CATEGORICAL_FEATURES:
        index = FEATURES.index(column)
        X[:, index] = [str(value) for value in X[:, index]]
    y = np.asarray([float(row[TARGET]) for row in rows], dtype=float)
    return X, y


def _pipeline(estimator) -> Pipeline:
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encode", OneHotEncoder(handle_unknown="ignore")),
    ])
    numeric_indices = [FEATURES.index(name) for name in NUMERIC_FEATURES]
    categorical_indices = [FEATURES.index(name) for name in CATEGORICAL_FEATURES]
    prep = ColumnTransformer([
        ("numeric", numeric, numeric_indices),
        ("categorical", categorical, categorical_indices),
    ])
    return Pipeline([("preprocessing", prep), ("model", estimator)])


def train(data_path: Path = DATA, artifacts_dir: Path = ARTIFACTS) -> dict:
    rows = _read_dataset(data_path)
    X, y = _to_frame(rows)
    date_values = [row["local_date"] for row in rows]
    dates = sorted(date.fromisoformat(value) for value in set(date_values))
    if len(dates) < 3:
        raise ValueError("Se necesitan al menos tres fechas para el holdout temporal diagnóstico.")

    # Holdout temporal: las dos fechas más recientes, sin mezclar días entre train/test.
    cutoff = dates[-2]
    train_mask = np.asarray([date.fromisoformat(value) < cutoff for value in date_values])
    if not train_mask.any() or train_mask.all():
        raise ValueError("La separación temporal dejó train o test vacío.")

    X_train, y_train = X[train_mask], y[train_mask]
    X_test, y_test = X[~train_mask], y[~train_mask]
    estimators = {
        "linear_regression": LinearRegression(),
        "ridge": Ridge(alpha=1.0),
        "random_forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=42),
    }
    report = {
        "dataset_rows": len(rows),
        "train_rows": len(y_train),
        "test_rows": len(y_test),
        "train_dates": sorted(value for value in set(date_values) if date.fromisoformat(value) < cutoff),
        "test_dates": sorted(value for value in set(date_values) if date.fromisoformat(value) >= cutoff),
        "features": FEATURES,
        "target": TARGET,
        "evaluation_warning": (
            "Holdout de solo dos fechas (una semana total y etiquetas sintéticas). "
            "Métricas diagnósticas/demostrativas, no validación temporal representativa ni agronómica."
        ),
        "metrics": {},
    }

    current_index = FEATURES.index("simulated_soil_moisture_current_end_of_day_pct")
    baseline = X_test[:, current_index].astype(float)
    report["metrics"]["persistence_baseline"] = _metrics(y_test, baseline)
    for name, estimator in estimators.items():
        diagnostic = _pipeline(estimator)
        diagnostic.fit(X_train, y_train)
        report["metrics"][name] = _metrics(y_test, diagnostic.predict(X_test))

        # Los artefactos de demostración se reentrenan con todas las filas disponibles.
        final_pipeline = _pipeline(estimator)
        final_pipeline.fit(X, y)
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump({"pipeline": final_pipeline, "features": FEATURES, "target": TARGET,
                     "label_disclaimer": "Objetivo sintético; no usar para decisiones agronómicas."},
                    artifacts_dir / f"{name}.joblib")

    report["artifact_training"] = "Cada pipeline final se ajustó con todas las filas disponibles para demo; métricas usan holdout temporal aparte."
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    (artifacts_dir / "regression_metrics.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    return {"mae": float(mean_absolute_error(actual, predicted)),
            "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
            "r2": float(r2_score(actual, predicted)) if len(actual) >= 2 else None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--artifacts", type=Path, default=ARTIFACTS)
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.artifacts), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

