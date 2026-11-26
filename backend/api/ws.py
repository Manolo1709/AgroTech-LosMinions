# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""WebSocket /ws/parcels/{id}: envía cada lectura nueva de la parcela al momento."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from backend import config, db
from backend.access import token_user, visible_parcels
from backend.live import broadcaster
from backend.models import Parcel

router = APIRouter()


def can_stream(ws: WebSocket, parcel_id: int) -> bool:
    scheme, _, token = ws.headers.get("authorization", "").partition(" ")
    with Session(db.engine) as session:
        user = token_user(session, token) if scheme.lower() == "bearer" else None
        return parcel_id in visible_parcels(session, user, demo=config.PUBLIC_READ and not scheme)


@router.websocket("/ws/parcels/{parcel_id}")
async def parcel_stream(ws: WebSocket, parcel_id: int):
    with Session(db.engine) as session:
        exists = session.get(Parcel, parcel_id) is not None
    if not exists:
        await ws.close(code=4404)
        return
    if not can_stream(ws, parcel_id):
        await ws.close(code=4403)
        return
    await ws.accept()
    broadcaster.add(parcel_id, ws, can_stream)
    await ws.send_json({"event": "hello", "parcel_id": parcel_id})
    try:
        while True:
            # El cliente no necesita enviar nada; esto mantiene viva la conexión.
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        broadcaster.remove(parcel_id, ws)
