from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
from threading import Barrier

from fastapi import HTTPException
from sqlalchemy import text
from sqlmodel import Session, select

from backend import config, db, organization
from backend.access import permissions
from backend.api import google
from backend.models import AccessGrant, Holding, Parcel, ParcelAccess, User
from backend.security import create_token


def _headers(user):
    return {"Authorization": f"Bearer {create_token(user)}"}


def _platform(engine):
    with Session(engine) as session:
        return _headers(session.exec(select(User).where(User.username == "admin")).one())


def _account(engine, username, *, email_google="", role="agricultor", email=""):
    with Session(engine) as session:
        user = User(username=username, password_hash="unused", role=role, email_google=email_google, email=email)
        session.add(user)
        session.commit()
        return user.id, _headers(user)


def _post(client, path, headers, body, status=201):
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == status, response.text
    return response.json()


def _holding(client, user, name):
    return _post(client, "/api/holdings", user, {"name": name})["id"]


def _parcel(client, user, holding, name):
    return _post(client, "/api/parcels", user, {"holding_id": holding, "name": name})["id"]


def _grant(client, actor, scope, scope_id, user_id, role):
    response = client.put(f"/api/access/{scope}/{scope_id}/users/{user_id}", headers=actor, json={"role": role})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_roles_se_acumulan_y_se_aplican_en_api_y_tablero(client, engine):
    from agrotech import datos

    _, owner = _account(engine, "duena")
    member_id, member = _account(engine, "socia")
    holding = _holding(client, owner, "Mis olivos")
    one = _parcel(client, owner, holding, "Olivar")
    two = _parcel(client, owner, holding, "Ladera")
    group = _post(client, f"/api/holdings/{holding}/groups", owner, {"name": "Compartidas"})["id"]
    assert client.put(f"/api/groups/{group}/parcels/{one}", headers=owner).status_code == 204
    _post(client, "/api/sensors", owner, {
        "id": "test-olivar", "parcel_id": one, "type": "temperatura", "unit": "C", "threshold_high": 35,
    })
    alert = _post(client, "/api/sensors/test-olivar/data", owner, {"value": 40})["alert"]["id"]
    _grant(client, owner, "holding", holding, member_id, "lector")
    reviewer = _grant(client, owner, "group", group, member_id, "revisor")
    assert client.get(f"/api/parcels/{two}/log", headers=member).status_code == 200
    assert client.post(f"/api/alerts/{alert}/ack", headers=member).status_code == 200
    assert client.post(f"/api/alerts/ack-all?parcel_id={two}", headers=member).status_code == 403
    assert client.post("/api/sensors/test-olivar/data", headers=member, json={"value": 27}).status_code == 403

    editor = _grant(client, owner, "parcel", one, member_id, "editor")
    response = client.get("/api/parcels", headers=member)
    assert {p["id"]: p["role"] for p in response.json()} == {one: "editor", two: "lector"}
    _post(client, f"/api/parcels/{one}/log", member, {"kind": "nota", "text": "Poda"})
    plan = _post(client, f"/api/parcels/{one}/irrigations", member, {
        "start": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(), "mm": 5,
    })
    assert client.delete(f"/api/irrigations/{plan['id']}", headers=member).status_code == 204
    _post(client, "/api/sensors/test-olivar/data", member, {"value": 22})
    assert client.patch(f"/api/parcels/{one}", headers=member, json={"zone": "Alto"}).status_code == 403
    assert client.patch("/api/sensors/test-olivar", headers=member, json={"threshold_high": 30}).status_code == 403

    assert client.delete(f"/api/access/parcel/{one}/{editor}", headers=owner).status_code == 204
    access = client.get(f"/api/parcels/{one}/permissions", headers=member).json()
    assert access["review"] and not access["write"]
    alert = _post(client, "/api/sensors/test-olivar/data", owner, {"value": 42})["alert"]["id"]
    with Session(engine) as session:
        user = session.get(User, member_id)
        visible = {one, two}
        assert next(a for a in datos.tablero(session, user=user, visible=visible)["avisos"]
                    if a["id"] == alert)["puede_revisar"]
    assert client.delete(f"/api/access/group/{group}/{reviewer}", headers=owner).status_code == 204
    assert client.post(f"/api/alerts/{alert}/ack", headers=member).status_code == 403


