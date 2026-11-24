# Tilth · Ficha de diseño

Guía para el frontend de la app. Si hay dudas, manda lo que se ve en la landing (`landing/index.html`): esta ficha sale de ella.

El estilo parte de **INVERSA** (ficha de Refero Styles, `inversa-8a6dc9c8`; web original: https://inversa.com): fondo casi negro con un toque oliva, texto crema, todo plano, etiquetas en una grotesca con carácter y un único punto de color. En Tilth ese punto de color es la hoja del logo.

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

- **Oscuro por defecto.** La app se usa sobre fondo `noche`. El claro (`cal`) es para secciones de marca, tarjetas de sensor, impresión o documentos.
- **Un solo color de marca: la hoja.** Botones, enlaces y etiquetas van en crema y gris cálido. El `verde` es la hoja y el estado "en su punto"; el `rio` (azul) es solo para el agua en los datos. Ninguno de los dos es un botón.
- **Plano.** Sin sombras ni brillos. La profundidad sale del contraste entre `noche`, `panel` y `panel_2`.
- **Dos voces: Inter para el contenido y Bricolage Grotesque para la interfaz.** Botones, etiquetas, metadatos y unidades en Bricolage Grotesque, siempre en minúsculas normales (nada de mayúsculas con espaciado); titulares, cifras y texto en Inter. Antes era JetBrains Mono: se cambió porque se veía genérica y "muy IA".
- **Los datos mandan.** Las cifras van grandes, en Inter fina (400); la unidad, más pequeña y en gris.
- **Nada de palabras resaltadas** en otro color o tipo dentro de un titular.
- **Fotos con su color original**, sin filtros fríos ni virados.

## 2. Color

### Superficies y texto

| Token | Hex | Uso |
|---|---|---|
| `noche` | `#13140e` | Fondo principal. Negro con un toque oliva; nunca `#000` |
| `panel` | `#1b1c15` | Tarjetas y paneles |
| `panel_2` | `#24251c` | Tarjeta elevada, fila en hover |
| `linea` | `#33342b` | Bordes y separadores (1px) |
| `cal` | `#f4f3e8` | Fondo claro, tarjetas Surco y globos |
| `bruma` | `#f4f3e8` | Texto principal sobre oscuro (crema, no blanco) |
| `bruma_muted` | `#a3a297` | Texto secundario, etiquetas y antetítulos sobre oscuro |
| `tinta` | `#13140e` | Texto principal sobre cal |
| `tinta_muted` | `#5e5d55` | Texto secundario sobre cal |

### Marca, acción y datos

| Token | Hex | Uso |
|---|---|---|
| `verde` | `#6cc24a` | Hoja del logo. Único color de marca |
| `accion` | `#f4f3e8` | Botón principal sobre oscuro (crema) |
| `accion_hover` | `#ffffff` | Hover del botón principal |
| `sobre_accion` | `#13140e` | Texto encima del botón principal |
| `rio` | `#4fa3c7` | Agua en los datos: encharcado, balsas, acequias. Nunca en botones |

Sobre fondo `cal` el botón principal se invierte: fondo `tinta`, texto `cal`.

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
| `bruma` sobre `noche` | 16,6 : 1 |
| `bruma_muted` sobre `noche` | 7,2 : 1 |
| `bruma_muted` sobre `panel` | 6,7 : 1 |
| `sobre_accion` sobre `accion` (botón) | 16,6 : 1 |
| `verde` sobre `noche` | 8,3 : 1 |
| `rio` sobre `noche` | 6,5 : 1 |
| `alert` sobre `panel` | 5,6 : 1 |
| `tinta` sobre `cal` | 16,6 : 1 |
| `tinta_muted` sobre `cal` | 5,9 : 1 |
| `ok_cal` sobre `cal` | 5,4 : 1 |
| `warn_cal` sobre `cal` | 5,2 : 1 |
| `alert_cal` sobre `cal` | 5,6 : 1 |

## 3. Tipografía

Dos familias, de Google Fonts:

```html
<link href="https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,400..600;1,14..32,300..400&family=Bricolage+Grotesque:opsz,wght@12..96,300..700&display=swap" rel="stylesheet">
```

| Familia | Uso | Pesos |
|---|---|---|
| **Inter** | Titulares, cifras, texto. En tamaños grandes el navegador usa su versión Display (eje `opsz`) | 400 titulares y cifras · 500 nombres · 300 cursiva para los globos |
| **Bricolage Grotesque** | Botones, etiquetas, metadatos, IDs, unidades en tarjetas, estados. En minúsculas normales | 400, 500, 600 |

Titulares y cifras van en **peso 400** con `letter-spacing:-0.03em`: la fuerza sale del tamaño, no del grosor.

### Escala

| Token | Tamaño | Fuente | Uso |
|---|---|---|---|
| `3xl` | 56px / 3.5rem | Inter 400, `-0.03em`, `line-height:0.9` | Título de pantalla |
| `2xl` | 32px / 2rem | Inter 400, `-0.03em` | Título de sección |
| `valor` | 64px / 4rem | Inter 400, `-0.04em`, `line-height:0.9` | Cifra de la tarjeta de sensor (`41 %`) |
| `xl` | 22px / 1.4rem | Inter 400, `-0.03em` | Cifra en tarjeta compacta, subtítulos |
| `lg` | 18px / 1.125rem | Inter 400, `line-height:1.62` | Entradilla |
| `base` | 16px / 1rem | Inter 400, `line-height:1.6` | Texto normal |
| `sm` | 15px / 0.9375rem | Bricolage Grotesque 600 | Botones |
| `xs` | 14px / 0.875rem | Bricolage Grotesque 400–500 | Etiquetas, sensor, eje de la gráfica, estados |

**Etiqueta (eyebrow):** Bricolage Grotesque 500, 14px, en minúsculas normales, color `bruma_muted`. Va encima de los títulos: `01 · Tu parcela, en 3D`.

**Lo que piensa el suelo:** Inter 300 en cursiva. Es la voz de las parcelas («Si el suelo hablara…», los globos). La respuesta («ahora lo hace.») va en Inter recta.

Formato de números: coma decimal y espacio antes de la unidad (`23,4 °C`, `41 %`).

## 4. Botones

| Variante | Fondo | Texto | Borde | Hover |
|---|---|---|---|---|
| **Primario** (sobre oscuro) | `accion` (crema) | `sobre_accion` | — | fondo `accion_hover` |
| **Primario** (sobre cal) | `tinta` | `cal` | — | fondo `#2b2b24` |
| **Secundario** | transparente | `bruma` (o `tinta` sobre cal) | 1px `#f4f3e866` (`#13140e44` sobre cal) | borde del color del texto |

- Forma: esquinas de **3,6px**, como todo lo demás.
- Alto mínimo 48px (44px en el header, variante `--sm`). Relleno `1rem 1.4rem`.
- Texto: Bricolage Grotesque 600, 15px, en minúsculas normales.
- **Pulsado:** `scale(0.97)` en 160ms con `ease-out`. Nada más: sin sombras ni brillos.
- **Foco (teclado):** anillo de 2px del color del texto a 3px del botón.
- **Desactivado:** opacidad 45%, sin animación.
- Un solo botón primario por pantalla o por grupo. Al lado, como mucho uno secundario.
- Texto en infinitivo o imperativo corto: "Ver demo", "Probar la demo", "Ver cómo funciona".

## 5. Tarjetas

### Tarjeta de sensor: "Surco"

Es la pieza principal de la app. Responde de un vistazo a tres preguntas: **cuánto hay ahora**, **si está bien** y **hacia dónde va**.

```
┌─────────────────────────────────┐
│ Humedad del suelo               │  ← Inter 500, 19px
│ Sensor 14 · Olivar norte        │  ← Bricolage Grotesque 14px, tinta_muted
│                                 │
│ 41 %              ✓ En su punto │  ← Inter 400, 64px · Bricolage 500, 14px + icono
│ Sube 3 puntos en las últimas 6 h│  ← Inter 15px (lo importante en 500)
│ ╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱╱__/‾‾‾‾●   │  ← línea de 6 h sobre la franja del tempero
│ Hace 6 h   Tempero, 30–60 %  Ahora│ ← Bricolage Grotesque 14px
└─────────────────────────────────┘
```

- **Fondo:** `cal` (`#f4f3e8`), sin borde ni sombra.
- **Forma:** esquinas de 3,6px, como botones y paneles.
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

Fondo `panel`, borde 1px `linea`, radio 3,6px, relleno 24px, sin sombra. Para agrupar contenido sobre el fondo oscuro (listas, ajustes), no para los sensores.

### Globo de pensamiento

Lo que "piensa" una parcela, encima de su cifra en el mapa de humedad: «Tengo una sed que no veas.»

- Píldora `cal` (radio 999px; es la única excepción a los 3,6px) con dos burbujas debajo, de 8px y 5px, como en un cómic.
- Texto: Inter 300 en cursiva, 15px, `tinta`.
- Una frase corta, con humor. Es tono de landing: en la app los avisos son serios (ver abajo).

Web: `<q class="tilth-globo">…</q>` de `tokens.css`. Reflex: estilo `globo` de `tokens.py`.

### Avisos (notificaciones push)

Las notificaciones de Tilth siguen siempre el mismo patrón, para que se entiendan sin abrir la app:

| Parte | Contenido | Ejemplo |
|---|---|---|
| Título | La acción recomendada o el problema, en 2–3 palabras | **Riego recomendado** · **Temperatura alta** |
| Texto | Parcela · medida y valor · tendencia | Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h. |

- Tono serio y concreto: sin bromas ni exclamaciones (el humor es de la landing, no de la app).
- Siempre la cifra con su unidad y la tendencia de las últimas 6 h, igual que la tarjeta Surco.
- El icono de la app es la hoja verde sobre fondo noche.
- En la landing, el globo de la finca seca vuela hasta el móvil y se convierte en esta notificación: la frase con humor se vuelve un aviso serio.

## 6. Espaciado y radios

- Espaciado en múltiplos de 4px: 4, 8, 12, 16, 24, 32, 48, 64.
- Margen lateral de página: `clamp(1rem, 5vw, 5rem)`.
- Radios: **3,6px en todo** (botones, tarjetas, paneles, inputs, etiquetas). Solo los globos de pensamiento son píldora.
- Sin sombras.

## 7. Movimiento

- Curva única para la interfaz: `cubic-bezier(0.23, 1, 0.32, 1)` (ease-out fuerte). Nunca `ease-in` en algo que aparece.
- Duraciones: 160ms al pulsar, 200ms tarjetas y tooltips, 300ms paneles y modales. Nada de interfaz por encima de 300ms.
- Las tarjetas aparecen desde `scale(0.95)` + opacidad 0, nunca desde `scale(0)`.
- Solo se animan `transform` y `opacity`.
- Respetar `prefers-reduced-motion`: sin desplazamientos, solo fundidos.
- Las animaciones grandes con scroll son de la landing; la app debe sentirse rápida.
- En la landing el scroll es suave (Lenis) y continuo, con dos paradas suaves en la finca. La secuencia del aviso en el móvil va por tiempo (2,2 s), no por scroll.

## 8. Logotipo

| Archivo | Cuándo |
|---|---|
| `tilth-logo-fondo-oscuro.svg` | Sobre `noche`, `panel` o fotos oscuras |
| `tilth-logo-fondo-claro.svg` | Sobre `cal` o blanco |
| `tilth-simbolo.svg` | Espacios pequeños, favicon, avatar |
| `tilth-icono-app.svg` | Icono de app / PWA |

- La palabra «Tilth» está en Inter Display Medium, con espaciado de −0,03em, convertida a trazos (no hace falta tener la fuente).
- La hoja siempre en `verde`. No cambiar su color, ni girarla, ni deformarla.
- Espacio libre alrededor: como mínimo el ancho de una franja de la hoja.
- Alto mínimo del logotipo completo: 24px en pantalla.
