# Tilth para Android

Tilth reúne las parcelas, los sensores, los avisos y la agenda de riego en el móvil. La app y la web comparten la misma cuenta y los mismos permisos cuando se conectan al mismo servidor.

## Descargar e instalar

1. Desde el móvil, abre [Tilth-1.1.apk](entrega/Tilth-1.1.apk) en GitHub y pulsa **Descargar**. Si descargas el archivo en el ordenador, pásalo al móvil.
2. En Android, abre el archivo descargado. Si el sistema lo solicita, permite temporalmente que el navegador o el gestor de archivos instale aplicaciones y vuelve al instalador.
3. Pulsa **Instalar** y abre **Tilth**. Requiere **Android 8.0 o posterior**.

El archivo de entrega usa una firma de depuración e incluye la demo. Si Android detecta una instalación de Tilth firmada con otra clave, no podrá actualizarla. Antes de desinstalar esa copia, sincroniza cualquier revisión de campo pendiente.

## Entrar o explorar la demo

- **Iniciar sesión**. Usa el usuario y la contraseña de Tilth. La conexión con [tilth.es](https://tilth.es/) viene configurada y funciona por internet.
- **Crear cuenta**. Si el servidor tiene abierto el registro, puedes usar tu nombre, correo y una contraseña de al menos diez caracteres. Guarda el nombre de usuario que te muestra la app después del alta. Una cuenta nueva empieza sin parcelas compartidas.
- **Google**. Usa **Continuar con Google** con una cuenta vinculada. **Registrarse con Google** se activa cuando el servidor abre esa opción y la firma de la APK está configurada en Google Cloud.
- **Ver demo sin conexión**. Abre datos ficticios sin cuenta. Puedes recorrer Inicio, Alertas, Mapa y Agenda. Los fondos cartográficos en línea dependen de la conexión.

## Usar la app

| Pantalla | Qué puedes hacer |
| --- | --- |
| **Inicio** | Ver las parcelas y localizar las que necesitan atención. Buscar por nombre, cultivo, ubicación, carpeta o grupo. |
| **Alertas** | Consultar avisos y su historial. Ordenarlos por fecha, prioridad o parcela. Desde un aviso con lectura puedes abrir la gráfica del sensor correspondiente. |
| **Mapa** | Buscar una parcela, zona, carpeta o grupo y encuadrar sus fincas. Usar las capas de calles, satélite o humedad y consultar la ubicación de los sensores. |
| **Agenda** | Ver los riegos previstos y los tratamientos de las parcelas. Las cuentas autorizadas pueden programarlos, actualizarlos y registrar que se han realizado. |
| **Ficha de parcela** | Consultar el tiempo, el diario, el agua aplicada, el visor 3D y las lecturas. Cada sensor tiene su botón **Ver gráfica**. También puedes exportar datos e informes. |
| **Cuenta** | Cambiar el nombre visible o la contraseña. Desde este menú puedes entrar en Organización y, con acceso de administrador, en Gestión. |

La cuenta determina qué parcelas puedes ver y qué acciones puedes realizar. Los avisos que guardes para una revisión de campo permiten añadir notas y fotos. Si pierdes cobertura, las revisiones guardadas se sincronizan al recuperarla mientras la app está abierta. El gemelo 3D necesita WebGL 2 y ofrece acceso al mapa 2D como alternativa.

## Compilar o probar con un servidor local

Abre `android/` en Android Studio con JDK 17 o posterior, Android SDK 36 y Build Tools 36.0.0. Desde esa carpeta, ejecuta:

```powershell
.\gradlew.bat :app:assembleDebug :app:lintRelease
```

En macOS o Linux usa `./gradlew`. La compilación de depuración genera `app/build/outputs/apk/debug/app-debug.apk`.

Para una prueba con datos ficticios, ejecuta desde la raíz del repositorio, con las dependencias de Python instaladas:

```powershell
$env:AGRO_DATABASE_URL = 'sqlite:///tilth-demo.db'
python -m backend.seed --history
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

En la APK de depuración, abre **Configurar servidor**. Usa `http://10.0.2.2:8000` desde el emulador de Android o la IP privada del ordenador y el puerto 8000 desde un móvil de la misma red. Usa una cuenta creada en esa base de prueba. En producción, la app se conecta por HTTPS a la API del servidor bajo el prefijo `/api`.

Para comprobar que una notificación abre la parcela correcta, entra en **Ver demo sin conexión → Alertas → Probar notificación**. Concede el permiso si Android lo pide y pulsa el aviso en la bandeja del sistema.

### Configuración opcional de Google, notificaciones y firma

- **Google**. El servidor publica el ID de cliente web en `/api/auth/google/config`. En el mismo proyecto de Google Cloud debe existir un cliente OAuth de Android para `com.tilth.mobile` con el SHA-1 del certificado de la APK que se distribuye.
- **Notificaciones con la app cerrada**. Configura Firebase para `com.tilth.mobile`, coloca `google-services.json` en `android/app/` y configura las credenciales de servicio en el servidor. La APK de esta carpeta se entrega sin esa configuración de Firebase.
- **Firma de lanzamiento**. Si se prepara una distribución con clave propia, configura `TILTH_KEYSTORE`, `TILTH_STORE_PASSWORD`, `TILTH_KEY_ALIAS` y `TILTH_KEY_PASSWORD`, y ejecuta `:app:assembleRelease`. Guarda la clave fuera del repositorio para futuras actualizaciones.
