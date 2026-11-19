# Tilth · Ficha de diseño

Guía para el frontend de la app. Si hay dudas, manda lo que se ve en la landing (`landing/index.html`): esta ficha sale de ella.

Archivos de esta carpeta:

| Archivo | Para qué |
|---|---|
| `DESIGN.md` | Esta guía |
| `ficha-diseno.html` | La misma guía en visual: colores, tipos, botones y tarjetas. Abrir en el navegador |
| `tokens.css` | Variables CSS y clases base (`.tilth-btn`, `.tilth-sensor`…) |
| `tokens.py` | Los mismos valores para Reflex, con estilos de botón y tarjeta listos |
| `tokens.json` | Los mismos valores en JSON, para cualquier otra herramienta |
| `tilth-logo-*.svg`, `tilth-simbolo.svg`, `tilth-icono-app.svg` | Logotipo |

---

## 1. Principios

- **Oscuro por defecto.** La app se usa sobre fondo `noche`. El claro (`cal`) es para secciones de marca, impresión o documentos.
- **Un color de acción.** Todo lo que se pulsa es `agua`. El `verde` es la marca y el estado "en su punto", no un botón.
- **Los datos mandan.** Las cifras van grandes y en Familjen Grotesk; la unidad y el ID del sensor, pequeños y en mono.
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

| Token | Hex | Significado | Texto de ejemplo |
|---|---|---|---|
| `ok` | `#6cc24a` | Dentro de rango | ● En su punto |
| `warn` | `#e8b04a` | Cerca del límite | ● Vigilar |
| `alert` | `#e5734a` | Fuera de rango | ● Alerta: seco |

El estado nunca va solo con el color: siempre punto + texto, para que se entienda también sin distinguir colores.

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

## 3. Tipografía

Las tres son de Google Fonts:

```html
<link href="https://fonts.googleapis.com/css2?family=Familjen+Grotesk:wght@400..700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
```

| Familia | Uso | Pesos |
|---|---|---|
| **Familjen Grotesk** | Titulares y cifras de sensores | 600 |
| **Inter** | Texto, botones, formularios | 400, 500, 600 |
| **JetBrains Mono** | Etiquetas en mayúsculas, IDs de sensor, unidades, fechas | 400, 500 |

### Escala

| Token | Tamaño | Fuente | Uso |
|---|---|---|---|
| `3xl` | 56px / 3.5rem | Familjen 600, `letter-spacing:-0.04em`, `line-height:0.95` | Título de pantalla |
| `2xl` | 32px / 2rem | Familjen 600, `-0.04em` | Título de sección |
| `xl` | 22px / 1.4rem | Familjen 600, `-0.03em` | Valor de un sensor (`41 %`) |
| `lg` | 20px / 1.25rem | Inter 400 | Entradilla |
| `base` | 16px / 1rem | Inter 400, `line-height:1.6` | Texto normal |
| `sm` | 13px / 0.8125rem | Inter 400 | Texto de tarjeta |
| `xs` | 11px / 0.6875rem | JetBrains Mono 400 / Inter 600 | ID de sensor / texto de estado |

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

**Tarjeta de sensor** (como en la parcela 3D de la landing):

```
┌──────────────────────┐
│ SNS-014 · Suelo      │  ← mono 11px, bruma_muted
│ 41 %                 │  ← Familjen 600, 22px
│ ● En su punto        │  ← Inter 600, 11px, color del estado
└──────────────────────┘
```

- Fondo `#0e1215cc` con `backdrop-filter: blur(6px)` si va encima del mapa o el 3D; fondo `panel` si va en una lista.
- Borde 1px `#e8eef033`, radio 10px, relleno `0.45rem 0.65rem`.

**Panel o tarjeta grande:** fondo `panel`, borde 1px `linea`, radio 20px, relleno 24px.

## 6. Espaciado y radios

- Espaciado en múltiplos de 4px: 4, 8, 12, 16, 24, 32, 48, 64.
- Margen lateral de página: `clamp(1rem, 5vw, 5rem)`.
- Radios: 6px (inputs, chips), 10px (tarjeta de sensor), 20px (paneles), 999px (botones).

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
