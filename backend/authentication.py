"""Comprobacion de credenciales para la API y Reflex."""

import re
from secrets import token_urlsafe

from sqlmodel import Session, select

from backend import config, limite
from backend.models import User
from backend.security import hash_password, verify_password

USERNAME_PATTERN = r"[a-z0-9_.-]{3,64}"
_DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(24))


def valid_username(value: str) -> bool:
    return re.fullmatch(USERNAME_PATTERN, value) is not None


def new_password_problem(password: str) -> str | None:
    if len(password) < 10 or len(password.encode()) > 72:
        return "Usa al menos 10 caracteres y hasta 72 bytes"
    if any(password == known for _, known, _ in config.DEMO_ACCOUNTS):
        return "Elige una contraseña distinta de las de demostración"
    return None


def authenticate(session: Session, username: str, password: str, ip: str) -> tuple[User | None, int]:
    name = username.strip()
    normalized = name.lower()
    account_key = f"account:{normalized}" if len(normalized) <= 80 and normalized else "account:invalid"
    waiting = max(limite.espera(ip), limite.espera(account_key, limite.MAX_FALLOS_CUENTA))
    if waiting:
        return None, waiting
    valid_length = bool(name) and len(name) <= 80
    user = session.exec(select(User).where(User.username == name)).first() if valid_length else None
    if user is None and valid_length and name != normalized:
        user = session.exec(select(User).where(User.username == normalized)).first()
    within_limit = bool(password) and len(password.encode()) <= 72
    matches = verify_password(password if within_limit else "", user.password_hash if user else _DUMMY_PASSWORD_HASH)
    demo_password = any(normalized == sample and password == known for sample, known, _ in config.DEMO_ACCOUNTS)
    if user is None or not within_limit or not matches or (config.PRODUCTION and demo_password):
        limite.anotar_fallo(ip)
        limite.anotar_fallo(account_key)
        return None, 0
    limite.anotar_acierto(ip)
    limite.anotar_acierto(account_key)
    return user, 0
