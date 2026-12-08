<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/tilth-logo-fondo-oscuro.svg">
    <img src="assets/tilth-logo-fondo-claro.svg" alt="Tilth" width="196">
  </picture>
</p>

<h1 align="center">La tierra, en su punto</h1>

Proyecto del equipo **Los Minions** para el **II Reto Agrotech 2026** (Granada).

Tilth es una aplicación web y Android para consultar las lecturas de los sensores de suelo, clima y luz de tus parcelas. Te ayuda a decidir cuándo regar, cuándo esperar y qué avisos necesitan atención.

> *Tilth* (/tɪlθ/): en inglés, el estado de la tierra labrada cuando está lista para sembrar: suelta, húmeda en su justa medida, viva. En español, **tempero**.

## Índice

- [Recursos](#recursos)
- [Estructura](#estructura)
- [Landing](#landing)
- [Marca](#marca)
- [Backend y aplicación web](#backend-y-aplicación-web-reflex--api)
  - [Instalación](#instalación)
  - [Ejecución](#ejecución)
  - [API](#api)
- [Cómo trabajamos con Git](#cómo-trabajamos-con-git)
- [Tilth para Android](#tilth-para-android)
- [Licencia](#licencia)

## Recursos

- [Web oficial de Tilth](https://tilth.es/)
- [Descargar Tilth 1.1 para Android](https://raw.githubusercontent.com/Manolo1709/AgroTech-LosMinions/aplicacion/android/entrega/Tilth-1.1.apk)
- [Guía de instalación y uso para Android](https://github.com/Manolo1709/AgroTech-LosMinions/blob/aplicacion/android/README.md)

## Estructura

```text
.
├── agrotech/                 Aplicación web en Reflex
│   ├── agrotech.py           Configuración de la app y sus páginas
│   ├── estado.py             Sesión, tablero y avisos
│   └── vistas.py             Componentes de la interfaz
├── android/                  Aplicación Android en Kotlin
│   ├── app/                  Código y recursos de la app
│   │   └── build.gradle.kts  Configuración y versión de la APK
│   ├── settings.gradle.kts   Configuración del proyecto Android
│   └── README.md             Instalación, uso y compilación
├── assets/                   Estilos, imágenes y paneles de la app web
│   ├── campo.css             Estilos del tablero
│   └── mapa-general.html     Mapa interactivo
├── backend/                  API, base de datos y servicios
│   ├── api/                  Rutas de la API
│   ├── main.py               Punto de entrada de FastAPI
│   ├── models.py             Modelos de datos
│   ├── services.py           Lecturas, alertas y resúmenes
│   └── seed.py               Carga de datos de ejemplo
├── deploy/                   Configuración del servidor web
│   └── nginx.conf            Rutas públicas y proxy
├── docs/                     Documentación y capturas
│   ├── ARQUITECTURA.md       Diseño del sistema
│   └── DESPLIEGUE.md         Guía de despliegue
├── landing/                  Portada pública
│   ├── index.html            Presentación de Tilth
│   ├── entrar.html           Acceso y registro
│   └── media/                Imágenes y vídeo de la portada
├── marca/                    Identidad visual y logotipos
│   ├── DESIGN.md             Guía de diseño
│   └── tokens.css            Variables visuales
├── ml/                       Datos, entrenamiento y predicciones
│   ├── README_DATASET.md     Documentación del conjunto de datos
│   └── train.py              Entrenamiento del modelo
├── originales/              Archivos originales de imagen y vídeo
├── simulator/               Simulador de lecturas de sensores
│   └── simulate.py           Ejecución del simulador
├── tests/                   Pruebas automáticas del servidor
├── .env.example             Ejemplo de configuración
├── Dockerfile               Imagen del proyecto
├── docker-compose.yml       Servicios del despliegue
├── requirements.txt         Dependencias de Python
├── rxconfig.py               Configuración de Reflex
├── LICENSE                   Licencia GNU GPL v3
└── README.md
```

## Landing

La portada presenta Tilth con escenas que avanzan al desplazarte por la página.

1. **Hero:** el logo es una ventana a la tierra. Al hacer scroll, el vídeo avanza y la cámara sube hasta Sierra Nevada.
2. **El nombre:** explicación de *tilth*. La hoja del logo pasa por varias tierras hasta quedarse en verde.
3. **«Si el suelo hablara…»:** maqueta 3D de una finca simulada (olivar, almendros, aguacates, maíz, tierra labrada y una finca seca) en three.js.
   - Al pasar el ratón por una parcela, se levanta y muestra su lectura; al hacer clic, sube girando 180° y abre un panel con humedad, temperatura y luz.
   - Al hacer scroll, la cámara pasa a vista cenital y la finca se convierte en un mapa de humedad con la cifra de cada parcela. Aparece el remate *«ahora lo hace.»* y cada parcela "piensa" en voz alta con un globo de pensamiento (una de ellas encharcada, otra seca).
4. **Y si se queja, te avisa:** el globo de la finca seca se convierte en un aviso simulado en un móvil.
5. **Cómo funciona y cierre:** una demostración enseña cómo Tilth mide, compara y avisa.

El navegador controla el desplazamiento. Si detecta que se ha activado el movimiento reducido, que la conexión es muy lenta o que las animaciones tardan en cargar, Tilth muestra la versión ligera con el mismo contenido y los enlaces de navegación.

### Ejecutarla en local

Abre la portada desde un servidor local para que el navegador pueda servir el vídeo y el resto de recursos.

```bash
cd landing
python3 -m http.server 8080
# abrir http://localhost:8080  (el 8000 lo usa la API)
```

### Dependencias (por CDN)

- [GSAP 3.12 + ScrollTrigger](https://gsap.com/) para las animaciones de scroll
- [three.js r128](https://threejs.org/) para la maqueta 3D (todo el modelado está hecho en código, sin modelos externos)
- Google Fonts: Inter (titulares, cifras y texto; en cursiva fina para lo que "piensa" el suelo) y JetBrains Mono (botones, etiquetas y datos)

### Ajustes rápidos (en `index.html`)

| Qué | Dónde |
|---|---|
| Duración de la secuencia del aviso en el móvil | `AVISO_S` (segundos) y su disparo en `pnS` |
| Largo de la sección de la finca | `.p3d` (CSS, `600vh`) |
| Recorrido extra de "El nombre" | `--hold` (CSS, `120vh`) |
| Ritmo de la hoja de tierras | `STEPS` |
| Fincas de la maqueta (posición y tamaño) | `FINCAS` |
| Lecturas de cada parcela (panel y mapa de humedad) | `LECTURAS` |
| Frase que "piensa" cada parcela | `DICE` |
| Texto de las notificaciones del iPhone | HTML de `#aviso` y `#vuelo` |

### Recursos de terceros

- `landing/media/iphone.png`: marco del iPhone 17 Pro de [Apple Design Resources](https://developer.apple.com/design/resources/) (*Product Bezels*), usado para mostrar la app según los términos de Apple.
- Iconos de estado y de la pantalla de bloqueo: [Tabler Icons](https://tabler.io/icons) (MIT).
- Estilo visual inspirado en [INVERSA](https://inversa.com), a partir de su ficha en [Refero Styles](https://styles.refero.design/style/8a6dc9c8-7892-4eab-baaa-3c342d5671f2). No se usa ningún recurso suyo.

## Marca

La guía completa para el frontend está en [`marca/DESIGN.md`](marca/DESIGN.md), y en visual en `marca/ficha-diseno.html`. Los valores están listos para usar en `marca/tokens.css`, `marca/tokens.py` (Reflex) y `marca/tokens.json`.

| Token | Color | Uso |
|---|---|---|
| Noche | `#13140e` | Fondo principal (negro con un toque oliva) |
| Cal | `#f4f3e8` | Fondo claro, tarjetas de sensor y globos |
| Bruma | `#f4f3e8` | Texto sobre fondo oscuro |
| Acción | `#f4f3e8` | Botón principal (crema; sobre cal se invierte) |
| Verde | `#6cc24a` | Hoja del logo: el único color de marca |
| Río | `#4fa3c7` | Agua en los datos (encharcado, balsa, acequias) |
| Seco | `#e5734a` | Alertas |

Tipografías: **Inter** (titulares en peso 400, cifras y texto; el logotipo es Inter Display Medium) y **JetBrains Mono** (botones, etiquetas y datos). Todo plano, sin sombras y con esquinas de 3,6px.

## Backend y aplicación web (Reflex + API)

La aplicación web usa Python y [Reflex](https://reflex.dev). La API REST de FastAPI se ejecuta dentro de Reflex. Base de datos SQLite (cambiable a PostgreSQL/MySQL/MariaDB).

### Instalación

Requisitos: Python 3.11 o superior. Reflex descarga Node/Bun la primera vez que arranca.

```bash
git clone https://github.com/Manolo1709/AgroTech-LosMinions.git
cd AgroTech-LosMinions
python -m venv .venv
# Linux/macOS:  source .venv/bin/activate
# Windows:      .venv\Scripts\activate
pip install -r requirements.txt
python -m backend.seed --history   # crea la BD con datos de ejemplo (6 parcelas, 18 sensores)
# Para probar con una base nueva, define AGRO_DATABASE_URL antes de cargar la demo.
```

### Ejecución

Para usar las cuentas y el simulador de ejemplo, configura `AGRO_ENV=development` y `AGRO_PUBLIC_READ=1` en una instancia aislada con datos ficticios. Para Android y un servidor con datos reales, consulta la sección [Tilth para Android](#tilth-para-android).

![Tablero de Tilth en el ordenador](docs/capturas/tablero-escritorio.png)

```bash
reflex run
```

- Web: http://localhost:3000. Tablero de parcelas con una tarjeta por sensor (valor, estado, tendencia de 6 h), avisos abiertos y filtro por parcela. Se actualiza solo cada 5 s. Para marcar avisos como vistos hay que entrar (`tecnico` / `tecnico123`).
- API: http://localhost:8000/api/...
- Documentación interactiva de la API (Swagger): http://localhost:8000/docs

En otra terminal, el simulador de sensores (envía una lectura de cada sensor cada 5 s):

```bash
python -m simulator.simulate                # --interval 2 --spike 0.1 para ver más alertas
```

La ingesta sincroniza cada 15 minutos el dashboard de Tilth (requiere
`TILTH_API_KEY`) y consulta Open-Meteo e IFAPA RIA según la cadencia de cada
fuente. Ejecútala una vez con `python -m backend.weather.ingestion`; en
producción configura `AGRO_WEATHER_INGEST_ENABLED=1`, `TILTH_API_URL` y
`TILTH_API_KEY`. Guarda respuestas brutas y observaciones normalizadas;
detalles en [docs/INGESTA_METEOROLOGICA.md](docs/INGESTA_METEOROLOGICA.md).

Solo la API, sin la interfaz: `uvicorn backend.main:app --reload --port 8000`.

Tests: `pytest`

#### Usuarios de ejemplo

| Usuario   | Contraseña   | Rol     |
|-----------|--------------|---------|
| admin     | admin123     | admin   |
| tecnico   | tecnico123   | tecnico |
| simulador | simulador123 | simulator |

#### Configuración (variables de entorno)

| Variable            | Por defecto                 | Para qué |
|---------------------|-----------------------------|----------|
| `AGRO_DATABASE_URL` | `sqlite:///agrotech.db`     | Base de datos (p. ej. `postgresql+psycopg://user:pass@host/agrotech`) |
| `AGRO_ENV`          | `production` en Docker, `development` fuera de Docker | Activa las restricciones de producción |
| `AGRO_SECRET_KEY`   | aleatoria por proceso en desarrollo | En producción es obligatoria. Genera una nueva con `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `AGRO_CORS_ORIGINS` | vacío                       | Orígenes web explícitos si el frontend usa un dominio distinto |
| `AGRO_TOKEN_MINUTES`| `720`                       | Duración del token |
| `AGRO_PUBLIC_READ`  | `0`                         | Usa `1` solo en una demo con datos ficticios |
| `AGRO_STALE_MINUTES`| `30`                        | Minutos sin lecturas para dar un sensor por caído |
| `AGRO_REGISTRO` | `1` | Permite crear cuenta desde la página de entrada (`0` lo desactiva). |
| `AGRO_REGISTRO_MAX` | `500` | Máximo de usuarios que se pueden registrar solos. |

### API

Las fechas van en ISO 8601 UTC (`2026-11-19T12:00:00Z`). En una instalación privada,
las rutas de parcelas, lecturas y alertas exigen `Authorization: Bearer <token>`
y aplican los permisos de la cuenta. Los ejemplos siguientes usan el modo de demostración.

#### Explotaciones y permisos

En **Organización** (`/organizacion`), cualquier cuenta personal puede crear una explotación
y administrarla. Los accesos se conceden sobre una explotación, un grupo o una parcela. Cuando
varios accesos cubren la misma parcela, se aplica el rol más alto. El admin de plataforma
conserva acceso a todas las explotaciones.

- **Lector** consulta los datos. **Revisor** también puede marcar avisos como vistos.
- **Editor** también puede registrar lecturas, apuntar en el diario y gestionar riegos.
- **Admin** también puede editar la parcela, gestionar sus sensores y umbrales, y conceder o retirar accesos de su ámbito.
  Crear y borrar parcelas y decidir la composición de los grupos requiere administrar su explotación.

Las invitaciones se vinculan al correo de Google de la cuenta. Si ya existe, el acceso se concede
al momento. Si aún no existe, la invitación se aplica al registrarse con ese correo verificado.
Con SMTP configurado se envía un enlace de entrada. En una instalación con otro dominio, configura
`AGRO_INVITE_LOGIN_URL` con su página de inicio de sesión.

Las carpetas de **Mis carpetas** son privadas y se pueden anidar. Cada parcela puede estar en
una carpeta por persona. Al perder el último acceso a una parcela, se retira de la carpeta.

Al arrancar, SQLite coloca las parcelas antiguas en **Explotación por defecto**,
añade a los admins de plataforma como administradores de esa explotación y convierte los accesos
de parcela en admin si tenían algún flag, editor para técnicos sin flags y lector para agricultores
sin flags. Si la base antigua carece de admin, crea primero esa cuenta con
`python -m backend.create_admin <usuario>`. Con `AGRO_PUBLIC_READ=1`, las consultas anónimas
de demo quedan limitadas a la explotación por defecto. La integración con clave M2M y el
canal global de Telegram también usan esa explotación.

Para clientes de la API, `GET /api/organization` devuelve las explotaciones, los grupos, las
parcelas visibles y los roles efectivos. `/api/access/{scope}/{id}` gestiona accesos directos,
con `scope` igual a `holding`, `group` o `parcel`. `/api/folders` gestiona la jerarquía personal
y `PUT /api/folder-parcels/{id}` mueve una parcela con `{"folder_id": 3}` o la devuelve a la raíz
con `{"folder_id": null}`.

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/auth/login` | Obtener token |
| GET | `/api/parcels` | Listar parcelas visibles con su explotación (`holding_id`) y rol efectivo (`role`) |
| GET | `/api/parcels/{id}/sensors` | Sensores de una parcela |
| POST | `/api/sensors/{sensor_id}/data` | Enviar una lectura como editor de la parcela, dispositivo vinculado o simulador de demo |
| GET | `/api/sensors/{sensor_id}/data?from=&to=&limit=` | Histórico (más reciente primero) |
| GET | `/api/parcels/{id}/series?from=&to=&points=&sensors=&weather=` | Todos los sensores de la parcela (y el tiempo exterior por horas) en una llamada, para una gráfica con zoom: el tramo se afina al acercar el rango. `to` puede ser futuro (previsión) |
| GET | `/api/parcels/{id}/weather?days=7` | Previsión diaria de Open-Meteo en la posición de la parcela |
| GET | `/api/parcels/{id}/irrigation` | Recomendación de riego (Open-Meteo + kc del cultivo + humedad del suelo): `decision` (`regar`, `esperar_lluvia`, `no_regar`, `sin_ubicacion`), `mm`, `litros_total`... |
| GET | `/api/parcels/{id}/gemelo` | Gemelo digital: relieve real (MDT del IGN), contorno, sensores y copas de los árboles detectadas en la foto aérea, en metros locales |
| GET | `/api/parcels/{id}/gemelo/ortofoto` | Foto aérea (PNOA) de la zona del gemelo, en JPEG |
| PUT | `/api/parcels/{id}/gemelo/sensores/{sensor_id}` | Coloca un sensor dentro de la finca (`x`, `z` en metros desde el centro). Solo admin |
| GET/POST | `/api/parcels/{id}/irrigations` | Consultar riegos programados o, con rol editor, programar uno (`start`, `mm`, `note`) |
| GET | `/api/parcels/{id}/irrigations/due` | Para la válvula: los riegos pendientes que ya tocan (`due: true`) |
| POST | `/api/irrigations/{id}/done` | La válvula avisa de que ha regado (`{"mm": 7.5}` opcional); queda apuntado en el diario |
| DELETE | `/api/irrigations/{id}` | Cancela un riego pendiente |
| POST | `/api/parcels` | Crea una parcela en una explotación que administras (`holding_id`, `name` y los datos opcionales de la parcela) |
| PATCH | `/api/parcels/{id}` | Cambia los campos enviados si la cuenta tiene permiso de edición |
| DELETE | `/api/parcels/{id}` | El admin de la explotación borra la parcela. Devuelve 409 si aún tiene sensores |
| POST | `/api/sensors` | **Admin.** Crea un sensor (`id`, `parcel_id`, `type`, `unit`, umbrales y rango bueno) |
| PATCH | `/api/sensors/{id}` | **Admin.** Cambia datos o umbrales; `null` quita un umbral |
| DELETE | `/api/sensors/{id}` | **Admin.** Borra el sensor con sus lecturas y avisos |
| GET | `/api/sensors/{sensor_id}/stats?interval=hour&from=&to=` | Media, mínimo y máximo por hora o por día (por defecto 48 h o 30 días); máximo 31 o 366 días |
| GET | `/api/sensors/{sensor_id}/trend?hours=6` | Tarjeta de sensor: 12 puntos de las últimas horas, cambio, frase de tendencia y rango bueno |
| GET | `/api/dashboard` | Resumen: último valor, estado (`ok`, `vigilar`, `alerta`) y tendencia de cada sensor, y alertas abiertas |
| GET | `/api/alerts?acknowledged=false` | Listar alertas |
| POST | `/api/alerts/{id}/ack` | Marca el aviso como visto para la cuenta actual |
| WS | `/ws/parcels/{id}` | Lecturas y alertas de una parcela en tiempo real |
| GET | `/api/health` | Comprobar que el servidor está vivo |

#### Ejemplos con curl

```bash
# 1. Login
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "tecnico", "password": "tecnico123"}'
# {"access_token":"eyJhbGciOi...","token_type":"bearer","role":"tecnico"}

TOKEN=eyJhbGciOi...   # el access_token de arriba

# 2. Parcelas y sensores
curl http://localhost:8000/api/parcels
# [{"id":1,"name":"Olivar","location":"Costa Tropical (Granada)","area_ha":3.1,"sensor_count":3}, ...]
curl http://localhost:8000/api/parcels/1/sensors
# [{"id":"t001","parcel_id":1,"type":"temperatura","unit":"ºC","threshold_low":5.0,"threshold_high":35.0,"range_low":16.0,"range_high":28.0, ...}, ...]

# 3. Enviar una lectura (timestamp y raw son opcionales)
curl -X POST http://localhost:8000/api/sensors/t001/data \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"value": 23.7, "timestamp": "2026-11-19T12:34:56Z", "raw": {"battery": 87}}'
# {"data":{"sensor_id":"t001","timestamp":"2026-11-19T12:34:56Z","type":"temperatura","value":23.7,"unit":"ºC"},"alert":null}

# Si el valor sale del umbral, la respuesta trae la alerta creada:
# "alert":{"id":1,"sensor_id":"t001","parcel_id":1,"type":"HIGH","title":"Temperatura alta","message":"Olivar · Temperatura a 40 ºC.", ...}

# 4. Histórico con filtros
curl "http://localhost:8000/api/sensors/t001/data?from=2026-11-19T00:00:00Z&to=2026-11-19T23:59:59Z&limit=50"
# [{"sensor_id":"t001","timestamp":"2026-11-19T12:34:56Z","type":"temperatura","value":23.7,"unit":"ºC"}, ...]

# 5. Datos de la tarjeta de sensor (gráfica de 6 h, tendencia y rango bueno)
curl "http://localhost:8000/api/sensors/hs006/trend?hours=6"

# Media, mínimo y máximo por hora (últimas 48 h) o por día
curl "http://localhost:8000/api/sensors/hs006/stats?interval=hour"
# {"sensor_id":"hs006","type":"humedad_suelo","unit":"%","hours":6,"points":[{"timestamp":"...","value":25.1}, ...],
#  "delta":-7,"direction":"baja","text":"Baja 7 puntos en las últimas 6 horas","range_low":30.0,"range_high":60.0,"state":"alerta"}

# 6. Resumen para el panel
curl http://localhost:8000/api/dashboard

# 7. Reconocer una alerta
curl -X POST http://localhost:8000/api/alerts/1/ack -H "Authorization: Bearer $TOKEN"
```

#### Estados de un sensor

Cada sensor tiene dos pares de límites:

- **Rango bueno ("tempero")**, `range_low` y `range_high`. Dentro de él, el estado es `ok`.
- **Umbrales de alerta**, `threshold_low` y `threshold_high`, más amplios. Fuera de ellos el estado es `alerta` y se crea una alerta `LOW` o `HIGH`.
- Entre los dos, el estado es `vigilar` y no hay alerta.

Ejemplo, humedad del suelo: rango bueno 30–60 %, alerta por debajo de 20 % o por encima de 70 %. Al valor 25 % le corresponde `vigilar`.

#### Avisos

Cada alerta trae un título corto (`title`, p. ej. "Riego recomendado" o "Suelo encharcado") y un texto (`message`) con el formato *parcela · medida y valor · tendencia*: `Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h.`

#### Tiempo real (WebSocket)

El ejemplo del navegador funciona en modo demo. En una instalación privada, el cliente WebSocket debe enviar el token Bearer en la cabecera `Authorization`.

```js
const ws = new WebSocket("ws://localhost:8000/ws/parcels/1");
ws.onmessage = (e) => console.log(JSON.parse(e.data));
// {"event":"hello","parcel_id":1}
// {"event":"data","data":{"sensor_id":"t001",...},"alert":null}
```

#### Desde Python

```python
import httpx

api = httpx.Client(base_url="http://localhost:8000")
token = api.post("/api/auth/login", json={"username": "tecnico", "password": "tecnico123"}).json()["access_token"]
api.headers["Authorization"] = f"Bearer {token}"
api.post("/api/sensors/hs001/data", json={"value": 31.5})
print(api.get("/api/sensors/hs001/data", params={"limit": 5}).json())
```

## Cómo trabajamos con git

- `main` siempre funciona. Nadie sube directamente a `main`.
- Una rama por funcionalidad: `feature/<algo>`, `fix/<algo>`, `docs/<algo>`.
- Cada rama entra por Pull Request, con al menos una revisión de otro miembro y los tests en verde.
- Mensajes de commit en presente y descriptivos: `Añade filtro por fechas al histórico`.

Más detalle en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md), el plan en
[docs/PLAN_BACKEND.md](docs/PLAN_BACKEND.md) y la evolución en [docs/EVOLUCION.md](docs/EVOLUCION.md).

## Tilth para Android

Consulta desde el móvil tus parcelas, las lecturas de los sensores, los avisos y la agenda de riego. Entra con tu cuenta de Tilth o explora la demo sin conexión con datos ficticios. Requiere **Android 8.0 o posterior**.

[Descargar Tilth 1.1](https://raw.githubusercontent.com/Manolo1709/AgroTech-LosMinions/aplicacion/android/entrega/Tilth-1.1.apk) · [Guía de instalación y uso](https://github.com/Manolo1709/AgroTech-LosMinions/blob/aplicacion/android/README.md)

## Licencia

Código abierto bajo la [GNU General Public License v3.0](LICENSE).
