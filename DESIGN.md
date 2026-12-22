---
name: Itera
description: A learning pathway kept as a box of index cards.
colors:
  rail: "#1d3a8a"
  rail-hover: "#132a66"
  ink: "#1b2230"
  muted: "#4a5568"
  ground: "#e9edf2"
  surface: "#ffffff"
  line: "#c3ccd8"
  field: "#667388"
  tab: "#dfe4ec"
  rule: "#b8cbe8"
  red: "#d6303a"
  red-ink: "#b3202a"
  due: "#fbe3e5"
typography:
  interface:
    fontFamily: "Karla, system-ui, sans-serif"
    fontSize: "0.9375rem"
    lineHeight: 1.5
    fontWeight: 400
  title:
    fontFamily: "Karla, system-ui, sans-serif"
    fontSize: "1.875rem"
    lineHeight: 1.2
    fontWeight: 700
  data:
    fontFamily: "'Courier Prime', ui-monospace, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
rounded:
  none: "0"
---

# Design system: Itera

## Overview

The index-card review box (direction B, `docs/design/itera-mockups/Cards.dc.html`). Mode: Operate. A
blue rail, a steel ground, white cards with a red top rule and ruled bodies. Navigation and controls
stay standard; the one signature move is the review box, and the one motion is the recall flip.

## Colors

The values above are the light theme. Dark is composed on its own (`CardsDark.dc.html`), for studying
at night. Both live as CSS variables in `itera-frontend/src/index.css`; components use token names
(`bg-surface`, `text-ink`), never a hex value or a `dark:` variant. Print is always light.

- **Rail and action (blue):** the top bar, links, review actions.
- **Red:** the card's top rule, the recall action, "due". Red text on anything but white is `red-ink`.
- **Field:** borders of inputs and outline buttons. `line` is too faint for a control.

## Typography

Karla 400/500/700 for the interface. Courier Prime 400/700 for dates, counts and durations only.

## Elevation

Flat. Borders separate surfaces. The one stacked edge is under a step card, to read as a pile of cards.

## Components

Square corners. Controls are at least 44 px tall. Every control has hover, focus, disabled and error
states. Every state has a text label as well as a colour.

## Do's and Don'ts

- Do keep ruled lines on the step card and the recall card only.
- Do keep red to the top rule, the recall action and "due". The Formal route panel has neither.
- Don't add motion beyond the recall flip (3D, about 400 ms; a crossfade under reduced motion).
- Don't add streaks, points, confetti, gamified wording, or invented numbers and testimonials.
- Do meet WCAG 2.1 AA, work by keyboard with a visible focus ring, and fit 360 px without sideways scroll.
