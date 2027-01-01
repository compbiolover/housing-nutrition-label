---
name: Paint chip avenue
description: The HousingLabel.dev site as one street, with a painted house for every score.
colors:
  navy: "#1d3461"
  slate: "#2b4a86"
  accent-on-dark: "#f2b441"
  cta: "#b92d19"
  bg: "#edf2e8"
  map: "#cfdcc6"
  card: "#fffdf9"
  text: "#1a2440"
  muted: "#525d6e"
  border: "#b9c7b1"
  link: "#17567f"
  line: "#1d3461"
  sky: "#f2b441"
  sky-low: "#f8d48a"
  sun: "#d9402a"
  on-sky: "#1d3461"
  river: "#7fb0b8"
  p-energy: "#2f7d6d"
  p-durability: "#e8794f"
  p-environmental: "#7fb0b8"
  p-resilience: "#c9355f"
  p-infrastructure: "#f7d774"
  p-air-quality: "#3c62b5"
  p-noise: "#e9a5b0"
  p-walkability: "#6f8f3a"
  p-climate: "#8a4a9e"
  p-solar: "#ef9a2d"
  p-water: "#58b7a6"
  p-health: "#b9674a"
  p-socioeconomic: "#93a3b8"
  grade-a: "#16a34a"
  grade-b: "#84cc16"
  grade-c: "#eab308"
  grade-d: "#f97316"
  grade-f: "#dc2626"
  grade-ink: "#0f172a"
  white: "#ffffff"
typography:
  display:
    fontFamily: "Dela Gothic One, Archivo Black, sans-serif"
    fontSize: "clamp(2.6rem, 7.6vw, 6.5rem)"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Dela Gothic One, Archivo Black, sans-serif"
    fontSize: "clamp(1.7rem, 3vw, 2.5rem)"
    fontWeight: 400
    lineHeight: 1.12
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.3rem"
    fontWeight: 800
    lineHeight: 1.25
  body:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 800
    lineHeight: 1.1
    fontVariation: "'wdth' 62"
  code:
    fontFamily: "ui-monospace, SF Mono, Menlo, monospace"
    fontSize: "0.875rem"
    lineHeight: 1.55
rounded:
  radius: "2px"
  grade: "4px"
components:
  button-primary:
    backgroundColor: "{colors.cta}"
    textColor: "{colors.white}"
    rounded: "{rounded.radius}"
    padding: "0.6rem 1.2rem"
  button-secondary:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.radius}"
    padding: "0.6rem 0.8rem"
  input:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.radius}"
    padding: "0.6rem 0.8rem"
  house-tag:
    backgroundColor: "{colors.white}"
    textColor: "{colors.navy}"
    typography: "{typography.label}"
    padding: "0.35rem 0.4rem"
  grade-chip:
    backgroundColor: "{colors.grade-a}"
    textColor: "{colors.grade-ink}"
    rounded: "{rounded.grade}"
    height: "28px"
  grade-chip-f:
    backgroundColor: "{colors.grade-f}"
    textColor: "{colors.white}"
  card:
    backgroundColor: "{colors.card}"
    padding: "1.5rem"
  table-header:
    backgroundColor: "{colors.navy}"
    textColor: "{colors.white}"
    padding: "0.7rem 0.9rem"
---

# Design System: Paint chip avenue

## Overview

**Creative North Star: "Paint chip avenue"**

The site is one street. Every score is a house painted its own color, seen from the front along the foot of the sky and from above as a lot on a map. White tags under the houses carry the name and grade, the way a paint chip carries its color name.

Color comes in large flat fields, held together by heavy ink outlines. Place names and headings are set very large in a wide, heavy display face; everything meant to be read is plain Archivo. Dark mode is the same street at night, with the windows lit.

The Housing Nutrition Label itself is a separate, fixed design that stands on this street without taking on its colors or typeface.

**Key Characteristics:**
- A two-band sky with a round sun at the top of every page
- One paint color and one drawn house per dimension
- Flat fills, ink outlines, square corners
- Map linework for lots and tables
- A night version of every surface

