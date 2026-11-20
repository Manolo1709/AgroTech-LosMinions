# Tilth · Ficha de diseño

Guía para el frontend de la app. Si hay dudas, manda lo que se ve en la landing (`landing/index.html`): esta ficha sale de ella.

Archivos de esta carpeta:

| Archivo | Para qué |
|---|---|
| `DESIGN.md` | Esta guía |
| `ficha-diseno.html` | La misma guía en visual: colores, tipos, botones y tarjetas. Abrir en el navegador |
| `tokens.css` | Variables CSS y clases base (`.tilth-btn`, `.tilth-surco`…) |
| `surco.js` | Dibuja la gráfica de la tarjeta de sensor (web) |
| `iconos/` | Iconos de estado en SVG (Tabler Icons, MIT) |
| `tokens.py` | Los mismos valores para Reflex, con estilos de botón y de tarjeta, y `surco_svg()` para la gráfica |
| `tokens.json` | Los mismos valores en JSON, para cualquier otra herramienta |
| `tilth-logo-*.svg`, `tilth-simbolo.svg`, `tilth-icono-app.svg` | Logotipo |

---

## 1. Principios

- **Oscuro por defecto.** La app se usa sobre fondo `noche`. El claro (`cal`) es para secciones de marca, impresión o documentos.
- **Un color de acción.** Todo lo que se pulsa es `agua`. El `verde` es la marca y el estado "en su punto", no un botón.
- **Los datos mandan.** Las cifras van grandes y en Familjen Grotesk; la unidad, más pequeña y en gris, en la misma fuente.
- **Nada de palabras resaltadas** en otro color o tipo dentro de un titular.
- **Fotos con su color original**, sin filtros fríos ni virados.

## 2. Color

### Superficies y texto

| Token | Hex | Uso |
|---|---|---|
| `noche` | `#0e1215` | Fondo principal |
| `panel` | `#171e23` | Tarjetas y paneles |
| `panel_2` | `#1f2a30` | Tarjeta elevada, fila en hover |
| `linea` | `#2a363d` | Bordes y separadores (1px) |
| `cal` | `#e9e3d8` | Fondo claro |
| `bruma` | `#e8eef0` | Texto principal sobre oscuro |
| `bruma_muted` | `#a9b6bc` | Texto secundario sobre oscuro |
| `tinta` | `#1d2326` | Texto principal sobre cal |
| `tinta_muted` | `#5b6366` | Texto secundario sobre cal |

### Marca y acción

| Token | Hex | Uso |
|---|---|---|
| `verde` | `#6cc24a` | Hoja del logo, acentos de marca |
| `agua` | `#4fa3c7` | Botón principal, enlaces, anillo de foco |
| `agua_hover` | `#6bb6d6` | Hover del botón principal |
| `sobre_agua` | `#06141b` | Texto encima de un botón agua |

### Estados de los sensores

Cada estado tiene un color para fondo oscuro y otro, más oscuro, para la tarjeta de sensor (fondo cal).

| Estado | Sobre oscuro | Sobre cal | Icono | Texto |
|---|---|---|---|---|
| `ok` | `#6cc24a` | `#367024` | check en círculo | En su punto |
| `vigilar` | `#e8b04a` | `#8a5d0c` | ojo | Vigilar |
| `alerta` | `#e5734a` | `#a63f18` | triángulo de aviso | Seco (o "Encharcado", "Helada"…) |

- El texto del estado es una o dos palabras, sin frases ("Seco", no "Alerta: seco, toca regar").
- Siempre icono de línea + texto, nunca solo color. **Nunca emojis.**
- Los iconos están en `iconos/` y usan `currentColor`: toman el color del texto.

### Contraste (WCAG)

Todas las combinaciones de uso pasan AA:

| Texto / fondo | Contraste |
|---|---|
| `bruma` sobre `noche` | 16,1 : 1 |
| `bruma_muted` sobre `noche` | 9,1 : 1 |
| `bruma_muted` sobre `panel` | 8,1 : 1 |
| `sobre_agua` sobre `agua` (botón) | 6,6 : 1 |
| `agua` sobre `noche` (enlace) | 6,6 : 1 |
| `alert` sobre `panel` | 5,5 : 1 |
| `tinta` sobre `cal` | 12,5 : 1 |
| `tinta_muted` sobre `cal` | 4,8 : 1 |
| `ok_cal` sobre `cal` | 4,7 : 1 |
| `warn_cal` sobre `cal` | 4,5 : 1 |
| `alert_cal` sobre `cal` | 4,9 : 1 |

