"""Preferencias personales para los avisos por correo."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlmodel import Session

from backend import alert_email, limite
from backend.access import PERSONAL_ROLES
from backend.api.deps import current_user
from backend.db import get_session
from backend.models import User, utcnow
from backend.schemas import ApiInput

router = APIRouter(prefix="/api/me/correo", tags=["correo"])


class EmailSettings(ApiInput):
    email: str = Field("", max_length=120)
    avisos_email: bool = False


@router.get("")
def get_settings(user: User = Depends(current_user)):
    return dict(email=user.email, avisos_email=user.avisos_email,
                servidor_configurado=alert_email.configured(), parcel_scoped=True)


@router.put("")
def save(body: EmailSettings, user: User = Depends(current_user), session: Session = Depends(get_session)):
    address = body.email.strip()
    if (address or body.avisos_email) and not alert_email.valid_address(address):
        raise HTTPException(422, "Escribe un correo válido")
    if body.avisos_email and (address != user.email or not user.avisos_email or user.email_enabled_at is None):
        user.email_enabled_at = utcnow()
    if not body.avisos_email:
        user.email_enabled_at = None
    user.email, user.avisos_email = address, body.avisos_email
    session.add(user)
    session.commit()
    return get_settings(user)


@router.post("/prueba")
def test_email(user: User = Depends(current_user)):
    if user.role not in PERSONAL_ROLES:
        raise HTTPException(403, "Usa una cuenta personal de Tilth")
    if not alert_email.configured() or not alert_email.valid_address(user.email):
        raise HTTPException(409, "Guarda una dirección y comprueba la configuración del servidor")
    if seconds := limite.reservar_envio_correo("prueba", user.id, user.email):
        raise HTTPException(429, "Espera antes de enviar otra prueba", {"Retry-After": str(seconds)})
    try:
        alert_email.send(user.email, "Tilth · Correo de prueba", "Tu dirección está preparada para recibir avisos.")
    except Exception as error:
        raise HTTPException(502, "No se pudo enviar el correo de prueba") from error
    return {"enviado": True}
