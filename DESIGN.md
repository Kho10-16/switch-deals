---
version: alpha
name: Canted Carousel
description: "A black-room iOS style for a carousel designer: a pure black canvas, a wall of paper-white collage cards canted 16° and fading into the dark, neutral SF Pro in white and two greys, tiny expanded-width caps for labels, and exactly one kind of action — a solid white capsule. There is no accent hue; all colour comes from the photographs, which also become the data marks."
colors:
  primary: "#FFFFFF"
  accent: "#FFFFFF"
  dark:
    canvas: "#000000"
    surface: "#1C1C1E"
    raised: "#2A2A2D"
    hairline: "#FFFFFF1A"
    ghost: "#FFFFFF0D"
    text: "#FFFFFF"
    body: "#FFFFFFC7"
    secondary: "#A1A1A6"
    tertiary: "#6C6C70"
    paper: "#FFFFFF"
    cream: "#F3EEE4"
    ink: "#0B0B0C"
typography:
  display: { fontFamily: SF Pro, fontSize: 34px, fontWeight: 700, lineHeight: 1.1, letterSpacing: -0.8px }
  hero: { fontFamily: SF Pro, fontSize: 30px, fontWeight: 600, lineHeight: 1.15, letterSpacing: -0.6px }
  figure: { fontFamily: SF Pro, fontSize: 68px, fontWeight: 600, lineHeight: 1.0, letterSpacing: -2.4px }
  section: { fontFamily: SF Pro, fontSize: 21px, fontWeight: 600, lineHeight: 1.2, letterSpacing: -0.3px }
  row-title: { fontFamily: SF Pro, fontSize: 16.5px, fontWeight: 500, lineHeight: 1.25 }
  body: { fontFamily: SF Pro, fontSize: 16.5px, fontWeight: 400, lineHeight: 1.4 }
  meta: { fontFamily: SF Pro, fontSize: 13px, fontWeight: 400, lineHeight: 1.3 }
  pill: { fontFamily: SF Pro, fontSize: 17px, fontWeight: 600, lineHeight: 1.0 }
  eyebrow: { fontFamily: SF Pro Expanded, fontSize: 10.5px, fontWeight: 500, lineHeight: 1.0, letterSpacing: 1.1px }
  index: { fontFamily: SF Pro Expanded, fontSize: 10px, fontWeight: 600, lineHeight: 1.0 }
  caption-serif: { fontFamily: New York, fontSize: 30px, fontWeight: 400, lineHeight: 0.95, fontStyle: italic }
  tab: { fontFamily: SF Pro, fontSize: 10.5px, fontWeight: 500, lineHeight: 1.0 }
rounded:
  slice: 7px
  thumb: 8px
  row: 16px
  tile: 18px
  template: 20px
  wall-card: 24px
  panel: 26px
  pill: 9999px
spacing:
  margin: 20px
  panel-padding: 14px
  row-gap: 8px
  grid-gap: 12px
  wall-gap: 16px
  slice-gap: 3px
  section-gap: 30px
  pill-height: 54px
  row-height: 62px
  tab-height: 62px
---

# Design System: Canted Carousel (iOS)

All dimensions are iOS points (front matter writes `px`; 1px = 1pt). Reference device: iPhone 17 Pro, 402pt wide. Dark only.

## 1. Visual Theme & Atmosphere

Canted Carousel is a darkroom with the lights off and a table of prints tilted toward you. The canvas is true black (`#000000`) — not charcoal — so the phone's edge disappears and the only objects in the room are **sheets of paper**: white or cream collage cards with photographs set inside generous borders. Everything else is either a quiet graphite slab (`#1C1C1E`) or white type.

The signature move is **the canted wall**: on the opening screen, five columns of 172×268pt template cards are rotated 16° clockwise as one sheet, columns staggered up and down, cropped by the screen edges, and dissolved into black from about 40% to 70% of the height. The copy sits on the black, never on the photos.

The second idea is **the seam**. The product makes carousels that are really one long image, so the system keeps showing a single picture cut into slices: three 4:5 slices with 3pt gaps on a featured card, a five-frame paper strip in the editor with dashed seam lines, and — the playful part — a retention chart whose seven bars are slices of the same panorama, each cropped to how many viewers were still swiping.

There is **no accent colour**. White is the action colour, greys carry hierarchy, and every hue on screen belongs to a photograph.

**Key Characteristics:**
- True black canvas; graphite `#1C1C1E` slabs, no borders or shadows
- One action style: solid white capsule, 54pt tall, ink label
- Expanded-width small caps (10–11.5pt, +1.1 tracking) for eyebrows and frame numbers `01`–`07`
- Photos are the only colour; they double as chart fills

## 2. Color Palette & Roles

### Room
- **Canvas** `#000000`: every screen background, and the colour the wall fades into.
- **Surface** `#1C1C1E`: panels, option rows, stat tiles, circular icon buttons, tab capsule, unselected chips.
- **Raised** `#2A2A2D`: the selected option row only.
- **Hairline** white 10% at 0.5pt: only on floating chrome (tab capsule, circle buttons).
- **Ghost** white 5%: empty chart columns behind the photo bars.

