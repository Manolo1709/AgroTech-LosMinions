
# Tilth en Android

La APK se conecta a la API de Tilth. El servidor web y la APK comparten cuentas, parcelas y permisos.

## Prueba local

Desde la raíz del proyecto, con las dependencias de Python instaladas:

```powershell
$env:AGRO_PUBLIC_READ = '1'
$env:AGRO_DATABASE_URL = 'sqlite:///tilth-demo.db'
python -m backend.seed --history
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Para ver lecturas nuevas, inicia `python -m simulator.simulate --url http://127.0.0.1:8000` en otra terminal. El usuario `admin` y la clave `admin123` son exclusivos de esta base ficticia. Desde la APK, crea cuentas de prueba y concede acceso a las parcelas que correspondan.

Abre `android/` en Android Studio con JDK 17 o posterior, SDK 36 y herramientas de compilación 36.0.0. Ejecuta `gradlew.bat :app:assembleDebug` en Windows o `./gradlew :app:assembleDebug` en macOS y Linux. Usa `http://10.0.2.2:8000` en el emulador o la IP del PC y el puerto 8000 en un móvil de la misma red.

En la APK de depuración, abre **Ver demo sin conexión → Alertas → Probar notificación** para publicar un aviso local. Pulsa Inicio de Android y toca el aviso en la bandeja. Tilth debe abrir el detalle de la parcela ficticia.

## Servidor real

- Usa una base privada con `AGRO_ENV=production`, `AGRO_PUBLIC_READ=0`, un `AGRO_SECRET_KEY` aleatorio y HTTPS. Crea la primera cuenta con `python -m backend.create_admin nombre`. Si vienes de una instalación con contraseña de ejemplo, puedes cambiarla desde el servidor con `python -m backend.create_admin nombre --reset-password`. Tras actualizar el backend, los usuarios deberán iniciar sesión de nuevo.
- Las APK de depuración aceptan HTTP para pruebas locales con localhost o una IP privada. Distribuye una compilación release firmada, que exige HTTPS.
- La ficha de parcela exporta CSV y PDF. La pantalla de avisos activa el correo cuando el backend indica que comprueba los permisos de cada parcela y tiene SMTP configurado con TLS. El enlace de Google de la APK abre la web de Tilth en el navegador.
- En el diario o la gráfica de una parcela puedes comprobar la respuesta al riego por sensor. La agenda compara dos previsiones para las mismas horas antes de un riego. Las revisiones de campo se guardan cifradas en el móvil y se sincronizan al recuperar la conexión mientras Tilth está abierta. Estas funciones usan los endpoints del backend actualizado.
- «Ver finca en 3D» carga relieve y ortofoto del IGN desde el backend. El visor necesita WebGL 2, incluye una maqueta sin conexión en la demo y permite colocar sensores a los administradores. El código del visor deriva del gemelo web de Tilth, con Three.js y su licencia incluida en los assets.
- Para dar de alta un dispositivo, el administrador llama a `POST /api/device-codes` con `sensor_id`, `sensor_type`, `unit` y `expected_seconds`. Configura el dispositivo con las credenciales devueltas y comparte con el usuario el código de vinculación, en texto o QR. Vinculado el dispositivo, este usa `POST /api/auth/login` para conseguir su token y `POST /api/sensors/{id}/data` para publicar lecturas.
- Para recibir avisos con Tilth cerrada, registra `com.tilth.mobile` en Firebase y coloca la configuración Android en `app/google-services.json`. En el proceso del servidor, configura `GOOGLE_APPLICATION_CREDENTIALS` con la ruta al archivo de credenciales de servicio montado fuera del repositorio. Usa el botón «Activar notificaciones» en un teléfono con servicios de Google Play. Toca el aviso para abrir la parcela si tu cuenta tiene acceso.
- Para la APK final, define `TILTH_KEYSTORE`, `TILTH_STORE_PASSWORD`, `TILTH_KEY_ALIAS` y `TILTH_KEY_PASSWORD` y ejecuta `:app:assembleRelease`. El paquete se genera en `app/build/outputs/apk/release`.


### Acceso con Google en Android

Usa el mismo ID de cliente OAuth web que el servidor anuncia en
`/api/auth/google/config`. En el mismo proyecto de Google Cloud debe existir
un cliente OAuth de Android para `com.tilth.mobile` con el SHA-1 del
certificado de cada firma distribuida (depuracion o lanzamiento).
La cuenta de Google se asigna desde Gestion, en la ficha del usuario.
El registro por Google solo se muestra si el servidor lo tiene habilitado.