def test_admin_de_grupo_no_puede_ampliar_su_ambito(client, engine, monkeypatch):
    _, owner = _account(engine, "propietaria")
    _, other_owner = _account(engine, "propietario")
    delegate_id, delegate = _account(engine, "delegada")
    third_id, _ = _account(engine, "visitante")
    holding = _holding(client, owner, "Aceites Paquito")
    other = _holding(client, other_owner, "Otra explotación")
    inside = _parcel(client, owner, holding, "Norte")
    extra = _parcel(client, owner, holding, "Sur")
    foreign = _parcel(client, other_owner, other, "Norte")
    group = _post(client, f"/api/holdings/{holding}/groups", owner, {"name": "Norte"})["id"]
    assert client.put(f"/api/groups/{group}/parcels/{inside}", headers=owner).status_code == 204
    _grant(client, owner, "group", group, delegate_id, "admin")
    assert client.put(f"/api/groups/{group}/parcels/{extra}", headers=delegate).status_code == 403
    assert client.delete(f"/api/groups/{group}/parcels/{inside}", headers=delegate).status_code == 403
    assert client.put(f"/api/groups/{group}/parcels/{foreign}", headers=owner).status_code == 422
    assert client.delete(f"/api/groups/{group}", headers=delegate).status_code == 403
    assert client.get(f"/api/access/holding/{holding}", headers=delegate).status_code == 403
    assert client.post("/api/parcels", headers=delegate, json={"name": "Intento", "holding_id": holding}).status_code == 403
    assert client.patch(f"/api/parcels/{inside}", headers=delegate, json={"zone": "Valle"}).status_code == 200
    assert client.patch(f"/api/parcels/{extra}", headers=delegate, json={"zone": "Valle"}).status_code == 403
    assert client.patch(f"/api/parcels/{foreign}", headers=delegate, json={"zone": "Valle"}).status_code == 403
    assert client.delete(f"/api/parcels/{inside}", headers=delegate).status_code == 403
    assert client.put(f"/api/access/parcel/{inside}/users/{delegate_id}", headers=delegate,
                      json={"role": "admin"}).status_code == 403
    _grant(client, delegate, "parcel", inside, third_id, "lector")
    _post(client, "/api/sensors", delegate, {
        "id": "shared-1", "parcel_id": inside, "type": "temperatura", "unit": "C",
    })
    assert client.patch("/api/sensors/shared-1", headers=delegate, json={"parcel_id": extra}).status_code == 403
    assert client.get(f"/api/parcels/{inside}/sensors").status_code == 403
    view = client.get("/api/organization", headers=delegate).json()
    assert [p["id"] for p in view["parcels"]] == [inside]
    assert view["group_parcels"] == [{"group_id": group, "parcel_id": inside}]
    assert client.get(f"/api/parcels/{foreign}/sensors", headers=_platform(engine)).status_code == 200
    service_key = "private-service-test"
    monkeypatch.setattr(config, "M2M_API_KEY_SHA256", hashlib.sha256(service_key.encode()).hexdigest())
    dashboard = client.get("/api/dashboard", headers={"X-API-Key": service_key}).json()
    assert foreign not in {p["id"] for p in dashboard["parcels"]}


def test_ultimo_admin_y_cuenta_borrada(client, engine):
    uid, owner = _account(engine, "titular")
    other_id, other = _account(engine, "cotitular")
    platform = _platform(engine)
    holding = _holding(client, owner, "Finca")
    path = f"/api/access/holding/{holding}"
    creator = client.get(path, headers=owner).json()[0]["id"]
    _post(client, path + "/invite", owner, {"email": "pendiente@example.com", "role": "admin"}, status=200)
    assert client.delete(f"{path}/{creator}", headers=owner).status_code == 409
    assert client.patch(f"{path}/{creator}", headers=owner, json={"role": "editor"}).status_code == 409
    assert client.delete(f"/api/users/{uid}", headers=platform).status_code == 409
    replacement = _grant(client, owner, "holding", holding, other_id, "admin")
    assert client.delete(f"/api/users/{uid}", headers=platform).status_code == 204
    assert client.delete(f"{path}/{replacement}", headers=other).status_code == 409


