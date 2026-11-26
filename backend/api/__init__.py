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
from fastapi.middleware.cors import CORSMiddleware

from backend.api import gestion, mobile, routes, ws
from backend.db import init_db
from backend.notifications import worker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_api() -> FastAPI:
    app = FastAPI(
        title="AgroTech API",
        description="Monitorización de sensores de parcelas agrícolas. Licencia GPL-3.0-or-later.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    app.include_router(routes.router)
    app.include_router(gestion.router)
    app.include_router(mobile.router)
    app.include_router(ws.router)
    return app
