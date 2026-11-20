# Tilth · La tierra, en su punto

Proyecto del equipo **Los Minions** para el **II Reto Agrotech 2026** (Granada).

Tilth es una aplicación web de monitorización de sensores de suelo, clima y luz en tiempo real. Avisa al agricultor de cuándo regar, cuándo esperar y cuándo algo se sale de su punto.

> *Tilth* (/tɪlθ/): en inglés, el estado de la tierra labrada cuando está lista para sembrar: suelta, húmeda en su justa medida, viva. En español, **tempero**.

## Estructura

```
.
├── landing/            Landing de presentación (prototipo HTML)
│   ├── index.html
│   └── media/          Vídeo e imágenes que usa la landing
├── marca/              Ficha de diseño (DESIGN.md + ficha-diseno.html), tokens y logotipos
├── originales/         Vídeo y foto originales de los que salen los recursos del hero
├── LICENSE             GNU GPL v3
└── README.md
```

## Landing

La landing es un prototipo en un solo `index.html`, con *scrollytelling*:

1. **Hero:** el logo es una ventana a la tierra. Al hacer scroll, el vídeo avanza y la cámara sube hasta Sierra Nevada.
2. **El nombre:** explicación de *tilth*. La hoja del logo pasa por varias tierras hasta quedarse en verde.
3. **«Si el suelo hablara…»:** maqueta 3D de una finca simulada (olivar, almendros, aguacates, maíz, tierra labrada y una finca seca) en three.js.
   - Al pasar el ratón por una parcela, se levanta y muestra su lectura; al hacer clic, sube girando 180° y abre un panel con humedad, temperatura y luz.
   - Al hacer scroll, la cámara pasa a vista cenital y la finca se convierte en un mapa de humedad con la cifra de cada parcela. Aparece el remate *«ahora lo hace.»* y cada parcela "habla" con un bocadillo (una de ellas encharcada, otra seca).
4. **Y si se queja, te avisa:** el bocadillo de la finca seca vuela hasta un iPhone 17 Pro y se convierte en una notificación real de la app, sobre una pantalla de bloqueo de iOS 26.
5. **Cierre:** el lema y los botones para probar la demo y ver el código.

Cada paso entre secciones tiene su propia transición, y el scroll se para en cada pantalla completa (también en la vista de datos y en la del móvil).

### Ejecutarla en local

El vídeo del hero se carga entero para poder avanzar y retroceder fotograma a fotograma, así que hay que abrirla desde un servidor local (no con doble clic):

```bash
cd landing
python3 -m http.server 8000
# abrir http://localhost:8000
```

### Dependencias (por CDN)

- [GSAP 3.12 + ScrollTrigger](https://gsap.com/) para las animaciones de scroll
- [three.js r128](https://threejs.org/) para la maqueta 3D (todo el modelado está hecho en código, sin modelos externos)
- Google Fonts: Familjen Grotesk, Inter, JetBrains Mono e Instrument Serif (cursiva, solo para la frase «Si el suelo hablara…» y los bocadillos)

### Ajustes rápidos (en `index.html`)

| Qué | Dónde |
|---|---|
| Puntos donde se para el scroll | `snapPts()` |
| Cuánto cuesta salir de cada pantalla | `UMBRAL_BAJAR` / `UMBRAL_SUBIR` |
| Recorrido extra de "El nombre" | `--hold` (CSS, `120vh`) |
| Ritmo de la hoja de tierras | `STEPS` |
| Fincas de la maqueta (posición y tamaño) | `FINCAS` |
| Lecturas de cada parcela (panel y mapa de humedad) | `LECTURAS` |
| Frase que "dice" cada parcela | `DICE` |
| Texto de las notificaciones del iPhone | HTML de `#aviso` y `#vuelo` |

### Recursos de terceros

- `landing/media/iphone.png`: marco del iPhone 17 Pro de [Apple Design Resources](https://developer.apple.com/design/resources/) (*Product Bezels*), usado para mostrar la app según los términos de Apple.
- Iconos de estado y de la pantalla de bloqueo: [Tabler Icons](https://tabler.io/icons) (MIT).

## Marca

La guía completa para el frontend está en [`marca/DESIGN.md`](marca/DESIGN.md), y en visual en `marca/ficha-diseno.html`. Los valores están listos para usar en `marca/tokens.css`, `marca/tokens.py` (Reflex) y `marca/tokens.json`.

| Token | Color | Uso |
|---|---|---|
| Noche | `#0e1215` | Fondo principal |
| Cal | `#e9e3d8` | Fondo de la intro y de "El nombre" |
| Verde | `#6cc24a` | Hoja del logo, acentos |
| Agua | `#4fa3c7` | Botones y enlaces |
| Bruma | `#e8eef0` | Texto sobre fondo oscuro |
| Seco | `#e5734a` | Alertas |

Tipografías: **Familjen Grotesk** (titulares), **Inter** (texto) y **JetBrains Mono** (etiquetas y datos).

## Licencia

Código abierto bajo la [GNU General Public License v3.0](LICENSE).