## Colors

Full-strength house paint and sky over a pale sage map, all outlined in indigo ink. Tokens live in `docs/style.css` under the same names, except grades (`.grade-*` classes).

### Primary
- **Indigo Ink** (`navy`, `line`): `navy` fills the road, footer, table headers, and code blocks. `line` draws outlines and headings. They match by day and split at night, so choose by role.
- **Vermilion** (`cta`): primary buttons, the selected view, and native control accents. The sun is a brighter vermilion (`sun`) and never carries text.
- **Marigold** (`accent-on-dark`): links and focus rings on the ink, and text selection.

### Secondary
- **Skies** (`sky`, `sky-low`, `sun`): marigold by default. Other pages set a body class: `sky-blue`, `sky-coral`, `sky-lilac`, `sky-mint`, `sky-sage`, or `sky-pink`. At night they all become one indigo sky.
- **House paint** (`p-*`): one color per dimension, used for its house, its lot, and its key swatch.

### Tertiary
- **Grade scale** (`grade-a` to `grade-f`): green to red, always with the letter. A–D use dark letters (`grade-ink`); F uses white.

### Neutral
- **Map ground** (`map`, `bg`): the stronger sage for the lot plan, hover fills, and inline code; the paler one for the page.
- **Paper** (`card`), **text** (`text`), **quiet text** (`muted`), **hairline** (`border`), and **link blue** (`link`).

### Night values

| Token | Night | Token | Night |
|---|---|---|---|
| `navy` | `#0b132b` | `slate` | `#24356e` |
| `bg` | `#111a35` | `map` | `#26375f` |
| `card` | `#18233f` | `text` | `#e9ecf5` |
| `muted` | `#a9b4cc` | `border` | `#35456f` |
| `link` | `#8ec9e2` | `line` | `#b7c5e6` |
| `sky` | `#1a2859` | `sky-low` | `#2b3f80` |
| `sun` | `#465ca3` | `on-sky` | `#f8d48a` |
| `river` | `#3a6f8f` | | |

The drawings have three more variables: outline `--ln` (`#1d3461`, night `#0c1634`), window `--win` (`#fff`, night `#ffd75e`), and roof `--roof` (`#1d3461`, night `#4a62a8`). House paint, grades, and white tags do not change at night.

### Named Rules
**The One House, One Color Rule.** A dimension keeps its paint color everywhere its house or lot appears. Paint says which dimension it is; only the grade says how good it is.

**The Label Stands Alone Rule.** `.label-card` pins its own colors and system font. Site tokens must not restyle it.

## Typography

**Display Font:** Dela Gothic One, falling back to Archivo Black
**Body Font:** Archivo (variable weight and width), falling back to Helvetica Neue and Arial
**Mono Font:** the system monospace stack

The display face is wide and heavy, so it appears only at heading size, on scores in house tags, and on grade letters in the scale strip. Both faces are self-hosted in `docs/fonts/`.

### Hierarchy
- **Display** (400): page titles in the sky. A place name (`.place`) is larger still, sized to fill the width.
- **Headline** (400): section headings, with slightly opened word spacing.
- **Title** (800): Archivo subheadings.
- **Body** (400): running text, held to about 68ch. Ledes are 1.25rem.
- **Label** (800, condensed to 62% width): names on house tags.
- **Code** (400): code blocks and formulas.

Scores and table figures use tabular numerals.

## Layout

Skies, roads, and footers run the full width; reading content is centered in a 76rem column. Sections have 4rem of vertical padding, 2.25rem on phones. Documentation pages add a sticky 13rem contents column, which becomes a scrolling row at 900px.

On the home and score pages the label stands at the right, across sky, road, and map ground. It moves into the single column below 1240px. The navigation collapses to a menu at 1100px.

Wide things scroll inside their own box: tables in `.table-scroll`, and the home street on phones. The page itself never scrolls sideways.

## Elevation & Depth