## 3. Tipografía

Las tres son de Google Fonts:

```html
<link href="https://fonts.googleapis.com/css2?family=Familjen+Grotesk:wght@400..700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
```

| Familia | Uso | Pesos |
|---|---|---|
| **Familjen Grotesk** | Titulares y cifras de sensores | 600 |
| **Inter** | Texto, botones, formularios | 400, 500, 600 |
| **JetBrains Mono** | Solo etiquetas de sección en mayúsculas (`01 · TU PARCELA, EN 3D`). No se usa en tarjetas de sensor | 500 |

### Escala

| Token | Tamaño | Fuente | Uso |
|---|---|---|---|
| `3xl` | 56px / 3.5rem | Familjen 600, `letter-spacing:-0.04em`, `line-height:0.95` | Título de pantalla |
| `2xl` | 32px / 2rem | Familjen 600, `-0.04em` | Título de sección |
| `valor` | 64px / 4rem | Familjen 600, `-0.05em`, `line-height:0.9` | Cifra de la tarjeta de sensor (`41 %`) |
| `xl` | 22px / 1.4rem | Familjen 600, `-0.03em` | Cifra en tarjeta compacta, subtítulos |
| `lg` | 20px / 1.25rem | Inter 400 | Entradilla |
| `base` | 16px / 1rem | Inter 400, `line-height:1.6` | Texto normal |
| `sm` | 13px / 0.8125rem | Inter 400 | Texto de tarjeta |
| `xs` | 11px / 0.6875rem | Inter 400 | Notas al pie |

**Etiqueta (eyebrow):** JetBrains Mono 500, 12px, mayúsculas, `letter-spacing:0.08em`, color `agua`. Va encima de los títulos: `01 · TU PARCELA, EN 3D`.

Formato de números: coma decimal y espacio antes de la unidad (`23,4 °C`, `41 %`).

## 4. Botones

| Variante | Fondo | Texto | Borde | Hover |
|---|---|---|---|---|
| **Primario** | `agua` | `sobre_agua` | — | fondo `agua_hover` |
| **Secundario** | transparente | `bruma` | 1px `#e8eef066` | borde `bruma` |

- Forma: píldora (`border-radius: 999px`).
- Alto mínimo 48px (44px en el header, variante `--sm`). Relleno `1rem 1.4rem`.
- Texto: Inter 600, 16px.
- **Pulsado:** `scale(0.97)` en 160ms con `ease-out`. Nada más: sin sombras ni brillos.
- **Foco (teclado):** anillo de 2px `agua` a 3px del botón.
- **Desactivado:** opacidad 45%, sin animación.
- Un solo botón primario por pantalla o por grupo. Al lado, como mucho uno secundario.
- Texto en infinitivo o imperativo corto: "Ver demo", "Probar la demo", "Ver cómo funciona".

## 5. Tarjetas

### Tarjeta de sensor: "Surco"

Es la pieza principal de la app. Responde de un vistazo a tres preguntas: **cuánto hay ahora**, **si está bien** y **hacia dónde va**.

```
╭─────────────────────────────────╮
│ Humedad del suelo               │  ← Familjen 600, 19px
│ Sensor 14 · Olivar norte        │  ← Inter 13px, tinta_muted
│                                 │
│ 41 %              ✓ En su punto │  ← Familjen 600, 64px · Inter 500, 15px + icono
│ Sube 3 puntos en las últimas 6 h│  ← Inter 15px (lo importante en 500)
│ ╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱__/‾‾‾‾●   │  ← línea de 6 h sobre la franja del tempero
│ Hace 6 h   Tempero, 30–60 %  Ahora│ ← Inter 13px
╰─────────────────────────────────╯
```

- **Fondo:** `cal` (`#e9e3d8`), sin borde ni sombra.
- **Forma de hoja:** `border-radius: 20px 4px 34px 4px` (dos esquinas redondeadas, como la hoja del logo).
- **Cifra:** en `tinta` cuando está en su punto. En "vigilar" o "alerta" la cifra toma el color del estado.
- **Rango (tempero):** franja rayada a −45° (como las franjas del logo) en `ok_cal` al 30 %, con dos líneas discontinuas en los límites. Se llama "Tempero", no "óptimo".
- **Tendencia:** línea de 2px en `tinta` con las últimas 6 horas; el punto final lleva el color del estado. Debajo, una frase: "Sube 3 puntos en las últimas 6 horas".
- **Interacción:** al pasar el ratón por la gráfica, la cifra grande muestra el valor de esa hora y aparece una guía vertical. Al salir vuelve al valor actual.
- **Animación:** la línea se dibuja una vez al aparecer (900ms, ease-out). Con `prefers-reduced-motion`, sin animación.
- **Números:** `font-variant-numeric: tabular-nums` para que no bailen al actualizarse.

