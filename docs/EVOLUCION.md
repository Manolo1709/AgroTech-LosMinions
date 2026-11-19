# Evolución del trabajo

Registro de cómo avanza el proyecto. Añadid una entrada por cada paso
importante (normalmente, al fusionar un Pull Request).

| Fecha | Quién | Qué | PR |
|---|---|---|---|
| 2026-11-19 | Backend | Esqueleto inicial: modelos de datos, API REST con login JWT, histórico con filtros, alertas por umbral, resumen para el panel, WebSocket en tiempo real, simulador de sensores, datos de ejemplo, tests, licencia GPLv3 y documentación. | #1 |

## Problemas encontrados y cómo se resolvieron

- **Fechas con zona horaria**: la versión actual de SQLModel obliga a guardar
  fechas con zona. Se guarda todo en UTC y la API lo devuelve como `...Z`.