### Type
- **Text** `#FFFFFF`: headlines, figures, row titles, selected tab.
- **Body** white 78%: the single paragraph under a hero headline.
- **Secondary** `#A1A1A6`: eyebrows, meta lines, deltas, unselected labels.
- **Tertiary** `#6C6C70`: inactive tab glyphs, frame numbers that aren't current.

### Paper
- **Paper** `#FFFFFF` and **Cream** `#F3EEE4`: template card stock and the editor strip. Also the fill of every primary action, selected chip and badge.
- **Ink** `#0B0B0C`: text and glyphs on any white or cream fill; dashed selection outline on paper.

## 3. Typography & Hierarchy

| Role | Font | Size | Weight | Tracking | Use |
|---|---|---|---|---|---|
| Display | SF Pro | 34pt | 700 | −0.8 | Tab root titles: Templates, Insights |
| Hero | SF Pro | 30pt | 600 | −0.6 | Opening headline, two lines |
| Figure | SF Pro | 68pt | 600 | −2.4 | One headline number per screen; unit at 28pt secondary |
| Section | SF Pro | 21pt | 600 | −0.3 | Group heads, featured card title (20pt) |
| Row title | SF Pro | 16–16.5pt | 500–600 | 0 | Option rows, list rows, nav title |
| Pill | SF Pro | 17pt | 600 | 0 | White capsule labels |
| Eyebrow | SF Pro Expanded | 10.5–11.5pt | 500 | +1.1 | All-caps labels above titles and figures |
| Paper caption | New York Italic | 30pt | 400 | 0 | User text on the paper strip only |

Principles: one sans family, hierarchy by size and grey. Expanded width is for tiny caps and two-digit frame numbers only. Digits in rows and tiles are monospaced.

## 4. Component & Surface Craft

- **Wall card**: 172×268pt, 24pt continuous radius, clipped. Stock layouts: two stacked photos on white, full bleed with a white-keylined inset, cream sheet with serif caption, black sheet with frame number.
- **White capsule**: full width, 54pt, white fill, ink 17/600 label, optional 15pt leading glyph. Compact variant 38pt ("Use").
- **Option row**: 62pt, 16pt radius, Surface fill; 22pt ring with 2pt white stroke, 11pt white dot when chosen and the row lifts to Raised. Title 16.5/500 with a 13pt secondary line.
- **Featured panel**: Surface, 26pt radius, 14pt padding; a 150pt-tall panorama masked into three slices (7pt radius, 3pt gaps), a white `SEAMLESS` badge top-left, then title, meta and a compact capsule.
- **Chips**: 36pt capsules; selected = white with ink label, others Surface.
- **Circle button**: 42pt Surface disc, 0.5pt hairline. **Tool disc**: 46pt; the active tool is white with an ink glyph.
- **Tab bar**: Surface capsule 62pt tall holding four glyph+label items, with a detached 62pt white `+` disc to its right.
- **Editor strip**: one cream sheet five frames wide (220×275pt each), 5pt radius. Seams are 1pt dashed lines (3 on, 4 off) drawn in black 55% over a phase-shifted white 55% so they stay legible on any photo. Selected layer: dashed 1pt ink outline 6pt outside the layer, four 11pt white corner handles.

## 5. Layout, Spacing & Rhythm

- Screen margin 20pt everywhere; rows and tiles 8–12pt apart; sections 30pt apart.
- Opening screen: the wall owns the top 60%; copy block is bottom-anchored — badges, 30pt gap, eyebrow, headline, paragraph, 26pt, capsule, 16pt, sign-in line.
- The editor centres the current frame and lets 91pt of each neighbour show, so the seam is always in view; frame numbers sit 10pt above the sheet.

## 6. Data, Media & Interactive States

- **Photo bars**: seven columns, 5pt gaps, 8pt radius, 168pt max height. A single panorama is masked by the columns; unfilled height shows Ghost. The value sits inside the top of each bar in white 12.5/600 with a soft dark shadow; frame numbers below in Index style, the last one white.
- **Headline figure**: 68pt with a white delta capsule (28pt tall, ink text, up-right arrow) on the same baseline. Deltas are never red or green.
- **Stat tiles / list rows**: Surface, 18pt radius; tiles hold eyebrow, 24pt value, 13pt delta; rows are 75pt with a 44×55pt (4:5) thumbnail.
- **Media**: photographs are always rectangular inside paper and only take a radius when they *are* the card.
- **Selected** is always white-on-ink inversion; **disabled** is the white capsule at 55% opacity.

## 7. Do's & Don'ts

**Do**
- Keep the canvas pure black and let the wall fade into it.
- Rotate the wall as one sheet, 16° clockwise, so card edges stay parallel.
- Show the seam wherever a carousel appears: slices, dashed lines, numbered frames.
- Let photographs carry all the colour, including inside charts.

**Don't**
- Don't introduce an accent hue, tinted buttons or coloured status text.
- Don't put headlines on top of photographs; type lives on black or on paper.
- Don't add borders or drop shadows to graphite slabs — only paper layers cast shadows.
- Don't use the serif italic in app chrome; it belongs to the user's canvas.
