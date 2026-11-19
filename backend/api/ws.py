# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""WebSocket /ws/parcels/{id}: envía cada lectura nueva de la parcela al momento."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from backend import db
from backend.live import broadcaster
from backend.models import Parcel

router = APIRouter()


@router.websocket("/ws/parcels/{parcel_id}")
async def parcel_stream(ws: WebSocket, parcel_id: int):
    with Session(db.engine) as session:
        exists = session.get(Parcel, parcel_id) is not None
    if not exists:
        await ws.close(code=4404)
        return
    await ws.accept()
    broadcaster.add(parcel_id, ws)
    await ws.send_json({"event": "hello", "parcel_id": parcel_id})
    try:
        while True:
            # El cliente no necesita enviar nada; esto mantiene viva la conexión.
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        broadcaster.remove(parcel_id, ws)