Web: HTML de `tokens.css` + `tilthSurco(tarjeta, {datos, rango, escala})` de `surco.js`.

Reflex:

```python
from marca.tokens import ESTADO, tarjeta_surco, surco_nombre, surco_sensor, surco_valor, surco_unidad, surco_estado, surco_tendencia, surco_eje, surco_svg

def tarjeta(nombre, sensor, valor, unidad, estado, tendencia, datos, rango, escala):
    e = ESTADO[estado]
    return rx.box(
        rx.text(nombre, style=surco_nombre),
        rx.text(sensor, style=surco_sensor),
        rx.hstack(
            rx.text(valor, rx.text.span(unidad, style=surco_unidad), style={**surco_valor, "color": e["color"] if estado != "ok" else None}),
            rx.hstack(rx.html(e["icono"]), rx.text(e["texto"]), style={**surco_estado, "color": e["color"]}),
            justify="between", align="baseline",
        ),
        rx.text(tendencia, style=surco_tendencia),
        rx.html(surco_svg(datos, rango, escala, estado)),
        rx.box(rx.text("Hace 6 h"), rx.text(f"Tempero, {rango[0]}–{rango[1]} {unidad}", color=ESTADO["ok"]["color"]), rx.text("Ahora"), style=surco_eje),
        style=tarjeta_surco,
    )
```

**Versión compacta (mapa y 3D):** la misma tarjeta a 13rem de ancho, cifra de 32px y gráfica de 40px de alto, sin frase de tendencia; el eje dice "Tempero, 30–60 %" y "Últimas 6 h". Es la que usa la parcela 3D de la landing.

### Panel o tarjeta grande

Fondo `panel`, borde 1px `linea`, radio 20px, relleno 24px. Para agrupar contenido sobre el fondo oscuro (listas, ajustes), no para los sensores.

### Avisos (notificaciones push)

Las notificaciones de Tilth siguen siempre el mismo patrón, para que se entiendan sin abrir la app:

| Parte | Contenido | Ejemplo |
|---|---|---|
| Título | La acción recomendada o el problema, en 2–3 palabras | **Riego recomendado** · **Temperatura alta** |
| Texto | Parcela · medida y valor · tendencia | Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h. |

- Tono serio y concreto: sin bromas ni exclamaciones (el humor es de la landing, no de la app).
- Siempre la cifra con su unidad y la tendencia de las últimas 6 h, igual que la tarjeta Surco.
- El icono de la app es la hoja verde sobre fondo noche.

## 6. Espaciado y radios

- Espaciado en múltiplos de 4px: 4, 8, 12, 16, 24, 32, 48, 64.
- Margen lateral de página: `clamp(1rem, 5vw, 5rem)`.
- Radios: 6px (inputs, chips), 20px (paneles), 999px (botones). La tarjeta de sensor usa la forma de hoja: `20px 4px 34px 4px`.

## 7. Movimiento

- Curva única para la interfaz: `cubic-bezier(0.23, 1, 0.32, 1)` (ease-out fuerte). Nunca `ease-in` en algo que aparece.
- Duraciones: 160ms al pulsar, 200ms tarjetas y tooltips, 300ms paneles y modales. Nada de interfaz por encima de 300ms.
- Las tarjetas aparecen desde `scale(0.95)` + opacidad 0, nunca desde `scale(0)`.
- Solo se animan `transform` y `opacity`.
- Respetar `prefers-reduced-motion`: sin desplazamientos, solo fundidos.
- Las animaciones grandes con scroll son de la landing; la app debe sentirse rápida.

## 8. Logotipo

| Archivo | Cuándo |
|---|---|
| `tilth-logo-fondo-oscuro.svg` | Sobre `noche`, `panel` o fotos oscuras |
| `tilth-logo-fondo-claro.svg` | Sobre `cal` o blanco |
| `tilth-simbolo.svg` | Espacios pequeños, favicon, avatar |
| `tilth-icono-app.svg` | Icono de app / PWA |

- La hoja siempre en `verde`. No cambiar su color, ni girarla, ni deformarla.
- Espacio libre alrededor: como mínimo el ancho de una franja de la hoja.
- Alto mínimo del logotipo completo: 24px en pantalla.
