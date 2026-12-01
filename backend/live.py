# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Difusión en tiempo real por WebSocket (/ws/parcels/{id}).

Guarda en memoria qué clientes escuchan cada parcela. Vale para un solo
proceso del servidor, que es lo que necesita la demo.
"""

from collections import defaultdict
from collections.abc import Callable

from fastapi import WebSocket


class ParcelBroadcaster:
    def __init__(self) -> None:
        self._clients: dict[int, dict[WebSocket, Callable]] = defaultdict(dict)

    def add(self, parcel_id: int, ws: WebSocket, allowed: Callable) -> None:
        self._clients[parcel_id][ws] = allowed

    def remove(self, parcel_id: int, ws: WebSocket) -> None:
        self._clients[parcel_id].pop(ws, None)

    def count(self, parcel_id: int) -> int:
        return len(self._clients[parcel_id])

    async def publish(self, parcel_id: int, message: dict) -> None:
        dead = []
        for ws, allowed in list(self._clients[parcel_id].items()):
            try:
                if allowed(ws, parcel_id):
                    await ws.send_json(message)
                else:
                    dead.append(ws)
                    await ws.close(code=4403)
            except Exception:  # cliente desconectado a medias
                dead.append(ws)
        for ws in dead:
            self.remove(parcel_id, ws)


broadcaster = ParcelBroadcaster()
