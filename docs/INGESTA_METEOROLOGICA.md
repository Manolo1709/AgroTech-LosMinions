# Ingesta meteorológica

## Alcance

La ingesta meteorológica es independiente de `sensor_data`: los productos de
modelos y las estaciones de IFAPA no son lecturas de sensores instalados en la
parcela. La salida normalizada conserva la fuente, la variable original, su
unidad original, la unidad canónica, el intervalo de validez, la resolución,
el tipo de dato y la referencia a la respuesta original.

## Fuentes

### Open-Meteo

Para cada parcela con coordenadas se consultan:

- `https://archive-api.open-meteo.com/v1/archive`: últimos siete días completos,
  con resolución horaria, una vez al día.
- `https://api.open-meteo.com/v1/forecast`: siete días de previsión horaria,
  hasta cada seis horas.

Variables solicitadas: `temperature_2m`, `relative_humidity_2m`,
`precipitation`, `shortwave_radiation` y `et0_fao_evapotranspiration`. Se envía
`timezone=UTC`, temperatura en grados Celsius y precipitación en milímetros.
Temperatura y humedad son valores instantáneos horarios. Precipitación y ET₀
son sumas de la hora precedente; la radiación solar es la media de la hora
precedente. No se piden datos de 15 minutos ni se interpolan datos horarios.

El archivo de Open-Meteo es reanálisis/modelo, no una estación meteorológica
local; las filas se marcan `data_kind=reanalysis` y `measurement_kind=modelled`.
La previsión se marca `data_kind=forecast`; `issued_at` registra el instante
en que AgroTech obtuvo esa versión. La API genérica consultada no devuelve en
la respuesta el identificador de inicialización del modelo.

### IFAPA RIA

Se descarga el catálogo `/estaciones`, se descartan estaciones inactivas o sin
coordenadas interpretables y se elige la estación geográficamente más cercana
por distancia de Haversine. La relación queda guardada en
`parcel_ria_stations` y se vuelve a calcular cuando se actualiza el catálogo.
Las estaciones comunes a varias parcelas se descargan una vez por ronda.

Se consultan datos diarios del rango de los últimos catorce días completos
mediante `/datosdiarios/{provincia}/{estacion}/{inicio}/{fin}/true`. Se conservan
como intervalos de día local Europe/Madrid convertidos a UTC; por cambio de
hora, la duración UTC puede ser 23, 24 o 25 horas. No se crean puntos horarios.

El adaptador reconoce campos diarios documentados por RIA para temperaturas,
humedad relativa, ET₀, precipitación, radiación, velocidad y dirección del
viento. Las unidades se guardan por variable en `backend/weather/sources/ifapa.py`.
Las respuestas originales se almacenan incluso si el contenido no se reconoce,
y el registro de descarga recoge el error de normalización para facilitar el
ajuste del parser.

## Persistencia

- `weather_fetches`: solicitud, hora de consulta, estado HTTP, tipo de contenido,
  cuerpo JSON original, SHA-256, alcance de la petición y errores.
- `weather_observations`: una fila por variable normalizada y periodo, con unidad
  de origen y normalizada, identificador de punto, resolución y vintage de
  previsión cuando aplica. La clave determinista evita duplicar observaciones;
  si RIA corrige un valor diario, la fila normalizada se actualiza y la respuesta
  bruta anterior permanece.
- `ria_stations` y `parcel_ria_stations`: catálogo activo y asociación automática
  de estación más cercana.

`backend.weather.repository.observations_for_parcel` recupera conjuntamente la
serie Open-Meteo de la ubicación y la serie diaria de la estación IFAPA asignada.
El consumidor debe respetar `source`, `data_kind`, `measurement_kind` y
`resolution_seconds`; no debe asumir que las dos series tienen la misma
frecuencia ni que todos los datos son mediciones directas.

## Ejecución

Una ronda puntual:

```bash
python -m backend.weather.ingestion
```

Para activar la tarea en segundo plano de la API:

```dotenv
AGRO_WEATHER_INGEST_ENABLED=1
AGRO_WEATHER_INGEST_SECONDS=21600
```

Por defecto la tarea queda desactivada para que los entornos locales y CI no
dependan de servicios externos. La ingesta puntual registra los errores HTTP
recibidos y continúa con las demás parcelas/fuentes.

## Validación pendiente

La documentación oficial confirma los controladores de estación y datos
diarios. La red de ejecución utilizada al desarrollar este cambio no permite
conectar directamente con el host IFAPA, por lo que la primera ejecución con
conectividad debe comprobar el esquema JSON de estación y de dato diario y
confirmar las unidades en `hourly_units` de Open-Meteo y los nombres/unidades
de IFAPA. Las respuestas se conservan en bruto para hacer esa comprobación sin
perder los datos de origen.
