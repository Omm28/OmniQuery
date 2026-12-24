---
name: OmniQuery
description: A passport for your questions. The conversation stays on the inside pages; only a stamped search query crosses the border.
colors:
  cover-navy: "#1d2a44"
  cover-navy-raised: "#26365a"
  cover-navy-lifted: "#31446d"
  cover-hairline: "rgb(255 255 255 / 0.12)"
  cover-text: "#dfe5ef"
  cover-text-dim: "#9fabc2"
  cover-gold: "#c9a95c"
  security-paper: "#f3f1ea"
  sea-green-tint: "#e4ece6"
  sea-green-tint-deep: "#d2e0d6"
  paper-rule: "#d9d6cc"
  mrz-band: "#e8e4d8"
  field-edge: "#cfcabd"
  field-white: "#ffffff"
  ink: "#0f1720"
  ink-muted: "#4a5560"
  ink-faint: "#5c6570"
  teal: "#2f6b5c"
  teal-deep: "#24564a"
  stamp-red: "#9d2a3c"
  stamp-red-wash: "rgb(157 42 60 / 0.08)"
typography:
  display:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "16px"
    fontWeight: 600
  body:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.6
    fontFeature: "\"tnum\""
  body-small:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
  label:
    fontFamily: "Public Sans, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "12px"
    fontWeight: 600
  mono-data:
    fontFamily: "B612 Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
    letterSpacing: "0.04em"
  mono-mrz:
    fontFamily: "B612 Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0.14em"
  mono-stamp-head:
    fontFamily: "B612 Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "18px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "0.12em"
  mono-code:
    fontFamily: "B612 Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  sharp: "2px"
  document: "6px"
spacing:
  xs: "0.5rem"
  sm: "0.75rem"
  md: "1rem"
  lg: "1.5rem"
  xl: "2rem"
  gutter: "2.5rem"
  band-clear: "96px"
components:
  button-primary:
    backgroundColor: "{colors.cover-navy}"
    textColor: "{colors.field-white}"
    rounded: "{rounded.sharp}"
    padding: "0 1.1rem"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.cover-navy-lifted}"
  button-paper:
    backgroundColor: "{colors.security-paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sharp}"
    padding: "0 1.1rem"
    height: "40px"
    width: "100%"
  button-paper-hover:
    backgroundColor: "{colors.field-white}"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.ink-muted}"
    rounded: "{rounded.sharp}"
    padding: "0 1.1rem"
    height: "40px"
  question:
    backgroundColor: "{colors.sea-green-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sharp}"
    padding: "0.7rem 1rem"
  compose-field:
    backgroundColor: "{colors.field-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sharp}"
    padding: "0.4rem 0.4rem 0.4rem 0.9rem"
  example-question:
    backgroundColor: "{colors.field-white}"
    textColor: "{colors.ink}"
    typography: "{typography.body-small}"
    rounded: "{rounded.sharp}"
    padding: "0.5rem 0.85rem"
  mrz-line:
    backgroundColor: "{colors.mrz-band}"
    textColor: "{colors.ink}"
    typography: "{typography.mono-mrz}"
    rounded: "{rounded.sharp}"
    padding: "0.45rem 0.75rem"
  masked-token:
    backgroundColor: "{colors.stamp-red-wash}"
    textColor: "{colors.stamp-red}"
    rounded: "{rounded.sharp}"
    padding: "0.05rem 0.2rem"
  exit-stamp:
    textColor: "{colors.stamp-red}"
    rounded: "{rounded.document}"
    padding: "0.55rem 0.75rem 0.6rem"
    width: "15.5rem"
  refused-stamp:
    textColor: "{colors.ink-muted}"
    rounded: "{rounded.document}"
    width: "15.5rem"
  history-item-active:
    backgroundColor: "{colors.cover-navy-raised}"
    textColor: "{colors.field-white}"
    rounded: "{rounded.sharp}"
    padding: "0.55rem 0.6rem"
  code-block:
    backgroundColor: "{colors.cover-navy}"
    textColor: "{colors.cover-text}"
    typography: "{typography.mono-code}"
    rounded: "{rounded.sharp}"
    padding: "1rem 1.1rem"
  error-panel:
    backgroundColor: "{colors.stamp-red-wash}"
    textColor: "{colors.stamp-red}"
    rounded: "{rounded.sharp}"
    padding: "0.75rem 1rem"
