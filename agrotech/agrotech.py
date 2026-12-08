# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Aplicación Reflex (Tilth).

La API REST de backend/ se monta dentro de Reflex con `api_transformer`, así
`reflex run` sirve a la vez la web (puerto 3000) y la API (puerto 8000).
Las pantallas leen la base de datos con las funciones de backend/services.py.
"""

from pathlib import Path

import reflex as rx
from sqlmodel import Session, select

from agrotech import avisos, cuenta, ficha, gestion, historial, mapa_general, organizacion, vistas
from agrotech.estado import Panel
from agrotech.rutas import LOGIN_EN_LANDING, PREFIJO, ir_a_entrar, ruta
from backend import config, db
from backend.api import create_api
from backend.models import Parcel
from backend.seed import seed
from marca.tokens import FONT, FONT_URL


def preparar_base_de_datos() -> None:
    """Crea las tablas y, si la base está vacía, los usuarios, parcelas y sensores."""
    db.init_db()
    with Session(db.engine) as session:
        if config.PUBLIC_READ and session.exec(select(Parcel)).first() is None:
            seed(session)


preparar_base_de_datos()


def preparar_login_local() -> None:
    """En local no hay landing delante, así que la app sirve su propia copia de landing/entrar.html
    (assets/entrar.html, fuera de git). Solo cambia a dónde va: a la API de `reflex run` (api_url de
    rxconfig.py) y, después, a la portada de la app. En producción no hace nada: la sirve nginx."""
    if PREFIJO:
        return
    raiz = Path(__file__).resolve().parent.parent
    original = (raiz / "landing" / "entrar.html").read_text(encoding="utf-8")
    api = rx.config.get_config().api_url.rstrip("/")  # donde escucha la API en local
    viejo = "var APP='/app/',API='/api/auth/login'"
    if viejo not in original:
        print("Aviso: landing/entrar.html ha cambiado; revisa preparar_login_local() en agrotech/agrotech.py")
        return
    copia = original.replace(viejo, f"var APP='/',API='{api}/api/auth/login'")
    # La portada se prueba en otro puerto en local, fuera de las transiciones del login.
    copia = copia.replace("@view-transition{navigation:auto}", "")
    destino = raiz / "assets" / "entrar.html"
    if not destino.exists() or destino.read_text(encoding="utf-8") != copia:
        destino.write_text(copia, encoding="utf-8")


preparar_login_local()

app = rx.App(
    api_transformer=create_api(),
    stylesheets=[FONT_URL, "/app.css", "/tema-oscuro.css", "/campo.css", "/tema-boton.css"],
    head_components=[
        rx.el.link(rel="icon", type="image/svg+xml", href=ruta("/tilth-simbolo.svg")),
        rx.script(src=ruta("/tema.js")),
        # Transición "pasada de arado" de la landing para cambiar de página (p. ej. Abrir la parcela desde el mapa)
        rx.script(src=ruta("/arado.js")),
        # Lateral plegable: se aplica antes de pintar (sin parpadeo) y el botón lo alterna y lo recuerda
        rx.script("""(function(){var K="tilth_lateral",h=document.documentElement;
try{if(localStorage.getItem(K)==="1")h.classList.add("lateral-plegado")}catch(e){}
document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("[data-lateral-toggle]");if(!b)return;
var on=h.classList.toggle("lateral-plegado");try{localStorage.setItem(K,on?"1":"0")}catch(e){}});})();"""),
    ],
    style={"font_family": FONT["sans"]},
)
app.add_page(vistas.tablero, route="/", title="Tilth · Tus parcelas", on_load=Panel.cargar)
# En producción el login es el de la landing; /app/entrar (enlaces viejos, marcadores) lleva allí
app.add_page(
    vistas.entrar,
    route="/entrar",
    title="Tilth · Entrar",
    on_load=ir_a_entrar() if LOGIN_EN_LANDING else None,
)
app.add_page(gestion.pagina, route="/gestion", title="Tilth · Gestión", on_load=gestion.Gestion.cargar_gestion)
app.add_page(organizacion.pagina, route="/organizacion", title="Tilth · Organización",
             on_load=organizacion.Organizacion.cargar_org)
app.add_page(ficha.pagina, route="/parcela/[parcela_id]", title="Tilth · Parcela", on_load=ficha.FichaParcela.cargar_ficha)
app.add_page(cuenta.pagina, route="/cuenta", title="Tilth · Mi cuenta", on_load=cuenta.Cuenta.cargar_cuenta)
app.add_page(avisos.pagina, route="/avisos", title="Tilth · Avisos", on_load=Panel.cargar)
app.add_page(mapa_general.pagina, route="/mapa", title="Tilth · Mapa", on_load=Panel.cargar)
app.add_page(historial.pagina, route="/sensor/[sensor_id]", title="Tilth · Historial", on_load=historial.Historia.cargar_historial)
