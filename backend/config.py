# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración leída de variables de entorno (con valores por defecto para desarrollo)."""

import os
from secrets import token_urlsafe

from dotenv import load_dotenv

load_dotenv()
# Motor de base de datos. Por defecto SQLite en un fichero local.
# Para PostgreSQL/MySQL basta con cambiar la URL, p. ej.:
#   postgresql+psycopg://usuario:clave@localhost/agrotech
DATABASE_URL = os.getenv("AGRO_DATABASE_URL", "sqlite:///agrotech.db")

_environment = os.getenv("AGRO_ENV", "development").strip().lower()
if _environment not in {"development", "production"}:
    raise RuntimeError("AGRO_ENV debe ser development o production")
PRODUCTION = _environment == "production"
_configured_secret = os.getenv("AGRO_SECRET_KEY", "").strip()
if PRODUCTION and len(_configured_secret.encode()) < 32:
    raise RuntimeError("Define AGRO_SECRET_KEY con una clave aleatoria de al menos 32 bytes")
if _configured_secret in {"cambia-esto", "cambia-esta-clave-en-produccion-por-una-larga"}:
    raise RuntimeError("Sustituye la clave de firma de ejemplo")
SECRET_KEY = _configured_secret or token_urlsafe(48)
TOKEN_MINUTES = int(os.getenv("AGRO_TOKEN_MINUTES", "720"))
CORS_ORIGINS = [origin.strip() for origin in os.getenv("AGRO_CORS_ORIGINS", "").split(",")
                if origin.strip() and origin.strip() != "*"]

# Habilitar exclusivamente en una instancia de demostración con datos ficticios.
PUBLIC_READ = os.getenv("AGRO_PUBLIC_READ", "0") == "1"
if PRODUCTION and PUBLIC_READ:
    raise RuntimeError("AGRO_PUBLIC_READ no se puede activar en produccion")

DEMO_ACCOUNTS = (
    ("admin", "admin123", "admin"),
    ("tecnico", "tecnico123", "tecnico"),
    ("simulador", "simulador123", "simulator"),
)

# Copias SQLite. Las programadas se activan al definir AGRO_BACKUP_HOURS.
BACKUP_DIR = os.getenv("AGRO_BACKUP_DIR", "./backups")
BACKUP_KEEP = int(os.getenv("AGRO_BACKUP_KEEP", "14"))
BACKUP_HOURS = float(os.getenv("AGRO_BACKUP_HOURS", "0"))
# Minutos sin lecturas a partir de los cuales un sensor se considera caído.
STALE_MINUTES = int(os.getenv("AGRO_STALE_MINUTES", "30"))

# Tilth remoto es la fuente de parcelas, sensores y lecturas para la ingesta.
TILTH_API_URL = os.getenv("TILTH_API_URL", "https://tilth.es/api/dashboard")
TILTH_API_KEY = os.getenv("TILTH_API_KEY", "")
# SHA-256 hexadecimal de la misma clave, configurado en el servidor Tilth.
M2M_API_KEY_SHA256 = os.getenv("AGRO_M2M_API_KEY_SHA256", "").strip().lower()

# Se activa automáticamente cuando hay token, salvo que se fuerce explícitamente.
WEATHER_INGEST_ENABLED = os.getenv(
    "AGRO_WEATHER_INGEST_ENABLED", "1" if TILTH_API_KEY else "0"
) == "1"
WEATHER_INGEST_SECONDS = int(os.getenv("AGRO_WEATHER_INGEST_SECONDS", "900"))

# Carpeta donde se guardan las fotos de las fincas (en Docker, dentro del volumen de datos).
FOTOS_DIR = os.getenv("AGRO_FOTOS_DIR", "fotos")
# Caché en disco de lo que se descarga del IGN para el gemelo digital (foto aérea y relieve).
GEMELO_DIR = os.getenv("AGRO_GEMELO_DIR", "gemelo-cache")
FOTO_MAX_BYTES = 5 * 1024 * 1024

# Avisos por Telegram (opcional): se activan si están las dos variables. El token lo da @BotFather y
# el chat es el de la persona o el grupo que recibirá los avisos.
TELEGRAM_TOKEN = os.getenv("AGRO_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT = os.getenv("AGRO_TELEGRAM_CHAT", "")

# Avisos por correo (opcional): con AGRO_SMTP_HOST, cada usuario puede activarlos en la página de Avisos.
# AGRO_SMTP_SEGURIDAD: "starttls" (puerto 587) o "ssl" (puerto 465).
SMTP_HOST = os.getenv("AGRO_SMTP_HOST", "")
SMTP_PORT = int(os.getenv("AGRO_SMTP_PORT", "587"))
SMTP_USER = os.getenv("AGRO_SMTP_USER", "")
SMTP_PASSWORD = os.getenv("AGRO_SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("AGRO_SMTP_FROM", "") or SMTP_USER
SMTP_SEGURIDAD = os.getenv("AGRO_SMTP_SEGURIDAD", "starttls")
INVITE_LOGIN_URL = os.getenv("AGRO_INVITE_LOGIN_URL", "https://tilth.es/entrar.html")

# "Continuar con Google": ID de cliente de Google Cloud (tipo "Aplicación web"). Sin él, el botón no aparece.
GOOGLE_CLIENT_ID = os.getenv("AGRO_GOOGLE_CLIENT_ID", "")

# Registrarse con Google: cualquiera con cuenta de Google puede crearse un usuario de solo consulta, sin acceso a
# ninguna parcela hasta que el administrador se lo dé. Con "0" solo entran los usuarios dados de alta por el admin.
GOOGLE_REGISTRO = os.getenv("AGRO_GOOGLE_REGISTRO", "0") == "1"
GOOGLE_REGISTRO_MAX = int(os.getenv("AGRO_GOOGLE_REGISTRO_MAX", "500"))  # tope de usuarios en total

# Crear cuenta con nombre, correo y contraseña (pantalla "Crear cuenta"). La cuenta es de agricultor: no ve ninguna
# parcela hasta que se la comparten. Con "0" el registro queda cerrado. Tope de usuarios en total.
REGISTRO = os.getenv("AGRO_REGISTRO", "1") == "1"
REGISTRO_MAX = int(os.getenv("AGRO_REGISTRO_MAX", str(GOOGLE_REGISTRO_MAX)))
