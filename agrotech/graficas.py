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


def historico_svg(puntos, escala, rango, formato_y, ancho=900, alto=280, color_final="#367024") -> str:
    """Gráfica del histórico: franja mínimo-máximo, línea de la media y franja "tempero".

    puntos:  lista de (x, media, minimo, maximo) con x entre 0 (inicio) y 1 (fin)
    escala:  (mín, máx) del eje vertical
    rango:   (mín, máx) del tempero o None
    formato_y: función que da el texto de cada marca del eje vertical
    """
    lo, hi = escala
    izq, der, arriba, abajo = 58, 12, 12, 16
    w, h = ancho - izq - der, alto - arriba - abajo

    def px(x):
        return izq + x * w

    def py(v):
        return arriba + h * (1 - (v - lo) / (hi - lo))

    verde, tinta, suave = COLOR["ok_cal"], COLOR["tinta"], COLOR["tinta_muted"]
    partes = [
        f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" aria-label="Histórico del sensor">',
        f'<defs><pattern id="tempero-h" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">'
        f'<rect width="3" height="7" fill="{verde}" opacity=".3"/></pattern></defs>',
    ]
    # Marcas del eje vertical
    for i in range(4):
        v = lo + (hi - lo) * i / 3
        y = py(v)
        partes.append(f'<line x1="{izq}" x2="{ancho - der}" y1="{y:.1f}" y2="{y:.1f}" stroke="{suave}" stroke-opacity=".18"/>')
        partes.append(
            f'<text x="{izq - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="JetBrains Mono, monospace" '
            f'font-size="12" fill="{suave}">{formato_y(v)}</text>'
        )
    if rango:
        top, bot = py(rango[1]), py(rango[0])
        guion = f'stroke="{verde}" stroke-opacity=".6" stroke-dasharray="2 3"'
        partes.append(f'<rect x="{izq}" y="{top:.1f}" width="{w}" height="{bot - top:.1f}" fill="url(#tempero-h)"/>')
        partes.append(f'<line x1="{izq}" x2="{ancho - der}" y1="{top:.1f}" y2="{top:.1f}" {guion}/>')
        partes.append(f'<line x1="{izq}" x2="{ancho - der}" y1="{bot:.1f}" y2="{bot:.1f}" {guion}/>')
    if puntos:
        # Franja entre mínimo y máximo de cada hora o día
        arriba_p = " ".join(f"{px(x):.1f},{py(mx):.1f}" for x, _a, _mn, mx in puntos)
        abajo_p = " ".join(f"{px(x):.1f},{py(mn):.1f}" for x, _a, mn, _mx in reversed(puntos))
        partes.append(f'<polygon points="{arriba_p} {abajo_p}" fill="{tinta}" fill-opacity=".12"/>')
        linea = " ".join(f"{px(x):.1f},{py(a):.1f}" for x, a, _mn, _mx in puntos)
        partes.append(
            f'<polyline points="{linea}" fill="none" stroke="{tinta}" stroke-width="2" '
            'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        x, a, _mn, _mx = puntos[-1]
        partes.append(f'<circle cx="{px(x):.1f}" cy="{py(a):.1f}" r="4.5" fill="{color_final}" stroke="{COLOR["cal"]}" stroke-width="2"/>')
    partes.append("</svg>")
    return "".join(partes)
