# Arquitectura y decisiones técnicas

## Visión general

```
 Sensores reales / simulador
          │  POST /api/sensors/{id}/data  (JSON + token)
          ▼
 ┌──────────────────────── reflex run ────────────────────────┐
 │  Backend (puerto 8000)                                      │
 │   FastAPI ── /api/...  REST                                 │
 │          └── /ws/parcels/{id}  WebSocket (tiempo real)      │
 │   services.py ── lecturas, umbrales → alertas, resumen      │
 │   SQLModel ──► SQLite (agrotech.db)                         │
 │                                                             │
 │  Frontend Reflex (puerto 3000)                              │
 │   Los State llaman a services.py con rx.session()           │
 └─────────────────────────────────────────────────────────────┘
```

Un solo proceso (`reflex run`) sirve la web y la API. La API de FastAPI se
monta dentro de Reflex con `rx.App(api_transformer=create_api())`, así que no
hay dos servidores que coordinar. La API también se puede arrancar sola con
`uvicorn backend.main:app` (útil para probar el backend sin la interfaz).

## Interfaz (Reflex)

```
 navegador ── eventos (websocket de Reflex) ──► Panel (agrotech/estado.py)
                                                    │  cada 5 s y al abrir
                                                    ▼
                                         agrotech/datos.py  ──►  backend/services.py ──► SQLite
                                                    │
                                                    ▼
                                  vistas.py pinta tarjetas Surco con marca/tokens.py
```

