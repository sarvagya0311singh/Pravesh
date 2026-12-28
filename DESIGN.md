---
name: Pravesh
description: Event tickets in a premium dark cinema lobby, lit by one marquee of gold.
colors:
  page: "#0E0D0B"
  card: "#1A1815"
  raised: "#24211D"
  hairline: "#2C2924"
  text: "#F3EEE4"
  text-secondary: "#C9BFAE"
  text-muted: "#A39C8E"
  gold: "#D4A853"
  gold-text: "#E6C27A"
  chart: "#BF9645"
  bulb: "#F6D58A"
  on-gold: "#1A1408"
  red: "#F28B82"
  green: "#6FBF73"
  orange: "#F2A65A"
  hero: "#1A120A"
  curtain: "#3A0F14"
  stub: "#181512"
  stub-selected: "#2A2010"
  stub-soldout: "#13110E"
  text-soldout: "#7E786E"
  bar: "#15120D"
  cta-disabled: "#221C16"
  qr-ink: "#000000"
  qr-paper: "#FFFFFF"
typography:
  poster-title:
    fontFamily: "Playfair Display Variable, ui-serif, Georgia, serif"
    fontSize: "40px"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "-0.01em"
  poster-italic:
    fontFamily: "Playfair Display Variable, ui-serif, Georgia, serif"
    fontSize: "18px"
    fontWeight: 500
    lineHeight: 1.3
  event-title:
    fontFamily: "Playfair Display Variable, ui-serif, Georgia, serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.005em"
  date-day:
    fontFamily: "Playfair Display Variable, ui-serif, Georgia, serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1
  heading:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.3
  title:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.3
  caption:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.35
  price:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 600
    lineHeight: 1.2
    fontFeature: "tnum"
  button:
    fontFamily: "Instrument Sans Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.2
rounded:
  xs: "4px"
  sm: "8px"
  md: "10px"
  lg: "12px"
  xl: "14px"
  2xl: "20px"
  full: "9999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "20px"
  "6": "24px"
  "8": "32px"
  "10": "40px"
  "12": "48px"
  "16": "64px"
components:
  button-primary:
    backgroundColor: "{colors.gold}"
    textColor: "{colors.on-gold}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    height: "48px"
    padding: "0 20px"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.gold-text}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    height: "48px"
    padding: "0 20px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    height: "44px"
    padding: "0 16px"
  checkout-cta:
    backgroundColor: "{colors.gold}"
    textColor: "{colors.on-gold}"
    typography: "{typography.button}"
    rounded: "{rounded.xl}"
    height: "56px"
    padding: "0 20px"
  checkout-cta-disabled:
    backgroundColor: "{colors.cta-disabled}"
    textColor: "{colors.text-muted}"
    rounded: "{rounded.xl}"
    height: "56px"
  ticket-stub:
    backgroundColor: "{colors.stub}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
    padding: "16px"
  ticket-stub-selected:
    backgroundColor: "{colors.stub-selected}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
  ticket-stub-soldout:
    backgroundColor: "{colors.stub-soldout}"
    textColor: "{colors.text-soldout}"
    rounded: "{rounded.lg}"
  add-pill:
    backgroundColor: "transparent"
    textColor: "{colors.gold-text}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    height: "36px"
    padding: "0 18px"
  stepper-button:
    backgroundColor: "{colors.gold}"
    textColor: "{colors.on-gold}"
    rounded: "{rounded.full}"
    size: "32px"
  date-stub:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
    width: "64px"
  icon-button-round:
    backgroundColor: "rgba(14, 13, 11, 0.55)"
    textColor: "{colors.text}"
    rounded: "{rounded.full}"
    size: "44px"
  chip:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.text-secondary}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    height: "28px"
    padding: "0 12px"
---

# Design System: Pravesh

The single source of truth for how Pravesh looks and moves. Both Claude accounts read this before any UI work (see `CLAUDE.md`). It expands decision **D-013**. The tokens live in `frontend/src/index.css` and must match this file exactly; if one changes, change both in the same commit.

