
"""Crea la primera cuenta administradora de una instalación privada."""

import argparse
from getpass import getpass

from sqlmodel import Session, select

from backend import db
from backend.authentication import new_password_problem, valid_username
from backend.models import User
from backend.organization import migrate_legacy_access
from backend.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    name = args.username.strip().lower()
    if not valid_username(name):
        parser.error("Usa de 3 a 64 caracteres: letras, numeros, punto, guion o guion bajo")
    password = getpass("Contraseña: ")
    if problem := new_password_problem(password):
        parser.error(problem)
    if password != getpass("Repite la contraseña: "):
        parser.error("Las contraseñas no coinciden")
    db.init_db()
    with Session(db.engine) as session:
        account = session.exec(select(User).where(User.username == name)).first()
        if args.reset_password:
            if account is None or account.role != "admin":
                parser.error("Solo se puede recuperar una cuenta administradora existente")
            account.password_hash = hash_password(password)
        elif account is not None:
            parser.error("Ya existe una cuenta con ese nombre")
        else:
            session.add(User(username=name, password_hash=hash_password(password), role="admin"))
        session.commit()
        migrate_legacy_access(session)


if __name__ == "__main__":
    main()
