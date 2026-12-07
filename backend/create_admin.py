
"""Crea la primera cuenta administradora de una instalación privada."""

import argparse
from getpass import getpass

from sqlmodel import Session, select

from backend import db
from backend.models import User
from backend.organization import migrate_legacy_access
from backend.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    args = parser.parse_args()
    password = getpass("Contraseña: ")
    if len(password) < 10 or len(password.encode()) > 72:
        parser.error("Usa al menos 10 caracteres y hasta 72 bytes")
    if password != getpass("Repite la contraseña: "):
        parser.error("Las contraseñas no coinciden")
    db.init_db()
    with Session(db.engine) as session:
        if session.exec(select(User).where(User.username == args.username)).first():
            parser.error("Ya existe una cuenta con ese nombre")
        session.add(User(username=args.username, password_hash=hash_password(password), role="admin"))
        session.commit()
        migrate_legacy_access(session)


if __name__ == "__main__":
    main()
