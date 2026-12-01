"""Limites de entrada y politica de cache para el transporte de la API."""

import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from backend import config

_PHOTO = re.compile(r"/api/parcels/[0-9]+/photo")
_JSON_LIMIT = 256 * 1024


class ApiTransport:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        prefix = scope.get("root_path", "")
        if prefix and path.startswith(prefix + "/"):
            path = path[len(prefix):]
        if scope["type"] != "http" or not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return

        async def private_send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "private, no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        method = scope["method"]
        if method not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, private_send)
            return

        limit = _JSON_LIMIT
        if _PHOTO.fullmatch(path.rstrip("/")):
            limit = config.FOTO_MAX_BYTES if method == "POST" else 2 * 1024 * 1024

        async def too_large():
            response = JSONResponse({"detail": "La peticion supera el tamaño permitido"}, status_code=413)
            await response(scope, receive, private_send)

        declared = Headers(scope=scope).get("content-length", "")
        if declared.isascii() and declared.isdecimal() and (len(declared) > 10 or int(declared) > limit):
            await too_large()
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > limit:
                await too_large()
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, private_send)
