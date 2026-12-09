# Itera mockups

Direction boards from the December 2026 redesign round. **Chosen: B, the index-card review box (`Cards.dc.html`).** The other boards are kept for reference only.

| File | Direction | Status |
|---|---|---|
| `Cards.dc.html` | B · Index-card review box | **Chosen** |
| `Main.dc.html` | A · Course reader and highlighter | Not chosen |
| `Departures.dc.html` | C · Departure board | Not chosen |
| `Shelf.dc.html` | D · Streaming shelf | Not chosen |
| `Canon.dc.html` | The standard learning-app look | Comparison only |

The boards are Design canvas artboards (`.dc.html`). They need the canvas runtime (`support.js`) to render, but the markup and inline styles can be read as plain HTML.

## Direction B tokens

| Role | Value |
|---|---|
| Rail (top bar), links, review actions | `#1d3a8a` (hover `#132a66`) |
| Ink (text) | `#1b2230` |
| Secondary text | `#4a5568` |
| Ground | `#e9edf2` |
| Card surface | `#ffffff` |
| Card and panel borders | `#c3ccd8` |
| Inactive tab fill | `#dfe4ec` |
| Ruled lines on cards | `#b8cbe8` |
| Card top rule, the recall action | `#d6303a` (due tint `#fbe3e5`) |

Type: **Karla** (400/500/700) for the interface, **Courier Prime** (400/700) for dates, counts and durations.

Signature: the review box. Every pathway step is a card. Recalling a card moves it one box to the right, and each box comes back less often (today, 3 days, 1 week, 1 month).

Sample content (CS50P, *Automate the Boring Stuff with Python*, Exercism) is for illustration only.
