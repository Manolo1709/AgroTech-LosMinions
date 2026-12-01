# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración leída de variables de entorno (con valores por defecto para desarrollo)."""

import os

# Motor de base de datos. Por defecto SQLite en un fichero local.
# Para PostgreSQL/MySQL basta con cambiar la URL, p. ej.:
#   postgresql+psycopg://usuario:clave@localhost/agrotech
DATABASE_URL = os.getenv("AGRO_DATABASE_URL", "sqlite:///agrotech.db")

# Clave para firmar los tokens JWT. En producción hay que cambiarla.
SECRET_KEY = os.getenv("AGRO_SECRET_KEY", "cambia-esta-clave-en-produccion-por-una-larga")
TOKEN_MINUTES = int(os.getenv("AGRO_TOKEN_MINUTES", "720"))

# Si es "1", las rutas GET no exigen token (útil para la demo y el frontend).
PUBLIC_READ = os.getenv("AGRO_PUBLIC_READ", "1") == "1"

# Minutos sin lecturas a partir de los cuales un sensor se considera caído.
STALE_MINUTES = int(os.getenv("AGRO_STALE_MINUTES", "30"))

# Carpeta donde se guardan las fotos de las fincas (en Docker, dentro del volumen de datos).
FOTOS_DIR = os.getenv("AGRO_FOTOS_DIR", "fotos")
FOTO_MAX_BYTES = 5 * 1024 * 1024

# Copias de seguridad de la base de datos (solo SQLite): carpeta, cuántas se guardan y cada cuántas horas se hace una sola.
BACKUP_DIR = os.getenv("AGRO_BACKUP_DIR", "copias")
BACKUP_KEEP = int(os.getenv("AGRO_BACKUP_KEEP", "14"))
BACKUP_HOURS = float(os.getenv("AGRO_BACKUP_HOURS", "24"))

# Avisos por Telegram (opcional): se activan si están las dos variables. El token lo da @BotFather y
# el chat es el de la persona o el grupo que recibirá los avisos.
TELEGRAM_TOKEN = os.getenv("AGRO_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT = os.getenv("AGRO_TELEGRAM_CHAT", "")

# Avisos por correo (opcional): con AGRO_SMTP_HOST, cada usuario puede activarlos en la página de Avisos.
# AGRO_SMTP_SEGURIDAD: "starttls" (puerto 587), "ssl" (puerto 465) o "ninguna".
SMTP_HOST = os.getenv("AGRO_SMTP_HOST", "")
SMTP_PORT = int(os.getenv("AGRO_SMTP_PORT", "587"))
SMTP_USER = os.getenv("AGRO_SMTP_USER", "")
SMTP_PASSWORD = os.getenv("AGRO_SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("AGRO_SMTP_FROM", "") or SMTP_USER
SMTP_SEGURIDAD = os.getenv("AGRO_SMTP_SEGURIDAD", "starttls")

# "Continuar con Google": ID de cliente de Google Cloud (tipo "Aplicación web"). Sin él, el botón no aparece.
GOOGLE_CLIENT_ID = os.getenv("AGRO_GOOGLE_CLIENT_ID", "")
