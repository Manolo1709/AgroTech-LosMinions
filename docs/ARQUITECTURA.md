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
| **WebSocket en memoria** | Basta con un proceso; sin Redis ni broker. | Redis pub/sub si se escalara a varios procesos. |

## Modelo de datos

Sigue el de las bases técnicas, con dos añadidos marcados (+).

- **users**(id, username único, password_hash, role)
- **parcels**(id, name, location)
- **sensors**(id texto p. ej. `t001`, parcel_id → parcels, type, unit, description, threshold_low, threshold_high)
- **sensor_data**(id, sensor_id → sensors, timestamp, value, raw JSON opcional) · índices por sensor y fecha
- **alerts**(id, sensor_id → sensors, timestamp, type LOW/HIGH, message, value (+), acknowledged)

`/api/alerts` y `/api/alerts/{id}/ack` (+) no están en la lista orientativa de
las bases, pero hacen falta para poder marcar alertas como reconocidas.

## Flujo de una lectura

1. El dispositivo o simulador hace `POST /api/sensors/t001/data` con su token.
2. `services.add_reading` guarda la fila en `sensor_data` (y el JSON original en `raw`).
3. Compara con los umbrales del sensor. Si está fuera y no hay ya una alerta
   abierta del mismo tipo, crea una en `alerts`.
4. La lectura (y la alerta, si la hay) se envía por WebSocket a quien esté
   viendo esa parcela.
5. `/api/dashboard` muestra el último valor de cada sensor con estado
   `OK`, `LOW`, `HIGH` o `SIN_DATOS`.

## Simulador

`simulator/model.py` genera valores con un ciclo diario realista (más calor y
menos humedad por la tarde, luz solo de día) más ruido. `--spike` fuerza de vez
en cuando un valor fuera de umbral para enseñar alertas en la demo en directo.
