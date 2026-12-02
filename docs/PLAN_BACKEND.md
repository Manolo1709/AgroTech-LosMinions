# Plan del backend

Entrega: **8 de diciembre de 2026**. Gran Final: **16 de diciembre**.
Cada tarea = una rama + un Pull Request revisado por otro miembro.

## Hecho (PR #1, rama `feature/esqueleto-backend`)

- [x] Estructura del proyecto Reflex + paquete `backend/`
- [x] Tablas users, parcels, sensors, sensor_data, alerts (SQLModel + SQLite)
- [x] `POST /api/auth/login` con JWT y contraseñas bcrypt
- [x] `GET /api/parcels`, `GET /api/parcels/{id}/sensors`
- [x] `POST` y `GET /api/sensors/{id}/data` con filtros `from`, `to`, `limit`
- [x] Alertas LOW/HIGH automáticas por umbral, sin duplicar las abiertas
- [x] `GET /api/alerts`, `POST /api/alerts/{id}/ack`
- [x] `GET /api/dashboard`
- [x] `WS /ws/parcels/{id}` (opcional en las bases)
- [x] Simulador de sensores con ciclo diario y picos para la demo
- [x] Datos de ejemplo (`python -m backend.seed --history`)
- [x] 10 tests con pytest, licencia GPLv3, README con ejemplos, arquitectura

## Hecho (PR #2, rama `feature/alineacion-diseno`)

- [x] Estados ok / vigilar / alerta con rango "tempero" por sensor
- [x] `GET /api/sensors/{id}/trend?hours=6`: 12 puntos, cambio y frase lista
- [x] Avisos con título y texto "Parcela · medida y valor · tendencia"
- [x] Datos de ejemplo con las 6 parcelas de la landing y sensores en distintos estados
- [x] 16 tests

## Hecho (PR #3, rama `feature/frontend-reflex`)

- [x] Tablero en Reflex con la marca Tilth: resumen, filtro por parcela, tarjetas Surco, avisos
- [x] Login en `/entrar` y botón para marcar avisos como vistos
- [x] Actualización automática cada 5 s
- [x] 22 tests (6 nuevos para lo que pinta la interfaz)

## Hecho (rama `feature/frontend-gestion`)

- [x] Pantalla `/gestion` para el admin: crear, editar y borrar parcelas y sensores, y cambiar umbrales
- [x] Lógica de alta/cambio/baja compartida entre API e interfaz (`backend/mantenimiento.py`)

## Hecho (rama `feature/frontend-historial`)

- [x] Página `/sensor/<id>` con media, mínimo y máximo por horas o por días (usa `/stats`)
- [x] Las tarjetas de sensor llevan al historial

## Hecho (rama `feature/mapa-parcelas`)

- [x] Marcar la parcela en un mapa (posición, contorno y hectáreas) desde `/gestion`
- [x] `lat`, `lon` y `polygon` en la API de parcelas; las bases de datos antiguas reciben las columnas nuevas al arrancar
- [x] `crop`, `soil_type`, `kc` e `indoor_cover` por parcela (datos para el modelo de riego), editables en `/gestion`

## Hecho (rama `feature/riego-sensor-caido`)

- [x] Sensor caído: si un sensor lleva `AGRO_STALE_MINUTES` (30 por defecto) sin enviar, se crea un aviso `CAIDO` ("Sensor sin señal"); se cierra solo cuando vuelve a llegar una lectura. La tarjeta muestra "Sin señal hace X"
- [x] Recomendación de riego: `GET /api/parcels/{id}/irrigation` con la previsión de Open-Meteo (ET0 y lluvia a 3 días), el kc del cultivo y la humedad real del suelo. Se enseña en cada parcela del tablero
- [x] Riegos programados: Tilth guarda cuándo y cuánto regar; la válvula (usuario técnico) consulta `/irrigations/due` y avisa con `/done`. Tilth no abre válvulas por sí mismo: eso depende del hardware.

## Hecho (rama `feature/buscador-zonas`)

- [x] Zona (sitio) por parcela: Granada, Jaén… editable en `/gestion`, en la API (`zone`) y filtro por zonas en el tablero
- [x] Buscador de fincas por nombre, ubicación, zona o cultivo (sin distinguir tildes)

## Hecho (rama `feature/ficha-grafica`)

- [x] Página `/parcela/<id>`: riego recomendado, el tiempo de 7 días, sensores y una gráfica con todos los datos de la parcela
- [x] Gráfica interactiva (`assets/grafica.html`): varios sensores a la vez, cada uno a su escala, escala de tiempo (6 h, 24 h, 7 d, 30 d, con previsión), zoom por arrastre y rueda, desplazamiento, avisos marcados y tiempo exterior (temperatura y lluvia)
- [x] `GET /api/parcels/{id}/series` agrupa en el servidor (SQL) para que acercar el zoom pida tramos más finos sin traer todas las lecturas

## Semana 1 (19–25 nov): cerrar lo básico con el equipo de interfaz

- [x] `feature/ci` · GitHub Actions que pase `pytest` en cada PR (incluido en PR #1)
- [x] Acordar con frontend qué datos necesita cada pantalla y ajustar `/api/dashboard` (la tarjeta Surco sale de `/dashboard` y `/trend`)
- [x] `feature/historico-agregado` · `GET /api/sensors/{id}/stats?interval=hour|day` (media, mín, máx) para gráficas de más de 6 h
- [x] `feature/crud-parcelas` · crear/editar/borrar parcelas y sensores, y cambiar umbrales (solo rol admin)

## Semana 2 (26 nov – 2 dic): robustez

- [ ] `feature/roles` · permisos por rol (admin gestiona, técnico reconoce alertas, agricultor solo ve)
- [ ] `feature/ingesta-lote` · `POST /api/sensors/data/batch` para que un dispositivo envíe varias lecturas a la vez
- [ ] `feature/token-dispositivo` · clave por sensor para dispositivos, en vez de usuario/contraseña
- [ ] Validar rangos físicos (p. ej. humedad 0–100 %) y rechazar lecturas imposibles
- [ ] Limpieza: borrar lecturas de más de N días o agregarlas

## Semana 3 (3–8 dic): entrega

- [x] Despliegue con Docker (ver docs/DESPLIEGUE.md) · falta elegir servidor y probar con el simulador encendido
- [ ] Revisar README, arquitectura y evolución; capturas de la app
- [ ] Ensayo de la demo: simulador con `--spike` para enseñar alertas en directo

## Ideas si sobra tiempo (puntúan en innovación)

- Avisos por Telegram o correo cuando salta una alerta
- Exportar histórico a CSV

## Decisiones abiertas

- Motor de base de datos final: SQLite vale para la demo; PostgreSQL si se despliega.
- Dónde se despliega para la final.