---

# Design System: OmniQuery

## Overview

**Creative North Star: "The Passport for Your Questions"**

OmniQuery is drawn as an identity document. The navy cover holds the chrome (wordmark, conversation list, holder); the pale security-paper page holds the conversation. Every answer closes with a machine-readable line like the bottom of a passport data page, and when a web search runs, a red exit stamp records the exact query that left the laptop and when. Answers from model memory carry no stamp. The metaphor is load-bearing: it is how the product's one privacy promise (only the search query leaves the machine) stays visible and truthful rather than decorative.

The register is document printing, not software chrome: square-cut corners, hairline rules, flat tonal layers, authored guilloche linework at the page margin and on the sign-in emblem, and a monospace that appears only where a machine would print. The page reads quietly so the two inks that matter, the exit stamp and the held-back token, carry the story.

It refuses the dark-gradient AI chat, the purple-glass look this replaced, and the white ChatGPT clone.

**Key Characteristics:**
- Two materials: navy cover (chrome) and security paper (content), never blended.
- Red ink marks only what crosses the border or what was held back at it.
- Monospace is machine print: MRZ lines, dates, timings, tokens, stamped queries, model id, kbd, source hosts.
- Flat and square: 2px corners, no elevation shadows on the page.
- Guilloche linework lives in the margins, never under text.

## Colors

A cool navy cover against warm security paper, with teal as the working ink, red as the border ink, and gold reserved for the cover.

