# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto de entrada para arrancar solo la API: uvicorn backend.main:app --reload"""

from backend.api import create_api

app = create_api()
