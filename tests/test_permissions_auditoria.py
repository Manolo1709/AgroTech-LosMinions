"""Casos límite de permisos por explotación, grupo y parcela: matriz de roles, elevación propia,
ámbito del admin de grupo, carpetas personales, admin global y último administrador."""

import pytest
from sqlmodel import Session, select

from backend.models import AccessGrant, FolderParcel, User
from backend.security import create_token


def _headers(user):
    return {"Authorization": f"Bearer {create_token(user)}"}


def _platform(engine):
    with Session(engine) as session:
        return _headers(session.exec(select(User).where(User.username == "admin")).one())


def _account(engine, username, *, role="agricultor", email_google=""):
    with Session(engine) as session:
        user = User(username=username, password_hash="unused", role=role, email_google=email_google)
        session.add(user)
        session.commit()
        return user.id, _headers(user)


def _post(client, path, headers, body, status=201):
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == status, f"{path}: {response.status_code} {response.text}"
    return response.json()


def _holding(client, user, name):
    return _post(client, "/api/holdings", user, {"name": name})["id"]


def _parcel(client, user, holding, name):
    return _post(client, "/api/parcels", user, {"holding_id": holding, "name": name})["id"]


def _grant(client, actor, scope, scope_id, user_id, role):
    response = client.put(f"/api/access/{scope}/{scope_id}/users/{user_id}", headers=actor, json={"role": role})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_matriz_de_capacidades_por_rol(client, engine):
    _, owner = _account(engine, "titular-matriz")
    holding = _holding(client, owner, "Matriz")
    parcel = _parcel(client, owner, holding, "Campo")
    _post(client, "/api/sensors", owner, {
        "id": "mx-1", "parcel_id": parcel, "type": "temperatura", "unit": "C", "threshold_high": 35,
    })
    alert = _post(client, "/api/sensors/mx-1/data", owner, {"value": 40})["alert"]["id"]
    people = {}
    for role in ("lector", "revisor", "editor", "admin"):
        uid, headers = _account(engine, f"rol-{role}")
        _grant(client, owner, "parcel", parcel, uid, role)
        people[role] = headers

    # Ver: todos. Marcar avisos: revisor y por encima.
    for role, headers in people.items():
        assert client.get(f"/api/parcels/{parcel}/log", headers=headers).status_code == 200, role
        assert client.get(f"/api/parcels/{parcel}/series", headers=headers).status_code == 200, role
        ack = client.post(f"/api/alerts/{alert}/ack", headers=headers).status_code
        assert ack == (403 if role == "lector" else 200), (role, ack)

    # Diario, riegos y lecturas: editor y por encima.
    for role, headers in people.items():
        expected = role in ("editor", "admin")
        note = client.post(f"/api/parcels/{parcel}/log", headers=headers, json={"kind": "nota", "text": "x"})
        assert (note.status_code == 201) == expected, (role, note.status_code)
        reading = client.post("/api/sensors/mx-1/data", headers=headers, json={"value": 22})
        assert (reading.status_code in (200, 201)) == expected, (role, reading.status_code)

    # Umbrales, sensores, edición de parcela y accesos: solo admin.
    for role, headers in people.items():
        expected = role == "admin"
        assert (client.patch("/api/sensors/mx-1", headers=headers, json={"threshold_high": 30}).status_code == 200) == expected, role
        assert (client.patch(f"/api/parcels/{parcel}", headers=headers, json={"zone": "Alta"}).status_code == 200) == expected, role
        assert (client.get(f"/api/access/parcel/{parcel}", headers=headers).status_code == 200) == expected, role
        assert (client.put(f"/api/parcels/{parcel}/limits/temperatura", headers=headers,
                           json={"threshold_high": 31}).status_code == 200) == expected, role

    # Borrar la parcela exige administrar la explotación, no solo la parcela.
    assert client.delete(f"/api/parcels/{parcel}", headers=people["admin"]).status_code == 403