- **Una pantalla de trabajo** (`/`): resumen (en su punto, vigilar, en alerta), filtro por parcela, avisos abiertos y una tarjeta Surco por sensor. **Login** en `/entrar`, solo hace falta para marcar avisos como vistos.
- **Sin pasar por HTTP:** la interfaz lee la base de datos con las mismas funciones que usa la API (`services.trend`, `services.state_of`...). Así hay una sola fuente de verdad y los números de la web y de la API coinciden.
- **`datos.py` no depende de Reflex:** convierte la base de datos en diccionarios con los textos ya escritos ("Sube 6 puntos en las últimas 6 horas", "Tempero, 30–60 %"). Se prueba con pytest (`tests/test_tablero.py`).
- **Actualización en vivo:** un reloj de la página (`rx.moment`) lanza `Panel.refrescar` cada 5 s. Es más simple que mantener un WebSocket por parcela y sobra para la demo. El WebSocket `/ws/parcels/{id}` sigue disponible para otros clientes.
- **Gestión (`/gestion`):** solo para el rol admin (el enlace aparece en la cabecera). Crea, edita y borra parcelas y sensores y cambia umbrales y rango "tempero". Usa `backend/mantenimiento.py`, las mismas funciones que la API, así las reglas y los errores coinciden. Borrar pide confirmación.
- **Mapa general (`/mapa`):** página estática (`assets/mapa-general.html`) con MapLibre GL, que dibuja con la tarjeta gráfica: el zoom es continuo y, mientras llegan las imágenes nuevas, se ven las anteriores ampliadas, sin pantallas en blanco. Debajo de la foto nítida va la misma foto a poca resolución (zoom ≤ 8) como fondo. Encima, los nombres de países, provincias, ciudades, pueblos y aldeas vienen de OpenFreeMap (datos de OpenStreetMap, sin clave, https://tiles.openfreemap.org; tiles y tipografías) y se desvanecen a escala de parcela. Los gestos (rueda con zoom animado, pellizco, dos dedos) están en `assets/mapa-gestos.js`. La CSP de `deploy/nginx.conf` permite ese dominio en `connect-src`; si cambia de proveedor, hay que tocarla. El mapa de humedad es una imagen georreferenciada que se recalcula solo cuando cambian los datos.
- **Mapa de la parcela:** en `/gestion` el admin marca la parcela en un mapa (MapLibre, con foto aérea con nombres de pueblos y vista de calles, sin claves de pago; la base común está en `assets/mapa-base.js`, la misma del mapa general). Se puede ampliar a casi toda la pantalla (botón «Ampliar», Esc para cerrar). Busca un pueblo o dirección (Nominatim). Por defecto se marca con el **SIGPAC** (`assets/sigpac.js`): se ven los lindes oficiales de los recintos (teselas vectoriales de sigpac-hubcloud.es, a partir del zoom 15) y al pinchar en uno se pide su geometría exacta (`recinfobypoint`); si se pinchan varios recintos que se tocan se unen en un solo contorno. Con «A mano» se pincha punto a punto o se ajustan los puntos. Las hectáreas se calculan solas. El mapa es una página estática (`assets/editor-contorno.html`) dentro de un `iframe` del mismo dominio que rellena los campos `lat`, `lon`, `polygon` y `area` de su formulario. Se guarda en `parcels.lat/lon/polygon` (contorno como JSON). MapLibre va incluido en `assets/maplibre/`; solo las imágenes, los nombres y los recintos vienen de Esri, OpenStreetMap, OpenFreeMap y el SIGPAC (FEGA), así que el mapa necesita internet.
- **Datos agronómicos de la parcela:** `crop` (aguacate, chirimoyo, mango, olivo, almendro, maíz, tomate, cereal u otro), `soil_type` (arenoso, franco_arenoso, franco, franco_arcilloso, arcilloso), `kc` (coeficiente de cultivo FAO, por defecto el típico del cultivo: `backend/cultivos.py`) e `indoor_cover` (invernadero). Los usa el modelo de predicción de riego junto con la posición (`lat`, `lon`) y salen en `GET /api/parcels` y `GET /api/dashboard`. Se editan en `/gestion`, en "Cultivo y suelo".
- **Historial (`/sensor/<id>`):** cada tarjeta de sensor lleva a su historial. Muestra la media, el mínimo y el máximo por horas (últimas 48 h) o por días (últimos 30), con la franja "tempero" y la gráfica dibujada en SVG por `agrotech/graficas.py`. Usa `services.stats`, la misma función que `GET /api/sensors/{id}/stats`. Las fechas se muestran en hora de Madrid (de ahí la dependencia `tzdata`).
- **Marca:** colores, tipografías, botones y la tarjeta Surco salen de `marca/tokens.py`, el archivo que mantiene diseño. La interfaz no define colores propios.
- **Sesión:** el token JWT se guarda en el navegador (`rx.LocalStorage`); si caduca, la interfaz lo trata como sin sesión.
- **Primer arranque:** si la base de datos está vacía, `agrotech.py` crea usuarios, parcelas y sensores. Las lecturas llegan con el simulador o con `python -m backend.seed --history`.

## Decisiones

| Decisión | Motivo | Alternativa |
|---|---|---|
| **FastAPI montado en Reflex** | Las bases piden Reflex; FastAPI da validación, Swagger automático en `/docs` y WebSocket sin esfuerzo. Reflex ya usa FastAPI por debajo. | Endpoints solo con Reflex: menos documentación automática. |
| **SQLModel** | Es el ORM que usa Reflex (`rx.Model`, `rx.session`), así frontend y backend comparten modelos y base de datos. | SQLAlchemy puro. |
| **SQLite** por defecto | Cero instalación, un fichero, suficiente para la demo. Cambiar a PostgreSQL/MySQL es cambiar `AGRO_DATABASE_URL`. | PostgreSQL si se despliega con varios usuarios a la vez. |
| **Lógica en `services.py`**, no en las rutas | El frontend Reflex la reutiliza sin pasar por HTTP y se prueba fácil. | Duplicar consultas en la interfaz. |
| **JWT + bcrypt** | Estándar, sin estado en el servidor, fácil de usar desde dispositivos y el simulador. | Sesiones con cookie. |
| **Lecturas abiertas, escrituras con token** | Facilita la demo y el panel; un dispositivo o persona sin token no puede meter datos falsos. Se puede cerrar todo con `AGRO_PUBLIC_READ=0`. | Todo con token. |
| **Fechas en UTC ISO 8601 con `Z`** | Igual que el ejemplo de las bases; sin líos de horario de verano. La interfaz las pasa a hora local. | Hora local en BD. |
| **Una alerta abierta por sensor y tipo** | Si la temperatura pasa de 35 ºC durante una hora, no queremos 720 alertas: se crea una y no se repite hasta que alguien la reconoce. | Una alerta por lectura. |
| **Tres estados (ok / vigilar / alerta)** | Es lo que dibuja la tarjeta "Surco" de la marca. Cada sensor tiene un rango bueno ("tempero", `range_low`/`range_high`) y unos umbrales de alerta más amplios (`threshold_low`/`threshold_high`). Dentro del rango: ok. Fuera del rango pero dentro de los umbrales: vigilar (no hay alerta). Fuera de los umbrales: alerta. | Solo ok/alerta; la tarjeta no tendría término medio. |
| **Tendencia calculada en el servidor** | `GET /api/sensors/{id}/trend` devuelve 12 puntos de las últimas horas, el cambio y la frase lista ("Sube 3 puntos en las últimas 6 horas"). Así la web y la app móvil enseñan lo mismo y el frontend solo dibuja. | Que cada pantalla calcule la tendencia con el histórico. |
| **Avisos con título y texto** | Siguen la guía de marca: título corto ("Riego recomendado") y texto "Parcela · medida y valor · tendencia". El título se calcula al servir la alerta; el texto se guarda en `alerts.message`. | Guardar solo un mensaje genérico. |
| **Histórico agregado en Python** | `GET /api/sensors/{id}/stats` agrupa por hora o por día UTC con `services.stats`, con rango máximo (31 o 366 días) para acotar la consulta. Sirve igual en SQLite y PostgreSQL. | Agrupar con funciones SQL de fecha, que cambian según el motor. |
| **Gestión solo para admin** | `POST/PATCH/DELETE` de parcelas y sensores van en `backend/api/gestion.py`, con una dependencia `admin_only` en todo el router (401 sin token, 403 si no eres admin). Una parcela con sensores no se borra (409); borrar un sensor se lleva sus lecturas y avisos. Los umbrales se validan con los valores finales (mínimo < máximo). | Dejar que cualquier usuario autenticado cambie umbrales. |
| **WebSocket en memoria** | Basta con un proceso; sin Redis ni broker. | Redis pub/sub si se escalara a varios procesos. |

## Modelo de datos

Sigue el de las bases técnicas, con los añadidos marcados (+).

- **users**(id, username único, password_hash, role)
- **parcels**(id, name, location, area_ha (+), lat (+), lon (+), polygon (+, JSON), crop (+), soil_type (+), kc (+), indoor_cover (+))
- **sensors**(id texto p. ej. `t001`, parcel_id → parcels, type, unit, description, threshold_low, threshold_high, range_low (+), range_high (+))
- **sensor_data**(id, sensor_id → sensors, timestamp, value, raw JSON opcional) · índices por sensor y fecha
- **alerts**(id, sensor_id → sensors, timestamp, type LOW/HIGH, message, value (+), acknowledged)

`/api/alerts`, `/api/alerts/{id}/ack`, `/api/sensors/{id}/trend` y `/api/sensors/{id}/stats` (+) no están en la lista orientativa de
las bases, pero hacen falta para poder marcar alertas como reconocidas.

## Flujo de una lectura

1. El dispositivo o simulador hace `POST /api/sensors/t001/data` con su token.
2. `services.add_reading` guarda la fila en `sensor_data` (y el JSON original en `raw`).
3. Compara con los umbrales del sensor. Si está fuera y no hay ya una alerta
   abierta del mismo tipo, crea una en `alerts`, con el texto del aviso
   (parcela, valor y cambio de las últimas 6 h).
4. La lectura (y la alerta, si la hay) se envía por WebSocket a quien esté
   viendo esa parcela.
5. `/api/dashboard` muestra el último valor de cada sensor con su `state`
   (`ok`, `vigilar`, `alerta`, `sin_datos`), el rango bueno y la frase de
   tendencia. `status` (`OK`, `LOW`, `HIGH`, `SIN_DATOS`) sigue disponible.

## Simulador

`simulator/model.py` genera valores con un ciclo diario realista (más calor y
menos humedad por la tarde, luz solo de día) más ruido. `--spike` fuerza de vez
en cuando un valor fuera de umbral para enseñar alertas en la demo en directo. Además, `SENSOR_BIAS` desplaza tres sensores para que la demo
tenga siempre parcelas en distintos estados: la finca del sur seca, la tierra
labrada encharcada y los aguacates con calor por la tarde (igual que la landing).

## Datos de ejemplo

Seis parcelas, las de la maqueta de la landing (Olivar, Almendros, Aguacates,
Maíz, Tierra labrada, Finca del sur), con tres sensores cada una: temperatura
`t00N`, humedad del suelo `hs00N` y luz `l00N` (N = número de parcela).

**Nombres de las páginas estáticas:** Reflex exporta cada ruta de la app como `<ruta>.html` (`/mapa` → `mapa.html`). Un fichero de `assets/` con ese mismo nombre se pisa con la página exportada y el `iframe` carga la página equivocada o da 404. Por eso los ficheros de `assets/` no se llaman como ninguna ruta (`/avisos`, `/mapa`, `/mapa-3d`, `/gestion`, `/entrar`...): `lista-avisos.html`, `vista-3d.html`, `editor-contorno.html`.
