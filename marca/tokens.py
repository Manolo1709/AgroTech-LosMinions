"""Tilth · tokens de diseño para Reflex.

Uso en la app:

    from marca.tokens import COLOR, FONT, FONT_URL, boton_primario, boton_secundario, tarjeta_sensor

    app = rx.App(stylesheets=[FONT_URL], style={"font_family": FONT["sans"], "background": COLOR["noche"], "color": COLOR["bruma"]})
    rx.button("Ver demo", style=boton_primario)

Si se copia este archivo a otra carpeta, ajustar el import. Los valores son los mismos que tokens.css y tokens.json.
"""

COLOR = {
    "noche": "#0e1215",
    "panel": "#171e23",
    "panel_2": "#1f2a30",
    "linea": "#2a363d",
    "cal": "#e9e3d8",
    "bruma": "#e8eef0",
    "bruma_muted": "#a9b6bc",
    "tinta": "#1d2326",
    "tinta_muted": "#5b6366",
    "verde": "#6cc24a",
    "agua": "#4fa3c7",
    "agua_hover": "#6bb6d6",
    "sobre_agua": "#06141b",
    "ok": "#6cc24a",
    "warn": "#e8b04a",
    "alert": "#e5734a"
}

FONT = {
    "display": "'Familjen Grotesk', system-ui, sans-serif",
    "sans": "'Inter', system-ui, sans-serif",
    "mono": "'JetBrains Mono', ui-monospace, monospace"
}

FONT_URL = "https://fonts.googleapis.com/css2?family=Familjen+Grotesk:wght@400..700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap"

TEXT = {
    "xs": "0.6875rem",
    "sm": "0.8125rem",
    "base": "1rem",
    "lg": "1.25rem",
    "xl": "1.4rem",
    "2xl": "2rem",
    "3xl": "3.5rem"
}

SPACE = {
    "1": "0.25rem",
    "2": "0.5rem",
    "3": "0.75rem",
    "4": "1rem",
    "6": "1.5rem",
    "8": "2rem",
    "12": "3rem",
    "16": "4rem"
}

RADIUS = {
    "sm": "6px",
    "md": "10px",
    "lg": "20px",
    "pill": "999px"
}

EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)"

# ---- Componentes ----

_boton_base = {
    "min_height": "48px",
    "padding": "1rem 1.4rem",
    "border_radius": RADIUS["pill"],
    "font_family": FONT["sans"],
    "font_weight": "600",
    "font_size": TEXT["base"],
    "line_height": "1",
    "cursor": "pointer",
    "transition": f"transform 160ms {EASE_OUT}, background-color 150ms ease, border-color 150ms ease",
    "_active": {"transform": "scale(0.97)"},
    "_focus_visible": {"outline": f"2px solid {COLOR['agua']}", "outline_offset": "3px"},
    "_disabled": {"opacity": "0.45", "cursor": "not-allowed"},
}

boton_primario = {
    **_boton_base,
    "background": COLOR["agua"],
    "color": COLOR["sobre_agua"],
    "border": "1px solid transparent",
    "_hover": {"background": COLOR["agua_hover"]},
}

boton_secundario = {
    **_boton_base,
    "background": "transparent",
    "color": COLOR["bruma"],
    "border": "1px solid #e8eef066",
    "_hover": {"border_color": COLOR["bruma"]},
}

tarjeta = {
    "background": COLOR["panel"],
    "border": f"1px solid {COLOR['linea']}",
    "border_radius": RADIUS["lg"],
    "padding": SPACE["6"],
}

tarjeta_sensor = {
    "background": "#0e1215cc",
    "backdrop_filter": "blur(6px)",
    "border": "1px solid #e8eef033",
    "border_radius": RADIUS["md"],
    "padding": "0.45rem 0.65rem",
    "font_size": TEXT["sm"],
    "line_height": "1.25",
}

# Color de cada estado de sensor
ESTADO = {"ok": COLOR["ok"], "warn": COLOR["warn"], "alert": COLOR["alert"]}
