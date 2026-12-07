# Guion de la demo de Tilth

Duración: unos 8 minutos. Datos de ejemplo: `python -m backend.seed --history` y el simulador
(`docker compose --profile demo up -d`). Usuarios de ejemplo: `admin`, `tecnico` (claves en el README).
En producción, cambiar las contraseñas antes (Gestión → Usuarios).

## 0. Antes de empezar (2 min)
- Abrir https://tilth.es, entrar como `admin`, y comprobar que las 6 parcelas tienen contorno, cultivo,
  suelo y sitio (Gestión). Sin posición no hay tiempo, riego ni mapa.
- Comprobar que el simulador envía datos (el punto verde de «En vivo» de la cabecera se mueve).
- Si se quiere enseñar un aviso: en el simulador, `--spike 0.05` genera valores fuera de rango.

## 1. El tablero (1 min)
1. Tarjetas por parcela con el estado de cada sensor (ok, vigilar, alerta, sin señal).
2. Buscador y sitios (Granada, Jaén, Costa Tropical): filtrar y volver a «Todos».
3. Los avisos: «Marcar como vista» con el técnico; el agricultor solo ve.

## 2. La ficha de una parcela (2 min)
1. Foto de la finca (admin: «Cambiar foto»).
2. Riego recomendado: por qué (ET0, lluvia prevista, kc del cultivo, humedad real).
3. El tiempo de la semana.
4. Gráfica con todos los datos: rangos 6 h / 24 h / 7 d / 30 d / «Con previsión», zoom arrastrando,
   rueda para acercar, ocultar series en la leyenda, lluvia y temperatura exterior sobre la gráfica.
5. Diario: apuntar una nota y un riego de 10 mm; aparecen junto a los avisos de los sensores.

## 3. Mapa (2 min)
1. /mapa: parcelas coloreadas por estado, satélite (con los nombres de pueblos y ciudades) o calles, zoom fluido, filtro por sitio y buscador.
2. Activar «Sensores» (hace falta acercar) y «Humedad»: el suelo seco se ve en tonos marrones.
3. «Colocar sensores» (admin): arrastrar un sensor o colocar uno sin posición.
4. Pinchar una parcela: foto, estado y enlace a su ficha.

## 4. Gemelo digital (1 min)
1. En la ficha, justo bajo la foto: la finca flotando en 3D, con foto aérea y relieve reales del IGN y sus árboles en su sitio.
2. Girar arrastrando, acercar con la rueda; «Finca», «Aérea» y «General» cambian de vista. «Relieve» lo exagera.
3. Pinchar un sensor: valor, estado y cuánto hace que mandó datos. «Tiempo» pone el del día.
4. Admin: «Colocar sensores», pinchar un sensor y luego el sitio del terreno donde está.
5. Aclarar que los datos del IGN son CC BY 4.0 y que la primera carga de una finca tarda unos segundos.

## 5. Administración (1 min)
- Gestión → Usuarios: crear un `agricultor` (solo consulta) y un técnico.
- Gestión → Copias de seguridad: «Hacer copia ahora» y descargarla.
- Avisos por Telegram (opcional): AGRO_TELEGRAM_TOKEN y AGRO_TELEGRAM_CHAT.
- Avisos por correo (opcional): AGRO_SMTP_HOST, AGRO_SMTP_PORT, AGRO_SMTP_USER, AGRO_SMTP_PASSWORD, AGRO_SMTP_FROM y AGRO_SMTP_SEGURIDAD (starttls, ssl o ninguna) en el .env del servidor. Cada usuario activa su correo en la página de Avisos.
- Entrar con Google (opcional): AGRO_GOOGLE_CLIENT_ID (ID de cliente de Google Cloud, aplicación web, con el origen https://tilth.es autorizado). El administrador pone la cuenta de Google de cada usuario en Gestión → Usuarios.

## Si algo falla en directo
- Sin tiempo ni riego: Open-Meteo no responde; la app sigue con los sensores y lo dice.
- Mapa sin fondo: los mosaicos de Esri/OpenStreetMap necesitan internet; cambiar de «Satélite» a «Calles».
- Un sensor «sin señal»: lleva más de 30 min sin enviar (AGRO_STALE_MINUTES); se cierra solo al llegar un dato.
- No se ve algo recién subido: el auto-despliegue tarda 2-4 min tras fusionar en main (`~/tilth-sync.log`).

## Fuera del alcance (para decirlo con claridad)
- Modelo de predicción (machine learning) y app Android: los hace otra parte del equipo.
- Mapa 3D de las fincas: pendiente, según el tiempo que quede.