def test_nadie_eleva_su_propio_rol(client, engine):
    _, owner = _account(engine, "titular-elevacion")
    member_id, member = _account(engine, "lectora-elevacion")
    delegate_id, delegate = _account(engine, "delegado-elevacion")
    editor_id, editor = _account(engine, "editora-elevacion")
    second_id, second = _account(engine, "segundo-admin")
    holding = _holding(client, owner, "Elevación")
    one = _parcel(client, owner, holding, "Uno")
    group = _post(client, f"/api/holdings/{holding}/groups", owner, {"name": "G"})["id"]
    assert client.put(f"/api/groups/{group}/parcels/{one}", headers=owner).status_code == 204
    member_grant = _grant(client, owner, "parcel", one, member_id, "lector")
    _grant(client, owner, "group", group, delegate_id, "admin")
    _grant(client, owner, "holding", holding, editor_id, "editor")
    _grant(client, owner, "holding", holding, second_id, "admin")

    def put(actor, scope, scope_id, uid, role):
        return client.put(f"/api/access/{scope}/{scope_id}/users/{uid}", headers=actor, json={"role": role}).status_code

    assert put(member, "parcel", one, member_id, "admin") == 403            # lector sin gestión
    assert client.patch(f"/api/access/parcel/{one}/{member_grant}", headers=member, json={"role": "admin"}).status_code == 403
    assert put(editor, "holding", holding, editor_id, "admin") == 403       # editor sin gestión
    assert put(delegate, "holding", holding, delegate_id, "admin") == 403   # admin de grupo, ámbito mayor
    assert put(delegate, "parcel", one, delegate_id, "lector") == 403       # ni siquiera un rol nuevo propio
    assert client.post(f"/api/access/holding/{holding}/invite", headers=delegate,
                       json={"email": "a@example.com", "role": "admin"}).status_code == 403
    assert put(second, "holding", holding, second_id, "lector") == 200      # puede bajarse si queda otro admin
    assert put(second, "holding", holding, second_id, "admin") == 403       # y ya no puede volver a subirse


def test_ultimo_admin_por_todas_las_vias(client, engine):
    uid, owner = _account(engine, "unica-admin")
    holding = _holding(client, owner, "Una admin")
    grant = client.get(f"/api/access/holding/{holding}", headers=owner).json()[0]["id"]
    assert client.put(f"/api/access/holding/{holding}/users/{uid}", headers=owner, json={"role": "editor"}).status_code == 409
    assert client.patch(f"/api/access/holding/{holding}/{grant}", headers=owner, json={"role": "lector"}).status_code == 409
    assert client.delete(f"/api/access/holding/{holding}/{grant}", headers=owner).status_code == 409
    assert client.delete(f"/api/access/holding/{holding}/{grant}", headers=_platform(engine)).status_code == 409
    with Session(engine) as session:
        assert session.get(AccessGrant, grant).role == "admin"


def test_admin_global_lo_ve_y_gestiona_todo(client, engine):
    _, one = _account(engine, "propietaria-a")
    _, two = _account(engine, "propietario-b")
    other_id, _ = _account(engine, "tercero")
    platform = _platform(engine)
    first = _holding(client, one, "A")
    second = _holding(client, two, "B")
    p1 = _parcel(client, one, first, "A1")
    p2 = _parcel(client, two, second, "B1")
    ids = {p["id"] for p in client.get("/api/parcels", headers=platform).json()}
    assert {p1, p2} <= ids
    view = client.get("/api/organization", headers=platform).json()
    assert {first, second} <= {h["id"] for h in view["holdings"]}
    assert all(h["role"] == "admin" for h in view["holdings"])
    group = _post(client, f"/api/holdings/{second}/groups", platform, {"name": "Desde plataforma"})["id"]
    assert client.put(f"/api/groups/{group}/parcels/{p2}", headers=platform).status_code == 204
    assert client.put(f"/api/groups/{group}/parcels/{p1}", headers=platform).status_code == 422
    _grant(client, platform, "holding", first, other_id, "lector")
    assert client.get(f"/api/parcels/{p1}/log", headers=platform).status_code == 200


@pytest.mark.parametrize("role,expected", [("agricultor", 201), ("tecnico", 201), ("simulator", 403)])
def test_crear_explotacion_segun_tipo_de_cuenta(client, engine, role, expected):
    uid, headers = _account(engine, f"cuenta-{role}", role=role)
    response = client.post("/api/holdings", headers=headers, json={"name": "Mía"})
    assert response.status_code == expected, response.text
    if expected == 201:
        entries = client.get(f"/api/access/holding/{response.json()['id']}", headers=headers).json()
        assert [(e["user_id"], e["role"]) for e in entries] == [(uid, "admin")]
    assert client.post("/api/holdings", json={"name": "Anónima"}).status_code == 401


def test_invitacion_no_rebaja_ni_duplica(client, engine):
    _, owner = _account(engine, "invita-2")
    member_id, _ = _account(engine, "miembro-2", email_google="miembro2@example.com")
    holding = _holding(client, owner, "Invitaciones")
    parcel = _parcel(client, owner, holding, "P")
    path = f"/api/access/parcel/{parcel}"
    _grant(client, owner, "parcel", parcel, member_id, "admin")
    again = _post(client, path + "/invite", owner, {"email": "MIEMBRO2@example.com", "role": "lector"}, status=200)
    assert again["role"] == "admin" and again["user_id"] == member_id
    first = _post(client, path + "/invite", owner, {"email": "nuevo2@example.com", "role": "lector"}, status=200)
    second = _post(client, path + "/invite", owner, {"email": "Nuevo2@Example.com", "role": "editor"}, status=200)
    assert first["id"] == second["id"] and second["role"] == "editor"
    pending = [e for e in client.get(path, headers=owner).json() if e["email"]]
    assert len(pending) == 1


