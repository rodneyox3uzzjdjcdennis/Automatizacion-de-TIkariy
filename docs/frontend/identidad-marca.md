# Identidad de marca de Tikariy

Sacada de https://tikariy.co el 07/12/2026: CSS del sitio (Next.js + Tailwind), logo, favicon e imagen principal.

## Logo

- `https://tikariy.co/images/tikariy-logo.png` (2709×435). Va a la izquierda un planeta turquesa con una "T" blanca y una "K" junto a un punto naranja, rodeado de un anillo naranja y estrellas. A la derecha va la palabra TIKARIY en letras redondeadas y gruesas, cada una de un color.
- Ícono: `https://tikariy.co/images/favicon.png` (2048×2048). Es la "TK" turquesa con un punto naranja. Sirve de favicon y de logo pequeño.
- Lema: **"Tikariy · Tierra de niños."**

## Colores

### Los del logo

| Uso | Hex | Dónde aparece |
|---|---|---|
| Turquesa | `#3eafbd` / `#3eb0be` | "T", "I" y el planeta. Es el color más usado del sitio (91 veces en la portada) |
| Mostaza | `#edae4e` | "K", "A", el anillo y las estrellas |
| Verde lima | `#92bf01` | "R", "I" |
| Morado | `#722c8d` | "Y" |

### Los del sitio

| Token | Hex | Uso |
|---|---|---|
| `brand-500` (naranja) | `#ed7620` | `theme-color` del navegador y botones de acción. `--primary`/`--ring` usan `#f87116` |
| `accent-500` (turquesa) | `#3eb0be` | Enlaces, insignias, fondos de sección |
| `velvet-orchid-600` (morado) | `#7d309c` | Detalles secundarios |
| Verde | `#4fa259` | Acentos (precios o ahorro) |
| WhatsApp | `#25d366` | Solo el botón de WhatsApp |

Escalas completas que define el CSS:

- Naranja `brand`: 50 `#fef7ee`, 100 `#fdedd6`, 200 `#fad6ac`, 300 `#f6b978`, 400 `#f19342`, **500 `#ed7620`**, 600 `#de5c14`, 700 `#b84513`, 800 `#933817`, 900 `#773016`, 950 `#401609`.
- Turquesa `accent`: 50 `#e6f6f8`, 100 `#cdecef`, 200 `#a3d9de`, 300 `#79c6ce`, 400 `#58b9c5`, **500 `#3eb0be`**, 600 `#3498a5`, 700 `#2c7f8b`, 800 `#246671`, 900 `#1b4d57`.
- Morado `velvet-orchid`: 200 `#d8b1e7`, 300 `#c48adb`, 600 `#7d309c`, 700 `#5e2475`, 900 `#1f0c27`.

### Neutros cálidos

El gris del sitio no es frío: tira a crema y café.

| Hex | Uso |
|---|---|
| `#f7f5f2` | Fondo de secciones |
| `#f0ede8`, `#e8e4de`, `#e6decc` | Fondos y degradados suaves |
| `#8c8680` | Texto terciario |
| `#5a5550` | Texto secundario |
| `#2d2d2d`, `#1b1b1f`, `#3f3d45` | Texto principal |
| `rgba(45,45,45,0.07)` | Bordes finos |

### Contraste (importante para el dashboard)

El turquesa `#3eb0be` y el naranja `#ed7620` sobre blanco **no llegan a 4.5:1**, así que no sirven para texto pequeño. Para texto usar `accent-700 #2c7f8b` o `brand-700 #b84513`. Los tonos 500 quedan para fondos de botones grandes, íconos, barras y rellenos.

## Tipografía

| Familia | Papel en el sitio | Pesos |
|---|---|---|
| **Poppins** | `font-display`: títulos, botones y casi toda la interfaz (99 usos) | 300–700 |
| **Fredoka** | `font-sans`: fuente base, redondeada y amable | 300–700 |
| **Luckiest Guy** | Piezas promocionales con letras gruesas tipo cómic | 400 |

Todas son de Google Fonts. Tamaños comunes: texto entre 14 y 16 px, etiquetas de 10 a 11.5 px en mayúsculas, títulos entre 36 y 60 px en `font-black`/`font-extrabold`.

## Forma y estilo

- **Todo redondeado:** píldoras (`rounded-full`, la clase más usada), tarjetas de 24 a 28 px (`rounded-3xl`, `rounded-[28px]`), elementos menores de 10 a 14 px. El radio base es 8 px.
- Sombras suaves (`shadow-sm`) y bordes casi invisibles.
- Fotos cálidas y luminosas de niños jugando con material de madera o de colores. Encima van garabatos a mano: soles, estrellas, corazones, líneas punteadas y manchas orgánicas turquesa y amarillas.
- Etiquetas en mayúsculas pequeñas ("DIDÁCTICOS", "DEPORTIVOS", "COTIZAR").
- Hay tema oscuro definido (fondo `#020817`), pero el sitio se ve en claro.

## Tono

- Cálido, cercano y con propósito: "Aprendizaje a través del juego", "Productos didácticos diseñados con amor", "Forjar el futuro a través del juego".
- Trata de tú: "Explora", "Cotiza", "Pregunta por tu beneficio".
- Tiene dos públicos. **Instituciones** ("Tikariy, tu aliado estratégico en proyectos de educación", "Cotizaciones rápidas, descuentos al por mayor") y **padres** ("Ventas por unidad, asesoría personalizada").
- Se apoya en cifras: "+4.500 familias", "500+ instituciones equipadas", "15 años de experiencia", "100% garantía de calidad".
- Valores: impacto social, comercio justo colombiano, piezas con alma, respaldo local (.co, Bogotá).

## Cómo aplicarla al dashboard (propuesta)

Es una herramienta de trabajo con tablas y cifras, así que conviene la versión sobria de la marca:

- **Interfaz en Poppins**, con `font-variant-numeric: tabular-nums` en cifras y tablas. Fredoka solo en el nombre de la app o en encabezados grandes. Luckiest Guy no se usa.
- **Turquesa como color principal** de navegación y selección, igual que en el sitio. **Naranja solo para la acción principal** ("Nos presentamos", "Cotizar").
- Fondo `#f7f5f2` con tarjetas blancas de radio 16 a 24 px y bordes `rgba(45,45,45,0.07)`.
- Veredictos del cotejo, cada uno con su texto al lado (no depender solo del color):
  - Alto: verde `#4fa259`.
  - Parcial: mostaza `#edae4e`.
  - Bajo: gris cálido `#8c8680`.
- El morado y el lima quedan para algún detalle puntual, sin usarlos como colores de estado.
- Ícono "TK" como favicon y en la barra lateral.
