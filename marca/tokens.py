"""Tilth · tokens de diseño para Reflex.

Uso en la app:

    from marca.tokens import COLOR, FONT, FONT_URL, ESTADO, boton_primario, boton_primario_claro, boton_secundario, globo, tarjeta_surco, surco_svg

    app = rx.App(stylesheets=[FONT_URL], style={"font_family": FONT["sans"], "background": COLOR["noche"], "color": COLOR["bruma"]})
    rx.button("Ver demo", style=boton_primario)

Si se copia este archivo a otra carpeta, ajustar el import. Los valores son los mismos que tokens.css y tokens.json.
"""

COLOR = {
    "noche": "#13140e",
    "panel": "#1b1c15",
    "panel_2": "#24251c",
    "linea": "#33342b",
    "cal": "#f4f3e8",
    "bruma": "#f4f3e8",
    "bruma_muted": "#a3a297",
    "tinta": "#13140e",
    "tinta_muted": "#5e5d55",
    "verde": "#6cc24a",
    "accion": "#f4f3e8",
    "accion_hover": "#ffffff",
    "sobre_accion": "#13140e",
    "rio": "#4fa3c7",
    "ok": "#6cc24a",
    "warn": "#e8b04a",
    "alert": "#e5734a",
    "ok_cal": "#367024",
    "warn_cal": "#8a5d0c",
    "alert_cal": "#a63f18"
}

FONT = {
    "display": "'Inter', system-ui, sans-serif",
    "sans": "'Inter', system-ui, sans-serif",
    "acento": "'Bricolage Grotesque', system-ui, sans-serif",
    # Alias antiguo (antes era la mono). Se mantiene para no romper el código que use FONT["mono"].
    "mono": "'Bricolage Grotesque', system-ui, sans-serif",
}

FONT_URL = "https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,400..600;1,14..32,300..400&family=Bricolage+Grotesque:opsz,wght@12..96,300..700&display=swap"

TEXT = {
    "xs": "0.6875rem",
    "sm": "0.8125rem",
    "base": "1rem",
    "lg": "1.125rem",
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
    "base": "3.6px",   # botones, tarjetas, inputs: todo igual
    "pill": "999px",   # solo los globos de pensamiento
}

EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)"

# ---- Componentes ----

_boton_base = {
    "min_height": "48px",
    "padding": "1rem 1.4rem",
    "border_radius": RADIUS["base"],
    "font_family": FONT["acento"],
    "font_weight": "600",
    "font_size": "0.9375rem",
    "line_height": "1",
    "cursor": "pointer",
    "transition": f"transform 160ms {EASE_OUT}, background-color 150ms ease, border-color 150ms ease",
    "_active": {"transform": "scale(0.97)"},
    "_focus_visible": {"outline": f"2px solid {COLOR['bruma']}", "outline_offset": "3px"},
    "_disabled": {"opacity": "0.45", "cursor": "not-allowed"},
}

boton_primario = {
    **_boton_base,
    "background": COLOR["accion"],
    "color": COLOR["sobre_accion"],
    "border": "1px solid transparent",
    "_hover": {"background": COLOR["accion_hover"]},
}

# Sobre fondo cal el botón principal se invierte
boton_primario_claro = {
    **_boton_base,
    "background": COLOR["tinta"],
    "color": COLOR["cal"],
    "border": "1px solid transparent",
    "_hover": {"background": "#2b2b24"},
    "_focus_visible": {"outline": f"2px solid {COLOR['tinta']}", "outline_offset": "3px"},
}

boton_secundario = {
    **_boton_base,
    "background": "transparent",
    "color": COLOR["bruma"],
    "border": "1px solid #f4f3e866",
    "_hover": {"border_color": COLOR["bruma"]},
}

tarjeta = {
    "background": COLOR["panel"],
    "border": f"1px solid {COLOR['linea']}",
    "border_radius": RADIUS["base"],
    "padding": SPACE["6"],
}

# Globo de pensamiento: lo que "piensa" una parcela (las dos burbujas de la cola, en CSS: ver tokens.css)
globo = {
    "background": COLOR["cal"],
    "color": COLOR["tinta"],
    "border_radius": RADIUS["pill"],
    "padding": "0.5rem 0.95rem",
    "font_family": FONT["sans"],
    "font_style": "italic",
    "font_weight": "300",
    "font_size": "0.9375rem",
    "letter_spacing": "-0.01em",
}

