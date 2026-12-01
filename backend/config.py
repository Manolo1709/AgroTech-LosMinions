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

# Habilitar exclusivamente en una instancia de demostración con datos ficticios.
PUBLIC_READ = os.getenv("AGRO_PUBLIC_READ", "0") == "1"

# Copias SQLite. Las programadas se activan al definir AGRO_BACKUP_HOURS.
BACKUP_DIR = os.getenv("AGRO_BACKUP_DIR", "./backups")
BACKUP_KEEP = int(os.getenv("AGRO_BACKUP_KEEP", "14"))
BACKUP_HOURS = float(os.getenv("AGRO_BACKUP_HOURS", "0"))
