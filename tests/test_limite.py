# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Límite de intentos de inicio de sesión fallidos."""

import pytest

from backend import alert_email, config, limite


def _login(client, clave, ip=None):
    cab = {"X-Real-IP": ip} if ip else {}
    return client.post("/api/auth/login", json={"username": "admin", "password": clave}, headers=cab)


def test_bloquea_tras_cinco_fallos(client):
    for _ in range(limite.MAX_FALLOS):
        assert _login(client, "mal").status_code == 401
    r = _login(client, "mal")
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    # Ni con la contraseña buena mientras dura el bloqueo
    assert _login(client, "admin123").status_code == 429


def test_un_acierto_borra_los_fallos(client):
    for _ in range(limite.MAX_FALLOS - 1):
        _login(client, "mal")
    assert _login(client, "admin123").status_code == 200
    for _ in range(limite.MAX_FALLOS - 1):
        assert _login(client, "mal").status_code == 401


def test_ip_real():
    # Por detrás del proxy (conexión local) se usa la cabecera que pone nginx
    assert limite.ip_real("127.0.0.1", {"x-real-ip": "203.0.113.7"}) == "203.0.113.7"
    # Si alguien llega directo, la cabecera no cuenta: se la podría inventar
    assert limite.ip_real("198.51.100.4", {"x-real-ip": "203.0.113.7"}) == "198.51.100.4"
    assert limite.ip_real("127.0.0.1", {}) == "127.0.0.1"


def test_correo_limita_cuenta_destino_y_ventana(monkeypatch):
    ahora = 1_000.0
    monkeypatch.setattr(limite.time, "monotonic", lambda: ahora)
    assert limite.reservar_envio_correo("prueba", 1, "campo@example.com") == 0
    assert limite.reservar_envio_correo("prueba", 1, "otro@example.com") > 0
    assert limite.reservar_envio_correo("invitacion", 2, " CAMPO@example.com ") == 0
    assert limite.reservar_envio_correo("prueba", 3, "campo@example.com") > 0
    assert limite.reservar_envio_correo("prueba", 3, "otro@example.com") == 0
    ahora += limite.VENTANA + 1
    assert limite.reservar_envio_correo("prueba", 1, "campo@example.com") == 0


def test_correo_respeta_cuota_global_entre_cuentas():
    for user_id in range(40):
        assert limite.reservar_envio_correo("invitacion", user_id, f"cuenta-{user_id}@example.com") == 0
    assert limite.reservar_envio_correo("prueba", 41, "campo@example.com") > 0


def test_smtp_requiere_tls_y_un_unico_destinatario(monkeypatch):
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(config, "SMTP_FROM", "avisos@example.com")

    def no_conectar(*_args, **_kwargs):
        pytest.fail("No debe abrir una conexión SMTP")

    monkeypatch.setattr(alert_email.smtplib, "SMTP", no_conectar)
    monkeypatch.setattr(alert_email.smtplib, "SMTP_SSL", no_conectar)
    monkeypatch.setattr(config, "SMTP_SEGURIDAD", "ninguna")
    with pytest.raises(ValueError, match="TLS"):
        alert_email.send("campo@example.com", "Prueba", "Cuerpo")
    monkeypatch.setattr(config, "SMTP_SEGURIDAD", "starttls")
    with pytest.raises(ValueError, match="destinatario"):
        alert_email.send("campo@example.com, otro@example.com", "Prueba", "Cuerpo")
