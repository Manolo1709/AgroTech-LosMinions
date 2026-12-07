# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Contraseñas (bcrypt) y tokens JWT."""

from datetime import datetime, timedelta, timezone
from hmac import compare_digest, digest
import re
from secrets import token_hex

import bcrypt
import jwt

from backend import config
from backend.models import User

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def _session_stamp(user: User) -> str:
    data = f"{user.id}:{user.username}:{user.role}:{user.session_version or ''}:{user.password_hash}".encode()
    return digest(config.SECRET_KEY.encode(), data, "sha256").hex()


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=config.TOKEN_MINUTES)
    return jwt.encode({"sub": user.username, "role": user.role, "exp": exp, "jti": token_hex(24),
                       "iss": "tilth", "session": _session_stamp(user)}, config.SECRET_KEY, ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[ALGORITHM], issuer="tilth",
                             options={"require": ["sub", "exp", "iss", "session", "jti"]})
        stamp = payload["session"]
        if not re.fullmatch(r"[a-f0-9]{48}", payload["jti"]):
            return None
        return payload if isinstance(stamp, str) and re.fullmatch(r"[a-f0-9]{64}", stamp) else None
    except jwt.PyJWTError:
        return None


def session_matches(user: User, payload: dict) -> bool:
    return compare_digest(_session_stamp(user).encode(), payload["session"].encode())
