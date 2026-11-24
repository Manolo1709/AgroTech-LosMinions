# Evolución del trabajo

Registro de cómo avanza el proyecto. Añadid una entrada por cada paso
importante (normalmente, al fusionar un Pull Request).

| Fecha | Quién | Qué | PR |
|---|---|---|---|
| 2026-11-19 | Backend | Esqueleto inicial: modelos de datos, API REST con login JWT, histórico con filtros, alertas por umbral, resumen para el panel, WebSocket en tiempo real, simulador de sensores, datos de ejemplo, tests, licencia GPLv3 y documentación. | #1 |
| 2026-11-23 | Backend | Alineación con la marca Tilth: estados ok/vigilar/alerta con rango "tempero", `GET /api/sensors/{id}/trend` (tendencia de 6 h), avisos con título y texto "Parcela · medida y valor · tendencia", y datos de ejemplo con las 6 parcelas de la landing. | #2 |
| 2026-11-23 | Backend | Interfaz en Reflex con la marca Tilth: tablero de parcelas con tarjetas Surco (valor, estado, tendencia de 6 h), avisos, filtro por parcela, login para marcar avisos y actualización cada 5 s. | #3 |
| 2026-11-23 | Backend | Despliegue con Docker: imagen única (web + API en el puerto 3000), `docker-compose.yml` con volumen para la base de datos, perfil `demo` con el simulador y guía en `docs/DESPLIEGUE.md`. | #4 |
| 2026-11-23 | Backend | Histórico agregado: `GET /api/sensors/{id}/stats?interval=hour` (o `day`) con media, mínimo y máximo por hora o por día para gráficas de más de 6 h. | #5 |
| 2026-11-23 | Backend | Gestión de parcelas y sensores solo para admin: crear, editar, borrar y cambiar umbrales (`POST/PATCH/DELETE /api/parcels` y `/api/sensors`), con validación y 3 tests nuevos. | #6 |
| 2026-11-23 | Backend | Pantalla de gestión en la interfaz (`/gestion`, solo admin): parcelas, sensores y umbrales, con la misma lógica que la API. | #7 |
| 2026-11-23 | Backend | Página de historial por sensor (`/sensor/<id>`): media, mínimo y máximo por horas o por días, con la franja de tempero. Cada tarjeta lleva a ella. | #8 |
| 2026-11-23 | Backend | Mapa para marcar la parcela (posición, contorno y hectáreas) en la pantalla de gestión, con `lat`, `lon` y `polygon` en la API, y migración automática de columnas nuevas en bases de datos antiguas. Además, cultivo, tipo de suelo, kc e invernadero por parcela para el modelo de riego. | #9 |

## Problemas encontrados y cómo se resolvieron

- **Fechas con zona horaria**: la versión actual de SQLModel obliga a guardar
  fechas con zona. Se guarda todo en UTC y la API lo devuelve como `...Z`.
- **Rango bueno frente a umbral de alerta**: la marca necesita un estado
  intermedio ("vigilar"). Las bases solo hablan de umbrales, así que se añadió
  un rango bueno aparte (`range_low`/`range_high`) en vez de cambiar el
  significado de los umbrales.
- **Base de datos antigua**: al arrancar, `init_db` añade solas las columnas
  opcionales nuevas (`parcels.lat/lon/polygon`), así que ya no hay que borrar
  `agrotech.db`. Las columnas obligatorias nuevas sí exigirían una migración.
- **Rejillas responsivas**: en Reflex, `grid_template_columns` con valores por
  breakpoint no se aplicaba en `rx.box`; se usan `rx.grid(columns={...})` y
  `rx.flex(direction={...})`. Además el breakpoint `xl` de Radix empieza en
  1640 px, así que las tres tarjetas por parcela usan `lg` (1280 px).
- **URL pública en producción**: Reflex fija en el build las direcciones del
  websocket (`REFLEX_API_URL`); si no se define, el navegador intenta conectar
  a `localhost`. Está en `.env.example` y en la guía de despliegue.
- **Dependencias nuevas de Reflex**: `rx.moment` instala `moment` y
  `react-moment` la primera vez; hay que reiniciar `reflex run` si el servidor
  de desarrollo estaba abierto (error 504 "Outdated Optimize Dep").
