# Dataset de meteorología + etiquetas sintéticas

Generar/reconstruir el CSV desde la base indicada por `AGRO_DATABASE_URL`:

```powershell
.venv\Scripts\python -m ml.build_dataset
```

La salida predeterminada es `ml/data/weather_soil_synthetic.csv`, con metadatos
resumidos en `ml/data/weather_soil_synthetic.metadata.json`. Se puede elegir otra
ruta con `--out`.

## Cómo se construye cada fila

- Base temporal diaria, en fecha local de la parcela (Europe/Madrid).
- Entradas Open-Meteo: media diaria de temperatura, humedad relativa y radiación;
  suma diaria de precipitación y ET0. Solo se usa `reanalysis` histórico.
- IFAPA se incorpora en columnas propias, cuando existe una asociación de estación
  y una observación para ese día. Conserva su resolución diaria; no se interpola.
- La etiqueta es una humedad de suelo **simulada** al cierre del día siguiente.
  Se obtiene recursivamente a partir de un estado sintético inicial de 55 %, lluvia
  efectiva estimada, ET0 por Kc y límites didácticos. No se consultan lecturas de
  `sensor_data`, Tilth, Arduino, previsiones, ni datos de riego.
- Cada predictor de fecha t usa solo el tiempo de ese día. El clima de t+1 se usa
  exclusivamente para generar la etiqueta de simulación, nunca como predictor.

Estas etiquetas solo sirven para demostrar el pipeline. Los factores de conversión
y límites del balance son supuestos pedagógicos, no mediciones de suelo ni valores
agronómicos calibrados. Las métricas futuras no deben presentarse como validez real.

## Flujo de trabajo ML

Desde la raíz del proyecto y con el entorno virtual activado:

```powershell
.venv\Scripts\python -m ml.build_dataset
.venv\Scripts\python -m ml.audit_dataset
.venv\Scripts\python -m ml.train
```

La auditoría produce `ml/data/weather_soil_synthetic.audit.json`; cuenta duplicados,
categorías, rangos, ausencias IFAPA y su distribución por parcela/estación. En la
instantánea auditada hay 48 filas, 8 parcelas, 6 días y ningún duplicado. IFAPA falta
en 36 filas (75 %): las parcelas afectadas comparten las estaciones `18:101`,
`23:15` y `18:11`, cuyos fetches guardados devolvieron HTTP 500. No se imputan estas
columnas ni se usan para entrenar; se conservan en el CSV para trazabilidad. La
estación asignada aparece como `ifapa_station_id`.

## Variables y preparación

El esquema está en `ml/features.py`. Se predice `simulated_soil_moisture_next_day_end_pct`.
Entradas: cultivo, suelo, Kc, cubierta, humedad sintética actual y cinco agregados
diarios Open-Meteo. `parcel_id`, nombre, fecha, columnas IFAPA y metadatos de etiqueta
se excluyen: los identificadores/fechas no son señales predictivas y IFAPA tiene solo
25 % de cobertura. `ml/train.py` encapsula imputación mediana, escalado numérico y
one-hot encoding dentro de cada pipeline; el holdout usa las dos fechas más recientes.

## Modelos y evaluación

`python -m ml.train` compara Linear Regression, Ridge y Random Forest contra la
persistencia (humedad actual = predicción de mañana), con MAE, RMSE y R². La
separación temporal tiene 32 filas de entrenamiento y 16 de prueba, pero solo dos
días de prueba: son métricas demostrativas, no una evaluación representativa. Los
pipelines serializados y `regression_metrics.json` se guardan en `ml/artifacts/`.

## Clasificación

No se genera todavía un clasificador ni se inventan umbrales por cultivo/suelo: no
hay límites de humedad calibrados o facilitados por el usuario y el objetivo actual
es un balance sintético acotado (49,69–56,88 % en esta instantánea). Definir clases
con umbrales arbitrarios haría que el clasificador aprendiera etiquetas ficticias.
El paso se podrá cerrar cuando existan umbrales validados y etiquetas con suficientes
ejemplos por clase; véase `ml/CLASSIFICATION_STATUS.md`.

## Predicción de una parcela

Tras entrenar, los modelos se cargan mediante `ml.predict.predict_soil_moisture`.
La entrada debe contener todas las columnas declaradas en `FEATURES` en
`ml/features.py`; devuelve el valor estimado y advierte que procede de etiquetas
sintéticas. Ejemplo de campos: `crop="aguacate"`, `soil_type="franco_arenoso"`,
`kc=0.85`, `indoor_cover=False`, humedad actual y cinco agregados meteorológicos.

```python
from ml.predict import predict_soil_moisture

resultado = predict_soil_moisture({
    "kc": 0.85,
    "simulated_soil_moisture_current_end_of_day_pct": 55.0,
    "openmeteo_temperature_mean_c": 15.0,
    "openmeteo_relative_humidity_mean_pct": 70.0,
    "openmeteo_precipitation_sum_mm": 1.0,
    "openmeteo_solar_radiation_mean_wm2": 120.0,
    "openmeteo_et0_sum_mm": 1.8,
    "crop": "aguacate",
    "soil_type": "franco_arenoso",
    "indoor_cover": False,
})
print(resultado)
```

## Integración en la app

El backend expone `GET /api/ml/predictions` (JWT de lectura o lectura pública según
la configuración existente). El tablero Reflex usa el mismo servicio directamente
porque frontend y API comparten proceso y base de datos. Para cada parcela con
meteorología completa se prefiere la previsión Open-Meteo del día actual; si falta,
se usa el reanálisis reciente disponible. El horizonte y la fuente se devuelven junto
a cada predicción. Como no hay sensor de humedad del suelo real, el backend pasa
55 % sintético como estado actual y la interfaz lo señala expresamente. Si no hay
una jornada meteorológica completa, las variables meteorológicas ausentes se pasan
como `NaN` al pipeline, que las imputa usando las medianas aprendidas al entrenar;
la interfaz etiqueta ese caso como "clima de referencia del entrenamiento" y no
muestra un estado de error de Open-Meteo.
