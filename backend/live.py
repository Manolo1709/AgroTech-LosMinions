# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Difusión en tiempo real por WebSocket (/ws/parcels/{id}).

Guarda en memoria qué clientes escuchan cada parcela. Vale para un solo
proceso del servidor, que es lo que necesita la demo.
"""

from collections import defaultdict

from fastapi import WebSocket


class ParcelBroadcaster:
    def __init__(self) -> None:
        self._clients: dict[int, set[WebSocket]] = defaultdict(set)

    def add(self, parcel_id: int, ws: WebSocket) -> None:
        self._clients[parcel_id].add(ws)

    def remove(self, parcel_id: int, ws: WebSocket) -> None:
        self._clients[parcel_id].discard(ws)

    def count(self, parcel_id: int) -> int:
        return len(self._clients[parcel_id])

    async def publish(self, parcel_id: int, message: dict) -> None:
        dead = []
        for ws in list(self._clients[parcel_id]):
            try:
                await ws.send_json(message)
            except Exception:  # cliente desconectado a medias
                dead.append(ws)
        for ws in dead:
            self.remove(parcel_id, ws)


broadcaster = ParcelBroadcaster()
