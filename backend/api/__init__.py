# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Construye la aplicación FastAPI.

Se puede ejecutar sola (`uvicorn backend.main:app`) o montada dentro de
Reflex con `rx.App(api_transformer=create_api())`.
"""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import config, copias as copias_bd
from backend.weather import ingestion as weather_ingestion
from backend.api.copias import router as backups_router
from backend.api import account, correo, datos, exportar, field_reviews, gestion, google, mobile, organization, registro, routes, twin, usuarios, ws
from backend.api.transport import ApiTransport
from backend.db import init_db
from backend.field_insights import forecast_worker
from backend.notifications import worker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # La ingesta productiva de sensores ahora viene del dashboard autenticado
    # de Tilth; no iniciar en paralelo el generador/poller local de demostración.
    tasks = [asyncio.create_task(worker()), asyncio.create_task(forecast_worker())]
    if config.WEATHER_INGEST_ENABLED:
        tasks.append(asyncio.create_task(weather_ingestion.vigilar(config.WEATHER_INGEST_SECONDS)))
    if config.BACKUP_HOURS > 0:
        tasks.append(asyncio.create_task(copias_bd.vigilar()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


def create_api() -> FastAPI:
    app = FastAPI(
        title="AgroTech API",
        description="Monitorización de sensores de parcelas agrícolas. Licencia GPL-3.0-or-later.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(ApiTransport)
    if config.CORS_ORIGINS:
        app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                           allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                           allow_headers=["Authorization", "Content-Type"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, error):
        details = [
            {"loc": item["loc"] if item["type"] != "extra_forbidden" else item["loc"][:1],
             "msg": item["msg"], "type": item["type"]}
            for item in error.errors()[:20]
        ]
        return JSONResponse({"detail": details}, status_code=422)
    app.include_router(routes.router)
    app.include_router(account.router)
    app.include_router(gestion.router)
    app.include_router(mobile.router)
    app.include_router(organization.router)
    app.include_router(usuarios.router)
    app.include_router(backups_router)
    app.include_router(datos.router)
    app.include_router(exportar.router)
    app.include_router(correo.router)
    app.include_router(field_reviews.router)
    app.include_router(twin.router)
    app.include_router(google.router)
    app.include_router(registro.router)
    app.include_router(ws.router)
    return app
