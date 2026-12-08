"""Permisos y sesiones en las operaciones de cuenta personal."""

from sqlmodel import Session, select

from backend.models import User


def test_profile_is_private_and_can_only_update_the_active_user(client, auth, engine):
    assert client.get("/api/me").status_code == 401
    assert client.patch("/api/me/profile", json={"display_name": "Otra persona"}).status_code == 401
    assert client.get("/api/me", headers=auth).json() == {"username": "tecnico", "display_name": ""}
    invalid = client.patch("/api/me/profile", headers=auth, json={"display_name": "Ana", "username": "admin"})
    assert invalid.status_code == 422

    response = client.patch("/api/me/profile", headers=auth, json={"display_name": "  Ana Pérez  "})
    assert response.status_code == 200
    assert response.json() == {"username": "tecnico", "display_name": "Ana Pérez"}
    assert client.get("/api/me", headers=auth).json() == response.json()

    with Session(engine) as session:
        other = session.exec(select(User).where(User.username == "admin")).one()
        assert other.display_name == ""


def test_password_change_requires_current_password_and_revokes_sessions(client, auth):
    url = "/api/me/password"
    new_password = "Amapola segura 92"
    assert client.post(url, json={"current_password": "tecnico123", "new_password": new_password}).status_code == 401
    login = client.post("/api/auth/login", json={"username": "tecnico", "password": "tecnico123"})
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.post(url, headers=auth, json={"current_password": "clave incorrecta", "new_password": new_password})
    assert response.status_code == 400
    assert client.get("/api/me", headers=other).status_code == 200

    response = client.post(url, headers=auth, json={"current_password": "tecnico123", "new_password": new_password})
    assert response.status_code == 204
    assert client.get("/api/me", headers=auth).status_code == 401
    assert client.get("/api/me", headers=other).status_code == 401
    assert client.post("/api/auth/login", json={"username": "tecnico", "password": "tecnico123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "tecnico", "password": new_password}).status_code == 200