The approved reference screen is the **buyer event page at 390×844 (mobile)**. Its components are specified under [Components](#components).

## Overview

**Creative North Star: "The Cinema Lobby at Night"**

Walking into Pravesh should feel like stepping off a dark street into an old picture-house lobby: warm near-black walls, soft light, and one marquee blazing gold over the door. **The event poster is that marquee: the one loud element on any screen.** Everything around it stays calm and disciplined: tonal dark surfaces, quiet sans-serif text, gold only where the buyer needs to act or decide.

The mood is premium, warm and theatrical, but never kitsch. Theatre lives in a few signature objects (the marquee hero, the tear-off ticket stubs, the gold date stub) drawn with flat shapes and precise measurements, not in textures, gradients or ornament. Pravesh rejects the generic white SaaS look, the neon "nightlife" look, and gradient-washed hero banners.

**Key Characteristics:**
- Dark-only, warm near-black surfaces separated by tone and hairlines, not shadows.
- One loud element per screen (the poster/hero); the rest is calm.
- Gold is a signal: actions, prices, selection. Nothing else.
- Serif (Playfair Display) for poster and event titles only; Instrument Sans for everything else.
- Real-world ticket metaphors: stubs with notches and perforations, a date stub, a marquee.
- Quick, tactile motion; exactly one ambient animation in the whole app (the marquee bulbs).

## Colors

A warm, low-saturation dark palette with one gold voice and three strictly functional signal colours.

### Primary (gold)
- **Marquee Gold** (#D4A853): fills for primary buttons, the checkout CTA, plus-stepper buttons; borders for selection (selected ticket stub, focus ring). Actions, prices and selection **only**.
- **Gold Text** (#E6C27A): gold used as text or outline on dark: secondary button labels, the "Add" pill, inline links. Brighter than Marquee Gold so small text stays legible.
- **Bulb Light** (#F6D58A): the marquee bulbs, the poster title, and ticket prices. The brightest warm tone in the system.
- **Text on Gold** (#1A1408): every label that sits on a gold fill (8.3:1 on Marquee Gold).
- **Chart Gold** (#BF9645): data marks only (the dashboard's bars). A deeper step of Marquee Gold, so it passes the dataviz checks on Card (lightness, chroma and 3:1+ contrast); Marquee Gold is too light for a data mark there. Labels and values next to it stay in the text colours, never gold. Token `--pv-chart` (`bg-chart`).

### Neutral (surfaces and text)
- **Lobby Black** (#0E0D0B): page background.
- **Card** (#1A1815): cards, sheets, the date stub.
- **Raised** (#24211D): inputs, chips, hover surfaces, anything one step above a card.
- **Hairline** (#2C2924): 1px borders and dividers on dark.
- **Ivory Text** (#F3EEE4): primary text (16.8:1 on page).
- **Secondary Text** (#C9BFAE): supporting text that should still read easily: venue lines, descriptions, tagline (9.7:1 on card).
- **Muted Text** (#A39C8E): metadata, helper text, notes, placeholders (6.5:1 on card, 5.9:1 on raised).

### Signals (functional only)
- **Signal Red** (#F28B82): errors, "Sold out", "Already used / invalid". Used as text on dark (7.4–8.1:1) and as a fill with Lobby Black text for the scanner's invalid result (8.1:1). There is one red; `#E5604F` is retired.
- **Signal Green** (#6FBF73): valid ticket, payment success, confirmed states. Text on dark (7.9:1) or fill with Lobby Black text (8.7:1).
- **Urgency Orange** (#F2A65A): scarcity and time pressure only: "Only 12 left", "Hold ends in 2:00".

### Stage (decoration only, never a signal)
- **Hero Backdrop** (#1A120A): the event hero's background, a warm brown-black stage.
- **Velvet Curtain** (#3A0F14): the curtain strip at the foot of the hero. It is red-ish, so it must never appear near status text or be used for anything that means "error".

### Component surfaces
- **Stub** (#181512) / **Stub Selected** (#2A2010) / **Stub Sold Out** (#13110E), with **Sold-out Text** (#7E786E): ticket stub states.
- **Checkout Bar** (#15120D) and **CTA Disabled** (#221C16): the fixed checkout bar and its empty state.
- **QR Ink** (#000000) on **QR Paper** (#FFFFFF): the QR panel on a ticket, and nothing else. It is the only light surface in the app, because scanners and phone cameras read pure black on white most reliably, even in a dark venue.

Translucent tints are built from tokens with `color-mix()`, never as new hex values: faint gold border = `color-mix(in srgb, var(--pv-gold) 25%, transparent)`, spotlight beam = gold at 7–9%, default stub border = `color-mix(in srgb, var(--pv-text) 8%, transparent)`.

### Named Rules
**The Gold Means Go Rule.** Gold appears only on things the buyer can press, prices, and the current selection. If you can't tap it, it isn't a price, and it isn't selected, it isn't gold. Never use gold for warnings or errors.

**The One Red Rule.** Signal Red (#F28B82) means something went wrong or is unavailable, and nothing else. Red is never decoration; the velvet curtain is the only red-family colour that may decorate, and only inside the hero.

**The Contrast Floor Rule.** Body text meets 4.5:1 on its background; large text (24px+ or 19px+ bold) meets 3:1. The only exception is the sold-out stub's dimmed name and price (#7E786E, 4.3:1), which is inactive content; its meaning is carried by the red "Sold out" label.

## Typography

**Display font:** Playfair Display (`Playfair Display Variable`, fallback `ui-serif, Georgia, serif`). It is the voice of the poster and the event's name: high-contrast and theatrical. **Italic 500 is allowed only inside the poster/hero.**

**UI font:** Instrument Sans (`Instrument Sans Variable`, fallback `ui-sans-serif, system-ui, sans-serif`), for all interface text: headings, labels, buttons, prices, forms, tables. Both are self-hosted via Fontsource.

### Hierarchy (buyer, mobile)
- **Poster title** (Playfair 700, 40px, 1.05, −0.01em, Bulb Light with faint glow): the event name inside the marquee. Scales to 56px at ≥768px.
- **Poster italic** (Playfair italic 500, 18px, 1.3): the one italic line in the marquee.
- **Event title** (Playfair 700, 28px, 1.15): the event name outside the poster (below the hero, event cards, order confirmation). 36px at ≥768px.
- **Date day** (Playfair 700, 28px, 1): the big number in the date stub.
- **Heading** (Instrument Sans 600, 20px, 1.3): section headings ("Tickets", "About", "Venue").
- **Title** (Instrument Sans 600, 17px, 1.35): tier names, card titles.
- **Body** (Instrument Sans 400, 16px, 1.5, max ~68ch): descriptions and paragraphs. Never below 16px on inputs (prevents iOS zoom).
- **Body small** (Instrument Sans 400, 14px, 1.45): secondary lines, ticket notes.
- **Label** (Instrument Sans 500, 13px, 1.3): chips, pills, metadata.
- **Caption** (Instrument Sans 500, 12px, 1.35): fine print such as the hold notice and the "presents" line. 12px is the minimum size anywhere.
- **Price** (Instrument Sans 600, 18px, 1.2, tabular figures): prices in Bulb Light.
- **Button** (Instrument Sans 600, 16px, 1.2).

The organiser dashboard uses a 14px body and 13px tables; see [Area guidance](#area-guidance).

### Named Rules
**The Sentence Case Rule.** Every heading, label, button and chip is in sentence case ("Book 2 tickets", not "Book 2 Tickets" or "BOOK 2 TICKETS"). No spaced-out all-caps labels or eyebrow text.

**The Serif Is the Show Rule.** Playfair Display is only for the poster and event titles (and the date stub's day number), plus two small brand moments: the "Pravesh" wordmark and the single page title on the log in / create account screens (Playfair 700, 28px). Section headings, buttons and forms are always Instrument Sans.

**The No Highlight Words Rule.** Never colour a single word inside a normal heading ("Find your *next* show" in gold). Headings are one colour.

## Layout

- **Spacing scale** (4px base): 4, 8, 12, 16, 20, 24, 32, 40, 48, 64. Use the scale; no in-between values.
- **Rhythm:** 8px inside a component group, 12–16px between related items (ticket stubs are 12px apart), 24–32px between sections, 48–64px for page-level breaks on desktop.
- **Buyer pages** are designed at **390px** first. The page gutter is 20px. The content column grows to a centred max-width of 640px at ≥768px, and to a 1120px container at ≥1024px, where the hero spans the container and the checkout becomes a sticky side panel instead of a bottom bar.
- **Organiser dashboard and admin** are designed for the desktop first: a 240px sidebar plus a fluid content area (max 1280px), 24px gutters, and dense tables from 768px up. Below 768px they must work well on a phone too (D-082): lists become stacked cards (see "Lists on phones"), and nothing scrolls sideways at 360px.
- **Scanner** is full-bleed: no gutters, no chrome beyond a top bar.
- **Breakpoints:** Tailwind defaults: sm 640, md 768, lg 1024, xl 1280.
- **Touch targets:** at least 44×44px. Visually smaller controls (the 36px "Add" pill, 32px stepper buttons) get padding or `::before` hit areas to reach 44px.
- Leave room at the bottom of buyer pages for the fixed checkout bar plus `env(safe-area-inset-bottom)`.

## Elevation & Depth

Pravesh is **flat with tonal layering**. Depth comes from surface steps (Lobby Black → Card → Raised) and hairline borders, never from drop shadows or gradients.

**Shadow vocabulary (complete list, nothing else is allowed):**
- `bulb-glow`: `0 0 6px 1px color-mix(in srgb, var(--pv-bulb) 60%, transparent)`, on marquee bulbs only.
- `title-glow`: `text-shadow: 0 0 18px color-mix(in srgb, var(--pv-bulb) 35%, transparent)`, on the poster title only.
- Overlays (dialogs, sheets) use a scrim of Lobby Black at 70% behind a Card surface with a hairline border, not a shadow.

### Named Rules
**The Flat Lobby Rule.** No decorative shadows, no gradients, no glassmorphism. The only glows are the bulbs and the poster title, because they are light sources. The hero's spotlight beams are flat translucent shapes, not gradients.

## Shapes

- **Radii:** 4px (tiny details), 8px (marquee frame, small cards), 10px (inputs on the dashboard), **12px (controls, cards, ticket stubs; the default)**, **14px (the checkout CTA)**, 20px (bottom sheets, dialogs), fully round (pills, chips, stepper and round icon buttons).
- **Borders:** 1px hairlines for structure; 1.5px for interactive outlines (ticket stub border, secondary button, "Add" pill, minus stepper); 2px only for the marquee frame. Nothing thicker, except the hero's 3px gold stage edge.
- **Ticket language:** half-circle notches cut into both sides and a dashed perforation. These belong to tickets only (tier stubs, the order's ticket, the QR ticket); don't use them on generic cards.

## Components

All components are in sentence case, meet the 44px touch target and show press feedback (see [Motion](#motion)). Icon-only buttons always have an `aria-label`.

### Event hero (signature)
*The marquee over the door: the one loud thing on the page.*
- **Frame:** full width, ~316px tall at 390px, background Hero Backdrop (#1A120A), `overflow: hidden`.
- **Spotlights:** two soft beams angled in from the top corners toward the marquee. They are flat polygons (CSS `clip-path` or SVG) in Marquee Gold at 7–9% opacity, optionally with a slight blur. No gradients.
- **Curtain:** a 52px Velvet Curtain (#3A0F14) strip along the bottom, with soft vertical fold lines drawn as slightly darker flat stripes. A **3px Marquee Gold stage edge** sits on its top edge.
- **Marquee frame:** centred, about 300px wide, with a 2px Marquee Gold border, an 8px radius and a dark translucent fill (Lobby Black at 70%). Padding is 24px vertical and 20px horizontal, with text centred.
- **Bulbs:** a row of 7px round bulbs in Bulb Light with `bulb-glow`, spaced ~14px apart and centred on the frame's top and bottom borders. They twinkle in two alternating groups (odd and even bulbs): opacity 1 → 0.35 → 1 over **1.6s ease-in-out, infinite**, with the second group offset by half a cycle. With reduced motion the bulbs stay steady and fully lit.
- **Contents, top to bottom:** "<Venue> presents" (Caption, Secondary Text); a Poster italic line (Ivory Text); the **Poster title** (Bulb Light + `title-glow`, max 2 lines, balanced); a short tagline (Body small, Secondary Text, 1 line).
- **Controls:** a round 44px back button at the top left and a share button at the top right, 12px from the edges plus the safe area. They have a Lobby Black 55% fill, a 1px hairline border and an Ivory icon (20px), with labels "Go back" and "Share event".
- **Category chip:** bottom left, sitting on the curtain 12px from the left edge (see Chip).

### Date stub (signature)
*A tear-off calendar ticket.*
- 64px wide, Card background, 1px hairline border, 12px radius, `overflow: hidden`.
- **Month band:** 22px tall, Marquee Gold fill, month in Label weight 600 in Text on Gold, sentence case ("Dec").
- **Day:** Date day (Playfair 700, 28px) in Ivory, 8px padding above.
- **Weekday:** Caption in Muted Text ("Sat"), 8px padding below.
- It sits beside the event title and the time line ("7:30 PM IST · Doors 6:45 PM").

### Ticket stub (signature, one per tier)
*A real ticket you tear off to buy.*
- **Shape:** full width, min-height 96px, 12px radius, 1.5px border. Half-circle **notches** (14px diameter) cut into both sides at mid-height, filled with the page colour and bordered with the same border colour. A **dashed vertical perforation** (1.5px, 4px dash, 4px gap) runs top to bottom before a **112px right section**.
- **Left section** (16px padding): tier name (Title, Ivory); price (Price, Bulb Light, e.g. "₹1,999"); a one-line note (Body small): Muted Text normally ("Standing, entry from gate 2"), Urgency Orange for scarcity ("Only 12 left").
- **Right section:** centred control.
  - Quantity 0: an **"Add" pill**: 36px tall, fully round, 1.5px Gold Text outline, Gold Text label, transparent fill. Label "Add", `aria-label="Add General ticket"`.
  - Quantity >0: a **stepper**: a 32px round minus button (1.5px Gold Text outline, Gold Text icon), the quantity (Title, Ivory, tabular, min-width 24px, `aria-live="polite"`) and a 32px round plus button (Marquee Gold fill, Text on Gold icon). There is 8px between items. Plus is disabled at the purchase limit (4 per order, D-016) or the tier's remaining stock.
- **States:**
  - **Default:** background Stub (#181512), border ivory at 8%, hairline-coloured notches and perforation.
  - **Selected** (quantity >0): background Stub Selected (#2A2010), Marquee Gold border, gold notches and perforation. The change animates over 200ms.
  - **Sold out:** background Stub Sold Out (#13110E), border ivory at 5%, name and price in Sold-out Text (#7E786E), "Sold out" (Label, Signal Red) in place of the note. No controls; the right section is empty. `aria-disabled="true"`.
  - **Focus-visible** on controls: a 3px gold ring at 50%.

### Checkout bar (signature)
*The box-office window: always visible, always honest about the total.*
- Fixed to the bottom of the viewport, full width, background Checkout Bar (#15120D), a 1px top border in faint gold (gold at 25%), 12px top padding and 20px sides, bottom padding 12px + `env(safe-area-inset-bottom)`.
- **CTA:** 56px tall, 14px radius, full width, Marquee Gold fill, Text on Gold.
  - **Left:** selection summary on top (Caption weight 500, e.g. "2 × General" or "3 tickets") and the total below (Price weight, "₹3,998").
  - **Right:** the action, naming the exact count ("Book 2 tickets"), in Button type, with a 20px arrow icon.
- **Empty state** (nothing selected): the same 56px bar, CTA Disabled (#221C16) fill, Muted Text, centred "Add tickets to continue", `aria-disabled="true"`. Not pressable, with no press feedback.
- **Loading** (creating the hold): the label changes to "Holding your seats…" with a small spinner. Width stays fixed and the bar isn't pressable.
- **Below the CTA:** "We hold your seats for 10 minutes while you pay" (Caption, Muted Text, centred, 8px above).

### QR ticket (signature)
*The ticket you show at the door, made for a phone held in one hand in a dark venue.*
- **Page:** `/tickets/:id`, a 480px column with a 44px "My tickets" back link and no other chrome.
- **Stub:** Stub fill, 1.5px border (ivory at 8%), 12px radius. The top part has the tier name (Label, Muted), the **event title** (Playfair 700, 28px), the date and time in the event's zone (Body, Secondary, "Mon, 21 Dec 2026 · 8:00 PM IST") and the venue (Body small, Muted).
- **Perforation:** a 1.5px dashed hairline across the stub, with a 14px half-circle notch cut into each side.
- **QR panel:** QR Ink on QR Paper, at most 320px wide, 8px radius, 8px padding, plus the QR's own 4-module quiet zone. Drawn as one crisp-edged SVG path, at error-correction level M. It is never dimmed, tinted or animated.
- **Below the QR:** "Ticket code" (Label, Muted) over the code in a 22px monospace, semibold, with 0.12em tracking and `select-all`. On the right, the status as an icon and a word: Signal Green "Valid", Muted "Checked in", Signal Red "Not valid".
- **Void ticket:** no QR. In its place goes a panel with a faint Signal Red tint and border, a ban icon, "This ticket isn't valid" and the reason ("The event was cancelled.").
- **Tip** (valid only), Body small, Muted, with a sun icon: "Turn your screen brightness up so the door scanner reads it quickly…"
- **My tickets** (`/tickets`): one stub per event. The top part has the date stub, the event title (Playfair 22px), the time and the venue. Below the perforation is one 64px row per ticket: the tier, the code in monospace, the status label and a chevron. Upcoming events come first; past events follow under "Past events" on the sold-out stub surface.

### Buttons
*Tactile and certain; the label says exactly what happens.*
- **Primary:** Marquee Gold fill, Text on Gold, 48px tall (44px compact on the dashboard), 12px radius, 20px horizontal padding, Button type. Hover (fine pointers only): gold at 88%. One primary per view.
- **Secondary:** transparent with a 1.5px Gold Text border and Gold Text label. Hover: gold at 10% fill.
- **Ghost:** no border, Ivory label. Hover: Raised fill. Used for low-priority actions and icon buttons.
- **Destructive** (dashboard only, e.g. "Refund order"): transparent, 1.5px Signal Red border, Signal Red label. Always behind a confirmation.
- **All:** pressed `scale(0.97)` over 160ms; focus-visible with a 3px gold ring at 50%; disabled at 50% opacity with no pointer events or press feedback; loading keeps the width and swaps the label for a spinner plus a verb ("Paying…").

### Chips
- 28px tall, fully round, Raised fill, 1px hairline border, Label type in Secondary Text, 12px horizontal padding. Used for categories ("Comedy", "Live music") and filters. Selected filter chip: Stub Selected fill, gold border, Gold Text label.

### Inputs (forms, dashboard)
- 48px tall (40px on the dashboard), Raised fill, 1px hairline border, 12px radius (10px on the dashboard), 16px Body text, Muted placeholder. The label sits above (Label type, Secondary Text). Focus: gold border + 3px gold ring at 30%. Error: Signal Red border, plus a message below in Body small Signal Red that says what happened and what to do.

## Motion

Motion is quick, tactile and functional. Tokens: `--pv-ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, `--pv-press-duration: 160ms`, `--pv-color-duration: 200ms`, `--pv-twinkle-duration: 1.6s`.

- **Press:** every pressable element scales to **0.97** on `:active` over **160ms** with `--pv-ease-out`.
- **Colour, background and border changes:** ~**200ms** with `--pv-ease-out` (stub selection, hover fills).
- **UI transitions** (sheets, dialogs, toasts, step changes) stay **under 300ms**. Enter with ease-out; exits are faster (~150ms). Animate only `transform` and `opacity`.
- **One ambient animation:** the marquee bulbs' twinkle (1.6s ease-in-out, infinite, alternating groups). Nothing else in the app loops or animates on its own: no shimmer, no pulsing badges, no auto-carousels. Loading spinners are the only exception, while something is actually loading.
- **One celebratory moment:** the order confirmation ("You're in!") enters once: the content fades in and rises (opacity 0 → 1, `translateY(12px) scale(0.98)` → none, **420ms** `--pv-ease-out`), and the Signal Green check follows 120ms later (opacity 0 → 1, `scale(0.6)` → 1, 360ms). It plays once per visit to a paid order, never loops, and is instant with reduced motion. This is the only entrance above 300ms; nowhere else celebrates.
- **Hover** effects apply only under `(hover: hover) and (pointer: fine)`. In this codebase Tailwind's `hover:` variant is redefined to that media query, so `hover:` utilities are safe to use.
- **Reduced motion:** always respect `prefers-reduced-motion: reduce`. Transitions become instant, the bulbs stay steady and lit, and nothing moves on its own. The press scale may stay because it is user-initiated, and the global rule makes it instant.

## Area guidance

### Buyer pages (event list, event page, checkout, tickets)
Mobile-first at 390px with the full cinema mood: the marquee hero, Playfair titles, ticket stubs and the checkout bar. One loud element per screen (the hero or poster); lists of events use calm cards with the poster image, event title (Playfair), date stub and a "From ₹499" price line, not identical feature tiles. On a card the title is at most two lines, and so is the "venue · city" line (D-082): a long venue name is cut short with an ellipsis, and the city always shows after it.

### Organiser dashboard
Designed for the desktop first, dense and quieter, and it must also work well on a phone (lists become cards below 768px; see "Lists on phones"). Instrument Sans does almost all the work; Playfair appears only for the event's name in a page header. Gold is rarer: the one primary action per view and selected nav items. Prices in tables are Ivory and tabular, not Bulb Light. 14px body, 13px tables with 40px rows, Card panels with hairline dividers, no hero art and no bulbs. Status uses the signal colours as small text labels with a dot (Signal Green "On sale", Urgency Orange "Almost sold out", Signal Red "Cancelled").

**Event dashboard** (`/organiser/events/:id/dashboard`, Milestone 9):
- **Header:** the event's name in Playfair, its status and date, and tabs (Dashboard, Attendees, Edit event) underlined in gold when selected; a ghost "Open scanner" button on the right.
- **Panels** are Card with a 48px title row and a hairline under it. In order:
  - Tickets (Sold / On hold / Remaining) and Money (Gross paid / Refunded / Net), side by side as same-size figures (18px semibold, tabular). No hero number.
  - Tiers, a full-width table.
  - Sales over time (two-thirds width) beside Orders by status.
  - Recent orders beside Check-in.
- **Sales chart:** one series, so one colour and no legend:
  - Chart Gold bars, at most 24px wide, with a 4px rounded top and 2px gaps;
  - below the bars, the first day, "Peak N a day" and the last day;
  - a tooltip on hover or focus (every bar is a focusable button with a label);
  - a "Show as table" toggle with the same numbers.
- **Money** is always ₹ with Indian grouping, from paise the server summed.
- **Failed refunds** are a Signal Red tinted panel (`role="alert"`) above everything else: a warning icon, "A refund didn't go through", one line per order, and a secondary "Retry refund" button.
- **Order status labels** are a dot plus text: Paid green; Refund pending and Holding orange; Refunded, Expired and Cancelled muted; "Refund failed" red.

**Refund dialog:**
- The trigger is an outline destructive "Refund" in the row.
- The dialog is titled "Refund order X?", with "Name gets ₹N back in full."
- It then lists the consequences:
  - the tickets are voided now;
  - the seats go back on sale (or, after the start, that they don't);
  - the buyer is emailed with your reason;
  - the money returns in 5 to 7 working days.
- A required "Reason (the buyer sees this)" textarea with a counter out of 200, and "Add a reason before refunding." once touched.
- Buttons: "Keep the order" (ghost) and "Refund ₹N" (destructive), which stays disabled until there is a reason.

**Attendees** (`/organiser/events/:id/attendees`):
- A row of fields: Search (name, email or ticket code), Tier, Status, with ghost "Attendees CSV" and "Orders CSV" download links on the right.
- One table row per ticket. Status as a dot plus text (Valid secondary, Checked in green with the time and scanner, Void red with the reason).
- "1–50 of N tickets" with Previous and Next below.

**Events list** (`/organiser`): an upcoming-totals strip (events, sold / capacity, net) above the table. The table shows Sold and Net revenue, and a gold-text "Dashboard" link per event.

**Admin** (`/admin`, admins only; an "Admin" link in the header): Needs attention and Users side by side, then All events. "Suspend" is a destructive outline button behind a confirm; your own row says "You".

**Lists on phones** (Milestone 13, D-082, D-083): below 768px (Tailwind `md`), organiser events, recent orders, the dashboard's Tiers panel, attendees, the editor's tiers and promo codes, and every admin list are stacked cards (`RowCards`/`RowCard`, `components/organiser/RowCards.tsx`) instead of tables that scroll sideways. From 768px the tables are unchanged.
- **One card per row**, separated by hairline dividers: inside a panel the cards sit directly in it; a list on the page background gets one Card frame (1px hairline, 12px radius, 16px side padding). No icon tiles, no ticket notches, no shadows.
- **Order inside a card:** what identifies the row first (event title, buyer name or tier; 14px medium), an optional muted second line (category, email, description), then the status (the same dot-and-text labels as the table), then labelled values in a two-column grid (13px Muted label above a 13px value; long values such as an email, the sale window or a note take the full width), then the row's actions.
- **Every action from the table row is on the card**, at a 44px target: the outline "Dashboard" link, "Refund" (full size, not the compact table version), the tier move, edit and delete icon buttons, Activate/Deactivate, Suspend/Reactivate.
- **Only one layout is rendered** (`useWideLayout`), never both with one hidden, so screen readers meet each row once. Search, filters, pagination, reordering and dialogs are shared by both layouts and behave the same.
- **Small summary tables stay tables** when they fit at 360px without scrolling: the dashboard's "Orders" by status and the check-in tiers.

**Cancel event** confirmation: "You can't undo this." and the consequences, with **everyone who paid gets a full refund** in bold.

**Check-in staff panel** (event editor, right column, published and cancelled events): an "Email address" field with an outline "Send invite" button, a Signal Green "Invite sent to …" line, then "On the door team" (name and email, ghost "Remove" behind a confirm) and "Pending invites" (email, "Expires Wed, 23 Dec" or Signal Red "Expired: send a new invite", ghost "Cancel invite"). A ghost "Open scanner" button sits beside "Preview" in the header of published events.

### Check-in scanner (PWA)
Full-screen camera, used in a dark venue by staff in a hurry (`/scan/:eventId`, Milestone 8).
- **Top bar** (56px, Lobby Black at 90%): a 44px back chevron to the event list, the event name (16px semibold, truncated), and the count on the right ("312 / 450" Ivory semibold, tabular, then "checked in" Muted), announced politely.
- **Camera** fills the rest, with a thin (2px) Ivory viewfinder square (72vw, at most 320px, 16px radius) and "Point at the ticket's QR code" below it. If the camera can't start (permission blocked, plain http, no camera), the viewfinder is replaced by a camera icon and one sentence that says why and that codes can still be typed.
- **Controls** along the bottom, above the safe area: Torch (only where the phone supports it), Type code, Last scans. Each is a 56px icon-over-label button in Secondary text, Gold Text when on (`aria-pressed`).
- **Type code** opens a Card panel with a "Ticket code" field: 48px tall, 22px monospace semibold with 0.12em tracking, formatted to `XXXX-XXXX` while typing (look-alikes O→0, I/L→1), and a gold "Check in" button that is enabled only for a complete code.
- **Last scans:** the last 10 scans as rows of the result word (Signal Green "Checked in", Signal Red otherwise, Ivory "Check-in undone"), with the code, tier and who scanned it in Muted 13px, and the time on the right.
- **Offline:** a Signal Red bar under the top bar with Lobby Black text and a no-wifi icon: "No connection, scans can't be checked". Nothing is sent and no result is ever guessed.
- **Outside the scan window** (12 hours before the start to 6 hours after the end) there is no camera, just "Check-in isn't open" and when it opens or closed.

Results take over the whole screen and are unmistakable from arm's length:
- **Valid:** Signal Green fill, Lobby Black text, a 96px check icon, "Valid" at 56px bold, then the guest's first name and the tier at 28px semibold, and the ticket code in monospace. It clears itself after 3 seconds.
- **Already used:** Signal Red fill, Lobby Black text, a 96px cross icon, "Already used", and "Checked in at 7:42 PM IST by Ravi" (the staff member's display name; the time is in the event's zone). Organisers and admins also get an outlined "Undo check-in" button here.
- **Not valid:** Signal Red fill, "Not a valid ticket", plus the reason: "Refunded", "Event cancelled", "Different event", or "Not a Pravesh ticket, or the code is wrong".
- **Couldn't check** (no connection, check-in closed, too many scans): the Raised surface, Ivory text, a warning-triangle icon, "Couldn't check this ticket" and the message. It's not a verdict on the ticket, so it isn't red or green.
- Red and neutral results stay until tapped anywhere (or "Tap to scan the next ticket" at the bottom, focused for keyboards). The same QR is ignored for 3 seconds after a result is shown and after it is dismissed, so one ticket held in front of the camera isn't scanned twice.
- Vibration: one short pulse (120ms) for valid, three long pulses for anything else (where supported; iPhones don't vibrate from the web). Never rely on colour alone: the icon and the word always come with it.
- **Installable** as "Pravesh Scanner": Lobby Black theme and background colour, and an icon of a Marquee Gold ticket stub with a Lobby Black check on Lobby Black (`frontend/public/pwa-*.png`).

### Error and loading screens (Milestone 11)
- **Error screen:** the plain "Pravesh" wordmark, then a 28px semibold heading on the page background, one Secondary Text paragraph (max ~60ch), and two 48px buttons: gold "Reload" (with a rotate icon) and secondary "Go home". They stack full-width on mobile and sit side by side from 640px.
  - Copy: "Something went wrong" for a crash; "This page didn't load" when part of the app couldn't be downloaded. Each says what to do next.
  - No illustrations and no red: it isn't the user's error. Technical detail appears only in development.
- **Page loading** (lazily loaded organiser, admin and scanner pages): nothing for the first 300ms, then a centred "Loading…" in 14px Muted Text. No spinner, skeleton or shimmer.

### Load errors (Milestone 13, D-082, D-083)
One pattern for "this page or section couldn't load": `LoadError` (`components/feedback/LoadError.tsx`). Form and button errors don't use it; they stay next to their form or button (FormAlert, field messages).
- **Buyer version** (Discover, event page, checkout, My tickets, ticket, orders list, scanner): a Card (1px hairline, 12px radius, 24px padding). A 16px semibold title (an h1 at 20px when it is the whole page), one 14px Muted Text line that says what happened, then a gold "Try again" button with a rotate icon. A way back (ghost link) sits beside it when there is one.
- **Quiet version** (organiser pages, dashboard, admin): 10px radius, 16px padding, a 14px semibold title, a 13px Muted Text line, and a neutral outline "Try again" (44px, 40px from 1024px). No gold: on these pages it isn't the one primary action.
- **Copy:** "We couldn't load …" as the title. The line is "Check your connection, then try again." when the API couldn't be reached, else the server's own message. No codes, no red: it isn't the person's error.
- **Busy:** while retrying, the button reads "Trying again…" with a spinning loader (steady under reduced motion). It stays focusable (`aria-disabled`, not `disabled`), so keyboard focus isn't lost, and further presses are ignored.
- **When there's no point retrying** (403, 404 and other answers that would repeat), there's no "Try again": the message and a way back only. Pages that already have their own not-found or not-allowed screen keep it.
- **Announced:** the title and line are in a `role="alert"` region. After a successful retry the box disappears, and focus moves to the first heading of what replaced it.
- **Data first:** only for a load with nothing to show. If a background refresh fails while data is on screen, the data stays and no error appears.

### Waking up the demo server (Milestone 14, D-084, D-085)
The free server sleeps after 15 idle minutes and takes about a minute to start. If any API request has waited about **3 seconds** without an answer, a calm notice covers the page's loading state:
- **Layout:** full screen on Lobby Black, centred, max 24rem wide: a 24px gold-text spinner (`LoaderCircle`, stroke 1.75), then "Waking up the demo server." (16px semibold, Ivory) and "This can take a minute or two." below it (14px, Muted). No card, no bulbs, no illustration: it's a pause, not a poster.
- **Motion:** fades in over 200ms; the spinner turns only while waiting and stands still under reduced motion.
- **Goes away** as soon as the API answers, and the page appears in its place. GET requests keep retrying for about **3 minutes** (waits of 1, 2, 4, then 5 seconds); after that the page shows its normal load error with "Try again" (see Load errors). POST requests are never retried.
- **Screen readers:** an always-present polite live region (not `role="status"`, so pages keep their own) reads the full sentence once when the notice appears and is emptied when it goes. The visual layer is `aria-hidden`.


## Content rules

- **Prices:** rupees with Indian digit grouping: ₹499, ₹1,999, ₹1,00,000. Format with `Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })`. Show paise only when non-zero. "Free" instead of ₹0.
- **Dates and times:** always IST and say so: "Sat, 20 Dec · 7:30 PM IST". 12-hour clock with AM/PM.
- **CTAs name the exact action:** "Book 2 tickets", "Pay ₹3,998", "Download tickets", "Refund order". Never "Submit", "Continue" or "Click here".
- **Errors say what happened and what to do:** "Those seats were just taken. Choose another tier or try again." / "Your hold expired, so your seats were released. Add tickets again to continue." No blame, no codes in the main text.
- **Urgency is factual:** "Only 12 left" or "Hold ends in 2:00", never invented pressure.
- **Accessibility:** touch targets ≥44px; icon-only buttons have `aria-label`s; status is never shown by colour alone; quantity and total changes are announced politely; focus is always visible.
- **Voice:** warm, short and plain. Sentence case. No emoji.

## Do's and Don'ts

### Do:
- **Do** keep one loud element per screen (the poster or hero) and keep everything else calm.
- **Do** use Marquee Gold (#D4A853) only for actions, prices and selection, and Bulb Light (#F6D58A) for prices and the poster title.
- **Do** separate surfaces by tone (#0E0D0B → #1A1815 → #24211D) and 1px hairlines (#2C2924).
- **Do** use 12px radius for controls and cards, 14px for the checkout CTA, and full rounding for pills.
- **Do** give every pressable element the 0.97 / 160ms press.
- **Do** write sentence case, name the exact action in CTAs, and show ₹ with Indian grouping and IST times.
- **Do** check 4.5:1 contrast for body text against the actual surface it sits on.
- **Do** update `frontend/src/index.css` in the same commit when a token changes here.

### Don't:
- **Don't** use gradient washes, gradient text, glassmorphism or decorative shadows (the bulb and title glows are the only glows).
- **Don't** use emoji anywhere in the UI.
- **Don't** build generic SaaS card grids (identical icon + heading + text tiles) or hero-metric dashboards.
- **Don't** use gold for errors, warnings or anything that isn't an action, price or selection.
- **Don't** use red (Signal Red or the velvet curtain) as decoration or a brand accent; the curtain lives only in the hero.
- **Don't** add a second ambient animation; the bulbs are the only thing that moves on its own.
- **Don't** use spaced-out all-caps labels, eyebrow text, or a single coloured word in a heading.
- **Don't** use Playfair Display for UI headings, buttons or forms, or Playfair italic outside the poster.
- **Don't** apply hover effects without the `(hover: hover) and (pointer: fine)` guard.
- **Don't** add new hex values in components; add a token here and in `index.css` first.
