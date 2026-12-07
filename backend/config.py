# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración leída de variables de entorno (con valores por defecto para desarrollo)."""

import os
from secrets import token_urlsafe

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

# Carpeta donde se guardan las fotos de las fincas (en Docker, dentro del volumen de datos).
FOTOS_DIR = os.getenv("AGRO_FOTOS_DIR", "fotos")
FOTO_MAX_BYTES = 5 * 1024 * 1024

# Avisos por Telegram (opcional): se activan si están las dos variables. El token lo da @BotFather y
# el chat es el de la persona o el grupo que recibirá los avisos.
TELEGRAM_TOKEN = os.getenv("AGRO_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT = os.getenv("AGRO_TELEGRAM_CHAT", "")

SMTP_HOST = os.getenv("AGRO_SMTP_HOST", "")
SMTP_PORT = int(os.getenv("AGRO_SMTP_PORT", "587"))
SMTP_USER = os.getenv("AGRO_SMTP_USER", "")
SMTP_PASSWORD = os.getenv("AGRO_SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("AGRO_SMTP_FROM", "") or SMTP_USER
SMTP_SEGURIDAD = os.getenv("AGRO_SMTP_SEGURIDAD", "starttls")
GEMELO_DIR = os.getenv("AGRO_GEMELO_DIR", "gemelo-cache")