def test_invitacion_usa_identidad_verificada_y_se_aplica_al_registro(client, engine, monkeypatch):
    _, owner = _account(engine, "invitadora")
    registered_id, registered = _account(engine, "colaboradora", email_google="registrada@example.com")
    _, unrelated = _account(engine, "correo-propio", email="nueva@example.com")
    holding = _holding(client, owner, "Explotación")
    parcel = _parcel(client, owner, holding, "Parcela")
    parcel_access = f"/api/access/parcel/{parcel}"
    emails = []
    monkeypatch.setattr("backend.notificar.enviar_invitacion", lambda email, _actor: emails.append(email))
    assert client.post(parcel_access + "/invite", headers=owner,
                       json={"email": "incorrecto", "role": "admin"}).status_code == 422
    actual = _post(client, parcel_access + "/invite", owner,
                   {"email": " Registrada@Example.com ", "role": "lector"}, status=200)
    assert actual["user_id"] == registered_id and actual["email"] is None
    assert client.get(f"/api/parcels/{parcel}/sensors", headers=registered).status_code == 200
    pending = _post(client, parcel_access + "/invite", owner,
                    {"email": " Nueva@Example.com ", "role": "editor"}, status=200)
    assert pending["user_id"] is None and pending["email"] == "nueva@example.com"
    assert emails == ["registrada@example.com", "nueva@example.com"]
    assert client.get(f"/api/parcels/{parcel}/sensors", headers=unrelated).status_code == 403

    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "client-test")
    monkeypatch.setattr(config, "GOOGLE_REGISTRO", True)
    monkeypatch.setattr(google, "verificar", lambda _: {"email": "NUEVA@example.com"})
    response = client.post("/api/auth/google/registro", json={"credential": "test"})
    assert response.status_code == 200, response.text
    new = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert client.get(f"/api/parcels/{parcel}/permissions", headers=new).json()["write"]
    assert client.post("/api/auth/google/registro", json={"credential": "test"}).json()["nuevo"] is False
    grants = client.get(parcel_access, headers=owner).json()
    assert len(grants) == 2 and all(g["email"] is None for g in grants)


def test_carpetas_privadas_sin_ciclos_y_limpieza_de_accesos(client, engine):
    _, owner = _account(engine, "arrendadora")
    member_id, member = _account(engine, "arrendataria")
    holding = _holding(client, owner, "Aceites")
    parcel = _parcel(client, owner, holding, "Campo")
    base = _post(client, "/api/folders", member, {"name": "Campaña"})["id"]
    child = _post(client, "/api/folders", member, {"name": "Visitas", "parent_id": base})["id"]
    assert client.get("/api/folders", headers=owner).json() == {"folders": [], "parcels": []}
    assert client.post("/api/folders", headers=owner, json={"name": "Ajena", "parent_id": base}).status_code == 404
    assert client.put(f"/api/folders/{base}", headers=member,
                      json={"name": "Campaña", "parent_id": child}).status_code == 422
    path = f"/api/folder-parcels/{parcel}"
    assert client.put(path, headers=member, json={"folder_id": base}).status_code == 403

    group = _post(client, f"/api/holdings/{holding}/groups", owner, {"name": "Grupo"})["id"]
    _grant(client, owner, "group", group, member_id, "lector")
    membership = f"/api/groups/{group}/parcels/{parcel}"
    assert client.put(membership, headers=owner).status_code == 204
    assert client.put(path, headers=member, json={"folder_id": base}).status_code == 204
    assert client.put(path, headers=member, json={"folder_id": child}).status_code == 204
    direct = _grant(client, owner, "parcel", parcel, member_id, "lector")
    assert client.delete(membership, headers=owner).status_code == 204
    assert client.get("/api/folders", headers=member).json()["parcels"] == [
        {"folder_id": child, "parcel_id": parcel, "user_id": member_id},
    ]
    assert client.delete(f"/api/access/parcel/{parcel}/{direct}", headers=owner).status_code == 204
    assert client.put(membership, headers=owner).status_code == 204
    assert client.get("/api/folders", headers=member).json()["parcels"] == []
    assert client.delete(f"/api/folders/{base}", headers=member).status_code == 204
    assert client.get("/api/folders", headers=member).json()["folders"][0]["parent_id"] is None