Flat. Depth comes from overlap (sun behind houses, label over street), outlines, and changes of ground color. Only things that float over content, the address suggestions and the label's tooltip, have a soft shadow.

## Shapes

Corners are square, with a slight 2px radius on controls and 4px on grade chips. Outlines are 2px on containers and 3px on houses, tags, and the grade strip. Dashed lines mean a lot boundary or the road's center line. The sun is the one large circle.

Houses are drawn on an 88 × 240 grid and lots on a 120-wide grid, both with 3px rounded-join ink strokes. Each has one feature that identifies its dimension: solar panels, a water tank, a thermometer.

## Components

### Buttons
Solid and square. Primary buttons are vermilion with white text; secondary buttons are paper with a hairline border. On the road, the address field and its button share a 3px white frame. Unavailable buttons fade. Every focusable element gets a 3px outline: link blue on the page, marigold on the road and footer, `on-sky` on the sky.

### Inputs
Paper fill, hairline border, 2px radius, and a visible label above. On the road they stay white, day and night.

### Navigation
Set directly on the page's sky and sticky. Bold links; hover and the current page get a thick underline.

### Sky masthead
The page title over two bands of sky, with the repeating street (`frieze.svg`) at its foot and a thick ink line below. The home and score pages use individual houses instead.

### Street and house tags
A row of houses with white tags that share borders. Each links to its method, and lifts slightly on hover. On the score page they light up in turn when a home is scored.

### Dawn
The score page's one big moment. Before a home is scored it is not yet dawn (`body.predawn`): the night sky, dark windows, and a blank label standing where the finished one will. While a score is out the sun starts up and the blank's grades shimmer. When it lands the sky turns marigold, the city's name fills it, and the houses light up in turn. In dark mode the sky stays night and the moon rises. An error takes the label's place on the street.

### Lots
The same buildings from above, divided by dashed lines and grouped under named streets. The river separates neighborhood context, which counts toward neither headline grade.

### Grade chips
A letter on its grade color. The home page shows the full scale as one five-step paint strip. When the year built is a guess and the Building grade depends on it, the chip shows the range ("D–F") in white on gray (`#64748b`), because no single grade color would be true.

### Cards and method chips
Paper with a 2px outline. Each method section pairs a panel of the dimension's paint, with its house, and the text beside it; on phones the panel moves to the top.

### Notes
Outlined boxes in pale blue, or pale yellow for a warning (`.insight`, `.insight.warn`).

### Tables
Ink header, 2px outline, hairline rows.

### Charts
Coverage charts use one blue series against gray and a sequential tier scale, defined in `scripts/build_coverage.py`. House paint is not used for data. Each chart is drawn twice; phones get their own drawing with labels above the marks.

### The label card
A nutrition-facts panel: paper, one 2px frame, rules of different weights, and color mainly from the grades. Each headline grade is the heading of its own scores: closed, it names the lowest and highest; opened, each score is one line. The building starts open. Cost, the key, and the disclaimer fold under a line that states their point. A row carries a note only for weak data or a county or national fallback. Everything but the rows prints open. Its styles are in `docs/label-core.css`.

## Do's and Don'ts

### Do:
- **Do** use `line` for outlines and headings and `navy` for dark fills, so both work at night.
- **Do** give each page one sky class and take text on it from `on-sky`.
- **Do** change houses in `scripts/build_street.py` and rerun it; keep its `PAINT` values equal to the `p-*` tokens.
- **Do** change coverage charts in `scripts/build_coverage.py`, including the phone version.
- **Do** show the letter with every grade color.
- **Do** round a house tag's score down, so 79.6 (a B) never reads as 80 (an A).
- **Do** check light, dark, phone, and print; reduced motion must still show everything.

### Don't:
- **Don't** let site tokens or fonts restyle `.label-card`.
- **Don't** use a dimension's paint to suggest a good or bad score.
- **Don't** set paragraphs in the display face.
- **Don't** add shadows to cards, houses, or sections.
- **Don't** shrink a desktop chart to fit a phone.
