# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gráfica de la tarjeta de sensor para los sensores sin rango "tempero" (p. ej. la luz).

Los que sí tienen rango usan `surco_svg` de marca/tokens.py. Esta es la misma
línea y el mismo punto final, pero sin la franja rayada.
"""

from marca.tokens import COLOR, ESTADO


def surco_sin_rango_svg(datos, escala, estado="ok", ancho=320, alto=76) -> str:
    lo, hi = escala
    m = 5

    def y(v):
        return m + (alto - 2 * m) * (1 - (v - lo) / (hi - lo))

    pts = [(m + i / (len(datos) - 1) * (ancho - 2 * m), y(v)) for i, v in enumerate(datos)]
    linea = " ".join(f"{x:.1f},{yy:.1f}" for x, yy in pts)
    cx, cy = pts[-1]
    return (
        f'<svg viewBox="0 0 {ancho} {alto}" width="100%" aria-hidden="true">'
        f'<line x1="0" x2="{ancho}" y1="{alto - 1}" y2="{alto - 1}" stroke="{COLOR["tinta_muted"]}" stroke-opacity=".25"/>'
        f'<polyline points="{linea}" fill="none" stroke="{COLOR["tinta"]}" stroke-width="2" '
        'stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{ESTADO[estado]["color"]}" '
        f'stroke="{COLOR["cal"]}" stroke-width="2"/>'
        "</svg>"
    )
