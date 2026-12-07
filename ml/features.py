"""Esquema único de variables para entrenar y servir el modelo de regresión."""

TARGET = "simulated_soil_moisture_next_day_end_pct"
NUMERIC_FEATURES = [
    "kc",
    "simulated_soil_moisture_current_end_of_day_pct",
    "openmeteo_temperature_mean_c",
    "openmeteo_relative_humidity_mean_pct",
    "openmeteo_precipitation_sum_mm",
    "openmeteo_solar_radiation_mean_wm2",
    "openmeteo_et0_sum_mm",
]
CATEGORICAL_FEATURES = ["crop", "soil_type", "indoor_cover"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

# IFAPA se conserva en el dataset de auditoría. Con solo el 25 % de cobertura
# no se incorpora al estimador inicial para evitar imputación dominante.
EXCLUDED_COLUMNS = [
    "parcel_id", "parcel_name", "local_date", "weather_sources",
    "label_origin", "label_assumptions", TARGET,
]

