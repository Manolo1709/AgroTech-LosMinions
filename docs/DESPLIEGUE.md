# Despliegue con Docker

La app (web Reflex + API FastAPI) sale en **un solo contenedor y un solo puerto (3000)**.
Los datos (SQLite) viven en el volumen `agro-data`.

## 1. En cualquier servidor con Docker

```bash
git clone https://github.com/Manolo1709/AgroTech-LosMinions.git
cd AgroTech-LosMinions
cp .env.example .env
```

Edita `.env`:

- `AGRO_SECRET_KEY`: cadena larga y aleatoria (`openssl rand -hex 32`).
- `REFLEX_API_URL`: la URL pública con la que se abrirá la app, sin barra final
  (por ejemplo `https://tilth.midominio.com` o `http://IP_DEL_SERVIDOR:3000`).
  **Si está mal, la página carga pero no se actualiza ni deja entrar.**

```bash
docker compose up -d --build
```

Abre `REFLEX_API_URL`. Para un servidor privado, crea la primera cuenta:
`docker compose exec app python -m backend.create_admin nombre`.
El administrador puede asignar las parcelas existentes desde la APK.
Si cambias `REFLEX_API_URL`, vuelve a ejecutar con `--build`.

## 2. Datos en vivo para la demo

```bash
docker compose --profile demo up -d
```

Activa `AGRO_PUBLIC_READ=1` en la instancia de demostración, con un volumen independiente de los datos reales.
El simulador envía lecturas cada 5 s, con algún pico para ver avisos.
Para historial previo: `docker compose exec app python -m backend.seed --history`.

## 3. HTTPS

Pon delante un proxy que reenvíe **todo** (incluido WebSocket `/_event`) al puerto 3000:
Caddy (`tilth.midominio.com { reverse_proxy localhost:3000 }`), nginx o Cloudflare.
Usa entonces `REFLEX_API_URL=https://tilth.midominio.com`.

## Landing y app en el mismo dominio

Con `AGRO_FRONTEND_PATH=/app` en `.env` la interfaz cuelga de `/app` y la raíz queda libre
para la landing. Un nginx delante reparte: la landing (carpeta `landing/`) en `/` y al
puerto 3000 `/app`, `/_event` (websocket), `/api`, `/ws`, `/_upload`, `/ping` y `/_health`.
`REFLEX_API_URL` sigue siendo la URL del dominio sin `/app`.

## 4. Antes de la entrega

- Cambia las contraseñas de ejemplo (`admin123`, `tecnico123`, `simulador123`) o no expongas el login.
- Usa `AGRO_PUBLIC_READ=0` para datos reales. Consulta [la guía de Android](../android/README.md) para los permisos y avisos.
- Copia de seguridad: `docker compose cp app:/data/agrotech.db .`
- Registro: `docker compose logs -f app`.

## Notas

- Un solo proceso: no escales a varias réplicas (el WebSocket es en memoria y SQLite es un fichero).
- Para varios usuarios a la vez, cambia a PostgreSQL con `AGRO_DATABASE_URL`.
