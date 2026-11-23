# Evolución del trabajo

Registro de cómo avanza el proyecto. Añadid una entrada por cada paso
importante (normalmente, al fusionar un Pull Request).

| Fecha | Quién | Qué | PR |
|---|---|---|---|
| 2026-11-19 | Backend | Esqueleto inicial: modelos de datos, API REST con login JWT, histórico con filtros, alertas por umbral, resumen para el panel, WebSocket en tiempo real, simulador de sensores, datos de ejemplo, tests, licencia GPLv3 y documentación. | #1 |
| 2026-11-23 | Backend | Alineación con la marca Tilth: estados ok/vigilar/alerta con rango "tempero", `GET /api/sensors/{id}/trend` (tendencia de 6 h), avisos con título y texto "Parcela · medida y valor · tendencia", y datos de ejemplo con las 6 parcelas de la landing. | #2 |

## Problemas encontrados y cómo se resolvieron

- **Fechas con zona horaria**: la versión actual de SQLModel obliga a guardar
  fechas con zona. Se guarda todo en UTC y la API lo devuelve como `...Z`.
- **Rango bueno frente a umbral de alerta**: la marca necesita un estado
  intermedio ("vigilar"). Las bases solo hablan de umbrales, así que se añadió
  un rango bueno aparte (`range_low`/`range_high`) en vez de cambiar el
  significado de los umbrales.
- **Base de datos antigua**: al añadir columnas, quien tenga un `agrotech.db`
  anterior debe borrarlo y volver a ejecutar `python -m backend.seed --history`.