### Primary
- **Cover Navy** (#1d2a44): the rail, the primary button, code blocks, and the sign-in backdrop. Raised (#26365a) marks hover and the active conversation; Lifted (#31446d) is the primary button hover and the rail scrollbar.
- **Cover Text** (#dfe5ef) and **Cover Text Dim** (#9fabc2): text on navy; dim for section labels, dates, delete glyphs and the holder line. Cover Hairline (rgb(255 255 255 / 0.12)) divides the rail.

### Secondary
- **Teal** (#2f6b5c): links, focus rings on paper, the compose field's focus border and caret, the answer timing rule, list counters. Teal Deep (#24564a) is link hover.

### Tertiary
- **Stamp Red** (#9d2a3c): exit stamps and held-back tokens, with Stamp Red Wash (rgb(157 42 60 / 0.08)) behind tokens. The build also lends it to the two alarm states, the error panel and the armed delete button.
- **Cover Gold** (#c9a95c): on the navy cover only: wordmark subtitle, active conversation date, holder initial, and focus rings inside the cover.

### Neutral
- **Security Paper** (#f3f1ea): the page and the sign-in data page.
- **Sea-Green Tint** (#e4ece6): question bubbles, inline code, blockquotes, the sign-in emblem panel; Tint Deep (#d2e0d6) for selection and the dashed rule under "The model read".
- **Paper Rule** (#d9d6cc): hairlines between header, thread, sources and compose.
- **MRZ Band** (#e8e4d8): the machine-readable strip behind MRZ lines.
- **Field Edge** (#cfcabd) and **Field White** (#ffffff): the compose field's border and fill; white also fills example questions and the paper button hover.
- **Ink** (#0f1720), **Ink Muted** (#4a5560), **Ink Faint** (#5c6570): body text, secondary text, and placeholders/hints.

### Named Rules
**The Border Ink Rule.** Red ink is printed only where something crossed the border (an exit stamp) or was held back at it (a held-back token); the error panel and armed delete are the only other places it appears. A refused answer gets a stamp in Ink Muted, not red, because nothing left.

**The Cover Gold Rule.** Gold exists only on navy. If gold appears on paper, it is wrong.

## Typography

**Body Font:** Public Sans (variable 100 to 900, self-hosted woff2, latin and latin-ext), falling back to system-ui. A plain government-issue sans with tabular numerals on by default.
**Label-Mono Font:** B612 Mono (400 and 700, self-hosted), falling back to ui-monospace, Cascadia Mono, Consolas. An avionics face that reads as printed by a machine.

### Hierarchy
- **Display** (700, 28px, 1.15, -0.015em): the sign-in page title only.
- **Headline** (700, 24px, 1.25, -0.01em, balanced wrap): the empty visa page's statement.
- **Title** (600, 16px): conversation title in the page header; answer headings use 700 at 16px.
- **Body** (400, 15px, 1.6, tabular numerals): answers and questions, at a 46rem measure.
- **Body Small** (400, 14px): sources, buttons (at 600), example questions, pending and error text.
- **Label** (600, 12px): rail section heading, "The model read", the holder caption.
- **Mono Data** (400, 12px, 0.03 to 0.06em): dates, timings, source hosts, model line (uppercase, 0.06em), kbd.
- **Mono MRZ** (400, 14px, 1.6, 0.14em): MRZ lines; 15px at 0.2em on the sign-in page, 12 to 13px at 0.1em on small screens.
- **Mono Stamp Head** (700, 18px, 1.1, 0.12em): EXIT / REFUSED on stamps; the stamp body is 12px uppercase at 0.05em, with the quoted query in sentence case.
- **Mono Code** (400, 13px, 1.6): inline and block code.

### Named Rules
**The Machine Print Rule.** B612 Mono sets only what a machine would print: MRZ lines, dates, timings, held-back tokens, stamped queries and stamp text, the model id, kbd hints, source hosts, list counters. Every sentence a person reads as prose is Public Sans.

**The Field Break Rule.** An MRZ line may only break after a `<<` field separator (inserted as `<wbr>`), never inside a field; on wide screens it never wraps and clips instead.

## Layout

Two columns on desktop: a 296px navy rail and a fluid page. The page header is 60px tall. The thread, the empty visa page and the compose field share one centered 46rem column (2.5rem inline padding, 2rem gap between turns), so wide screens stay balanced instead of leaving a void on the right. The scroll area and compose bar stop 96px short of the right edge, so text never runs under the guilloche band. Questions align right within the column at up to 36rem; answers align left. The compose bar is pinned to the bottom.

The empty state is a visa page: statement and three numbered steps beside a 12.5rem tilted, dashed stamp slot, then example questions, then a blank MRZ line.

Sign-in is a single 56rem data page centered on navy: a 15rem tinted emblem column (guilloche rosette, series and issue date), a fields column with a definition list, and a full-width MRZ block across the foot.

Breakpoints: at 860px the rail becomes an off-canvas drawer (min(296px, 86vw)), the guilloche band, model line, stamp slot and compose hint hide, gutters drop to 1rem, and stamps stop floating. The sign-in page stacks at 720px.

Spacing runs on rem steps: 0.5, 0.75, 1, 1.5, 2, 2.5rem, with 96px as the band clearance.

## Elevation & Depth

Flat. Depth comes from tone (navy against paper, tint against paper, white field against paper) and hairline rules, never from lift.

**Shadow Vocabulary:**
- Drawer (`8px 0 24px rgb(15 23 32 / 0.25)`): the mobile rail drawer when open, the only elevation shadow.
- Stamp double rule (`inset 0 0 0 3px var(--page), inset 0 0 0 4px currentColor`): not elevation; an inset ring that draws the stamp's inner border inside its 2px outer border.

### Named Rules
**The Printed Page Rule.** Nothing on the page floats. If a surface needs separation, use tint or a hairline rule; the drawer is the only thing allowed to cast a shadow, because it physically slides over the page.

## Shapes

Square-cut document corners: 2px on every button, field, bubble, token, code block, MRZ strip and history row. Only the two document objects round to 6px: the exit stamp (and its empty slot) and the sign-in data page. Borders are 1px hairlines in Paper Rule or Field Edge; stamps use a 2px outer border in current ink plus the inset rule, masked with an ink-texture SVG (220px tile) so the impression looks pressed. Each stamp rotates by its own angle, -4.5deg to -0.6deg, seeded from a hash of its query and time through `--rot`; the empty slot sits at -3deg. Guilloche linework (hairline hypotrochoids) appears as a repeat-y band at the page margin (opacity 0.55 in the app, 0.45 on sign-in) and as the emblem rosette and favicon.

## Components

### Buttons
Plain, square, confident. 40px tall, 0 1.1rem padding, 14px/600 Public Sans, 2px corners, colors transition in 150ms.
- **Primary** (Ask, Continue with GitHub): Cover Navy fill, white text; hover Lifted navy; disabled at 0.45 opacity. On sign-in it grows to 44px and 15px.
- **Paper** (New question): Security Paper on the navy rail, full width, label left and a mono `Ctrl K` kbd right; hover white.
- **Quiet** (Retry in the error panel): transparent, Ink Muted text, Paper Rule border; hover darkens text and border.

### Compose field
A white field with a Field Edge border at 2px corners holding an auto-growing textarea and the Ask button. Focus turns the whole field's border teal (150ms) with a teal caret; no outer glow.

### Question and "The model read"
Questions are Sea-Green Tint blocks, right-aligned. When private details stayed on the laptop, their kinds appear under a dashed Tint Deep rule, labeled "Kept on this laptop", as tokens.

### Held-back token
Bold 12px B612 Mono in Stamp Red on Stamp Red Wash, 2px corners, never wrapping. Names the kind of detail, never the detail itself: `name`.

### Answer
Body text at measure, then (for web answers) a sources list under a hairline: titles as teal links, hosts in mono. A timing row follows: a 3px teal rule whose width is 6px per second (capped at 12rem) beside the mono duration. The answer closes with its MRZ line.

### MRZ line (signature)
A 44-character machine-readable line on the MRZ Band: route (WEB, MEMORY or BLOCKED), date, count of kinds kept, and NOTHING<LEFT<THIS<LAPTOP when nothing did. A fresh answer's line types in two characters per frame behind a blinking block caret; history renders it whole.

### Exit stamp (signature)
A 15.5rem red impression floated right of the answer: EXIT with date and time, "Left this laptop", each search query between dashed rules, "Sent to Tavily web search". It lands with a 260ms press (scale 1.18 to 1, fading in) at its own rotation. A moderation refusal prints a REFUSED stamp in Ink Muted. Memory answers print no stamp.

### Conversation rail
Rows of title plus mono date on navy; hover and the active row fill Raised navy, the active row's text turns white/600 and its date gold. Delete is a 32px ghost button revealed on hover or focus (120ms); the first click arms it to a red "Delete?" for three seconds.

### Empty visa page
Headline statement, three mono-numbered steps (01 to 03 in teal), a dashed tilted stamp slot reading "No exits yet", white example-question buttons (hover border teal), and a blank MRZ line.

### Dossier
"What your searches reveal", opened from an outlined button on the rail. Guesses are an 18px list between hairline rules, each followed by how sure the snoop is and the searches it used, set in mono Stamp Red with a dashed border because they crossed the border. The model runs only when "Profile me" is pressed. The compose field is hidden on this page.

### Sign-in data page
Emblem column on tint, title with a one-line subtitle, a definition list of Model, Web, Privacy, Leaves in 13px/600 labels, the primary GitHub button, and a two-line MRZ block.

## Do's and Don'ts

### Do:
- **Do** keep chrome on Cover Navy (#1d2a44) and content on Security Paper (#f3f1ea).
- **Do** stamp every web-searched answer with its exact query and time, and leave memory answers unstamped.
- **Do** set dates, timings, tokens, MRZ lines, stamped queries, the model id, kbd and source hosts in B612 Mono; everything else in Public Sans.
- **Do** use 2px corners everywhere except the stamp, stamp slot and sign-in data page (6px).
- **Do** give each stamp its own rotation through `--rot`, seeded from what it stamps.
- **Do** break MRZ lines only after `<<` via `<wbr>`.
- **Do** keep motion between 120ms and 260ms on the 0.16, 1, 0.3, 1 ease-out curve, and collapse it under prefers-reduced-motion.
- **Do** keep text clear of the guilloche band: the scroll area and compose bar stop 96px short of the right edge, so the band is the page's margin.

### Don't:
- **Don't** use Stamp Red (#9d2a3c) for links, emphasis, decoration or brand; it means "crossed or held at the border" (plus the error panel and armed delete).
- **Don't** put Cover Gold (#c9a95c) on paper.
- **Don't** add elevation shadows to page surfaces; only the mobile drawer casts one.
- **Don't** place guilloche linework behind text.
- **Don't** set prose, headings or buttons in monospace.
- **Don't** bring back dark gradients, glass, purple accents, or a white chat-clone layout.