def test_migracion_legacy_idempotente_y_sin_resucitar_accesos(tmp_path):
    engine = db.make_engine("sqlite:///" + (tmp_path / "legacy.db").as_posix())
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, role TEXT)"))
        conn.execute(text("CREATE TABLE parcels (id INTEGER PRIMARY KEY, name TEXT, crop TEXT, kc FLOAT)"))
        conn.execute(text("""CREATE TABLE parcel_access (
            user_id INTEGER, parcel_id INTEGER, edit_parcel BOOLEAN, edit_limits BOOLEAN, link_sensors BOOLEAN,
            PRIMARY KEY (user_id, parcel_id))"""))
        conn.execute(text("""INSERT INTO users VALUES (1,'administrador','x','admin'), (2,'tec','x','tecnico'),
                     (3,'ana','x','agricultor'), (4,'juan','x','agricultor'), (5,'otra-admin','x','admin')"""))
        conn.execute(text("INSERT INTO parcels VALUES (8,'Olivas','olivo',NULL),(9,'Almendros','almendro',0.61)"))
        conn.execute(text("INSERT INTO parcel_access VALUES (2,8,0,0,0),(3,9,0,1,0),(4,9,0,0,0)"))

    db.init_db(engine)
    db.init_db(engine)
    with Session(engine) as session:
        holding = session.exec(select(Holding)).one()
        assert {p.holding_id for p in session.exec(select(Parcel))} == {holding.id}
        from backend.cultivos import kc_de
        assert session.get(Parcel, 8).kc == kc_de("olivo")
        assert session.get(Parcel, 9).kc == 0.61
        grants = session.exec(select(AccessGrant)).all()
        assert {(g.user_id, g.parcel_id, g.holding_id, g.role) for g in grants} == {
            (1, None, holding.id, "admin"), (5, None, holding.id, "admin"),
            (2, 8, None, "editor"), (3, 9, None, "admin"), (4, 9, None, "lector"),
        }
        assert not session.exec(select(ParcelAccess)).all()
        assert permissions(session, session.get(User, 2), 8)["write"]
        assert not permissions(session, session.get(User, 4), 9)["review"]
        session.delete(next(g for g in grants if g.user_id == 4))
        session.commit()
    db.init_db(engine)
    with Session(engine) as session:
        assert not permissions(session, session.get(User, 4), 9)


def test_revocaciones_concurrentes_no_quitan_los_dos_admins(tmp_path):
    engine = db.make_engine("sqlite:///" + (tmp_path / "concurrencia.db").as_posix())
    db.init_db(engine)
    with Session(engine) as session:
        people = [User(username=name, password_hash="x") for name in ("uno", "dos")]
        session.add_all(people)
        session.flush()
        holder = organization.new_holding(session, people[0], "Compartida")
        session.add(AccessGrant(holding_id=holder.id, user_id=people[1].id, role="admin"))
        session.commit()
        grants = list(session.exec(select(AccessGrant.id)))

    ready = Barrier(2)

    def revoke(uid):
        with Session(engine) as session:
            ready.wait(timeout=5)
            organization.lock_permissions(session)
            try:
                organization.remove_grant(session, session.get(AccessGrant, uid))
                session.commit()
                return 204
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(revoke, grants)) == [204, 409]
    with Session(engine) as session:
        assert session.exec(select(AccessGrant)).one().role == "admin"


def test_reflex_gestiona_explotaciones_accesos_y_carpetas(client, engine):
    from reflex.state import State

    from agrotech.organizacion import Organizacion

    _, owner = _account(engine, "responsable")
    delegate_id, _ = _account(engine, "ayudante")
    state = State(_reflex_internal_init=True).get_substate(Organizacion.get_full_name().split("."))
    state.token = owner["Authorization"].split()[1]
    state.cargar_org()
    state.guardar_explotacion(False, {"nombre": "Mi explotación"})
    assert not state.error and state.explotacion["name"] == "Mi explotación"
    parcel = _parcel(client, owner, state.explotacion_id, "Olivas")

    state.abrir_accesos("parcel", parcel)
    state.conceder_por_usuario({"usuario": "ayudante", "rol": "lector"})
    grant = state.accesos[0]
    state.cambiar_rol({"id": str(grant["id"]), "rol": "revisor"})
    assert state.accesos[0]["role"] == "revisor"
    with Session(engine) as session:
        assert permissions(session, session.get(User, delegate_id), parcel)["review"]

    state.abrir_pestana("personal")
    state.guardar_carpeta(False, {"nombre": "Invierno"})
    folder_id = state.carpetas[0]["id"]
    state.mover_parcela({"id": str(parcel), "destino": str(folder_id)})
    state.abrir_carpeta(folder_id)
    assert [p["id"] for p in state.parcelas_carpeta] == [parcel]