# ---- Tarjeta de sensor "Surco" (color cal) ----
# Estados: texto, color sobre cal e icono de línea (Tabler Icons, MIT). Nunca emojis.
_SVG = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>'
ESTADO = {
    "ok": {"texto": "En su punto", "color": COLOR["ok_cal"],
           "icono": _SVG.format('<path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0"/><path d="M9 12l2 2l4 -4"/>')},
    "vigilar": {"texto": "Vigilar", "color": COLOR["warn_cal"],
                "icono": _SVG.format('<path d="M10 12a2 2 0 1 0 4 0a2 2 0 0 0 -4 0"/><path d="M21 12c-2.4 4 -5.4 6 -9 6c-3.6 0 -6.6 -2 -9 -6c2.4 -4 5.4 -6 9 -6c3.6 0 6.6 2 9 6"/>')},
    "alerta": {"texto": "Seco", "color": COLOR["alert_cal"],
               "icono": _SVG.format('<path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0z"/><path d="M12 16h.01"/>')},
}
# "alerta" cambia de texto según el sensor: "Seco", "Encharcado", "Helada"... Una o dos palabras, sin frases.

tarjeta_surco = {
    "background": COLOR["cal"],
    "color": COLOR["tinta"],
    "border_radius": RADIUS["base"],
    "padding": "20px 20px 16px",
    "max_width": "22rem",
}
surco_nombre = {"font_family": FONT["display"], "font_weight": "500", "font_size": "1.1875rem", "letter_spacing": "-0.02em", "line_height": "1.1"}
surco_sensor = {"font_family": FONT["acento"], "font_size": "0.875rem", "color": COLOR["tinta_muted"]}
surco_valor = {"font_family": FONT["display"], "font_weight": "400", "font_size": "4rem", "letter_spacing": "-0.04em", "line_height": "0.9", "font_variant_numeric": "tabular-nums"}
surco_unidad = {"font_size": "1.625rem", "letter_spacing": "-0.02em", "color": COLOR["tinta_muted"], "margin_left": "4px"}
surco_estado = {"font_family": FONT["acento"], "font_weight": "500", "font_size": "0.875rem", "display": "inline-flex", "align_items": "center", "gap": "6px"}
surco_tendencia = {"font_family": FONT["sans"], "font_size": "0.9375rem", "color": COLOR["tinta_muted"]}
surco_eje = {"font_family": FONT["acento"], "font_size": "0.875rem", "color": COLOR["tinta_muted"], "display": "flex", "justify_content": "space-between"}


def surco_svg(datos, rango, escala, estado="ok", ancho=320, alto=76):
    """Devuelve el SVG de la gráfica Surco como texto, para pintarlo con rx.html(...).

    datos:  lecturas de la más antigua a la actual
    rango:  (min, max) del tempero
    escala: (min, max) del eje vertical
    """
    lo, hi = escala
    m = 5  # margen para que el punto final no se corte

    def y(v):
        return m + (alto - 2 * m) * (1 - (v - lo) / (hi - lo))

    pts = [(m + i / (len(datos) - 1) * (ancho - 2 * m), y(v)) for i, v in enumerate(datos)]
    top, bot = y(rango[1]), y(rango[0])
    linea = " ".join(f"{x:.1f},{yy:.1f}" for x, yy in pts)
    cx, cy = pts[-1]
    verde, tinta = COLOR["ok_cal"], COLOR["tinta"]
    guion = f'stroke="{verde}" stroke-opacity=".6" stroke-dasharray="2 3"'
    return (
        f'<svg viewBox="0 0 {ancho} {alto}" width="100%" aria-hidden="true">'
        f'<defs><pattern id="tempero" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">'
        f'<rect width="3" height="7" fill="{verde}" opacity=".3"/></pattern></defs>'
        f'<rect x="0" y="{top:.1f}" width="{ancho}" height="{bot - top:.1f}" fill="url(#tempero)"/>'
        f'<line x1="0" x2="{ancho}" y1="{top:.1f}" y2="{top:.1f}" {guion}/>'
        f'<line x1="0" x2="{ancho}" y1="{bot:.1f}" y2="{bot:.1f}" {guion}/>'
        f'<polyline points="{linea}" fill="none" stroke="{tinta}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{ESTADO[estado]["color"]}" stroke="{COLOR["cal"]}" stroke-width="2"/>'
        "</svg>"
    )