def test_carpetas_ciclos_profundos_una_ubicacion_y_acceso_perdido(client, engine):
    _, owner = _account(engine, "duena-carpetas")
    member_id, member = _account(engine, "usuaria-carpetas")
    holding = _holding(client, owner, "Carpetas")
    parcel = _parcel(client, owner, holding, "Campo")
    root = _post(client, "/api/folders", member, {"name": "A"})["id"]
    middle = _post(client, "/api/folders", member, {"name": "B", "parent_id": root})["id"]
    leaf = _post(client, "/api/folders", member, {"name": "C", "parent_id": middle})["id"]
    assert client.put(f"/api/folders/{root}", headers=member, json={"name": "A", "parent_id": leaf}).status_code == 422
    assert client.put(f"/api/folders/{middle}", headers=member, json={"name": "B", "parent_id": middle}).status_code == 422
    assert client.put(f"/api/folders/{leaf}", headers=member, json={"name": "C", "parent_id": root}).status_code == 200

    # Sin acceso no se puede colocar una parcela, y una carpeta no concede acceso.
    place = f"/api/folder-parcels/{parcel}"
    assert client.put(place, headers=member, json={"folder_id": root}).status_code == 403
    holding_grant = _grant(client, owner, "holding", holding, member_id, "lector")
    assert client.put(place, headers=member, json={"folder_id": root}).status_code == 204
    assert client.put(place, headers=member, json={"folder_id": middle}).status_code == 204
    with Session(engine) as session:
        rows = session.exec(select(FolderParcel).where(FolderParcel.user_id == member_id)).all()
        assert [(r.parcel_id, r.folder_id) for r in rows] == [(parcel, middle)]

    # Al perder el permiso la parcela desaparece de las carpetas y no vuelve sola.
    assert client.delete(f"/api/access/holding/{holding}/{holding_grant}", headers=owner).status_code == 204
    assert client.get("/api/folders", headers=member).json()["parcels"] == []
    assert client.get(f"/api/parcels/{parcel}/log", headers=member).status_code == 403
    _grant(client, owner, "holding", holding, member_id, "lector")
    assert client.get("/api/folders", headers=member).json()["parcels"] == []

    # Borrar una carpeta intermedia sube sus hijas un nivel.
    assert client.delete(f"/api/folders/{middle}", headers=member).status_code == 204
    folders = {f["id"]: f["parent_id"] for f in client.get("/api/folders", headers=member).json()["folders"]}
    assert folders == {root: None, leaf: root}


def _reflex_state(headers):
    from reflex.state import State

    from agrotech.organizacion import Organizacion

    state = State(_reflex_internal_init=True).get_substate(Organizacion.get_full_name().split("."))
    state.token = headers["Authorization"].split()[1]
    return state


def test_reflex_aplica_los_mismos_permisos_que_la_api(client, engine):
    from backend.models import ParcelGroup

    owner_id, owner = _account(engine, "reflex-titular")
    reader_id, reader = _account(engine, "reflex-lectora")
    holding = _holding(client, owner, "Reflex")
    _grant(client, owner, "holding", holding, reader_id, "lector")
    state = _reflex_state(reader)
    state.cargar_org()
    state.abrir_explotacion(holding)
    state.guardar_grupo(False, {"nombre": "Intento"})
    assert state.error
    with Session(engine) as session:
        assert not session.exec(select(ParcelGroup).where(ParcelGroup.holding_id == holding)).all()

    # Un evento manipulado con un ámbito que no administra tampoco pasa.
    state.ambito, state.ambito_id = "holding", holding
    state.conceder_por_usuario({"usuario": "reflex-lectora", "rol": "admin"})
    assert state.error
    state.invitar({"email": "otra@example.com", "rol": "lector"})
    assert state.error
    with Session(engine) as session:
        roles = {(g.user_id, g.role) for g in session.exec(select(AccessGrant).where(AccessGrant.holding_id == holding))}
        assert (reader_id, "lector") in roles and (reader_id, "admin") not in roles
        assert not [g for g in session.exec(select(AccessGrant)) if g.email]

    # Sin ámbito elegido, el error se muestra y no se rompe el evento.
    state.ambito, state.ambito_id = "", 0
    state.invitar({"email": "otra@example.com", "rol": "lector"})
    assert state.error
