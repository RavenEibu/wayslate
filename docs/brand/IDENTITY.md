# Wayslate Visual Identity

## Meaning and Symbolism

- **Name:** **WAYSLATE**, a durable slate for your knowledge, rules and workflows across every AI session.
- **Motto:** **`TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE`** (*Your knowledge · Your laws · With any mind*).
- **Design lineage:** Stark 1-bit monochrome identity combining the institutional authority, botanical symbolism, and motto framing of NERV (*Neon Genesis Evangelion*) with the clean, developer-first presence of modern CLI agents.
- **Three marks:**
  1. **Square Mark (`wayslate-mark-*`):** A geometric W split by the rising diagonal of the wordmark, drawn with straight lines only. Used for profile pictures, app and browser icons, and any small space. It stays readable at 16 pixels and inside a circle.
  2. **Primary Wordmark (`wayslate-wordmark-*`):** Heavy condensed uppercase `WAYSLATE` sliced diagonally by a geometric nerve/branching sprout motif in negative space, underscored by a hairline rule and `TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE`. Used for repository headers, documentation, landing pages, and horizontal banners.
  3. **Institutional Emblem (`wayslate-emblem-*`):** Bold authoritative serif `WAYSLATE` cutting across an asymmetric half-laurel silhouette (growth), framed by a crosshair-tipped arc and the Latin motto `TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE`. Used for badges, covers, and institutional seals. Below about 250 pixels its motto is too small to read, so use the Square Mark there.

## Monochrome Palette

Strict monochrome. Never add gradients, drop shadows, or decorative accent colors to the core marks.

| Token | Dark mode (primary) | Light mode | Role |
|---|---|---|---|
| Ink | `#FFFFFF` | `#000000` | Square mark, wordmark, emblem, rules, borders |
| Ground | `#000000` | `#FFFFFF` | Background, surgical negative-space cuts |

## Official Assets

The square mark is in [`site/assets/brand/`](../../site/assets/brand/), so that the site and everybody else use the same files:

| File | Variant | Use |
|---|---|---|
| [`wayslate-mark-dark-1024.png`](../../site/assets/brand/wayslate-mark-dark-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-dark-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-dark.svg) | White on black | Profile pictures and app icons (the default) |
| [`wayslate-mark-light-1024.png`](../../site/assets/brand/wayslate-mark-light-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-light-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-light.svg) | Black on white | Profile pictures on dark pages, print |
| [`wayslate-mark-white-transparent-1024.png`](../../site/assets/brand/wayslate-mark-white-transparent-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-white-transparent-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-white-transparent.svg) | White on transparent | On your own dark background |
| [`wayslate-mark-black-transparent-1024.png`](../../site/assets/brand/wayslate-mark-black-transparent-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-black-transparent-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-black-transparent.svg) | Black on transparent | On your own light background |
| [`favicon.svg`](../../site/assets/favicon.svg), [`apple-touch-icon.png`](../../site/assets/apple-touch-icon.png) | White on black | Browser tab and phone home screen of the site |

The wordmark and the emblem are in this folder:

| File | Variant | Use |
|---|---|---|
| [`wayslate-wordmark-dark.png`](wayslate-wordmark-dark.png) | White on black | Dark banners, social cards, presentations |
| [`wayslate-wordmark-light.png`](wayslate-wordmark-light.png) | Black on white | Light headers, print |
| [`wayslate-wordmark-white-transparent.png`](wayslate-wordmark-white-transparent.png) | White on transparent | Dark-mode README / UI overlays |
| [`wayslate-wordmark-black-transparent.png`](wayslate-wordmark-black-transparent.png) | Black on transparent | Light-mode README / UI overlays |
| [`wayslate-emblem-dark.png`](wayslate-emblem-dark.png) | White on black | Dark covers, institutional seal |
| [`wayslate-emblem-light.png`](wayslate-emblem-light.png) | Black on white | Documentation covers |
| [`wayslate-emblem-white-transparent.png`](wayslate-emblem-white-transparent.png) | White on transparent | Dark stickers, dark UI badges |
| [`wayslate-emblem-black-transparent.png`](wayslate-emblem-black-transparent.png) | Black on transparent | Light badges, print |

## Terminal Banner

Used by `wayslate start` for a crisp monochrome CLI presence:

```text
  ┌────────────────────────────────────────────────────────────────────────┐
  │  ██╗    ██╗ █████╗ ██╗   ██╗███████╗██╗      █████╗ ████████╗███████╗  │
  │  ██║    ██║██╔══██╗╚██╗ ██╔╝██╔════╝██║     ██╔══██╗╚══██╔══╝██╔════╝  │
  │  ██║ █╗ ██║███████║ ╚████╔╝ ███████╗██║     ███████║   ██║   █████╗    │
  │  ██║███╗██║██╔══██║  ╚██╔╝  ╚════██║██║     ██╔══██║   ██║   ██╔══╝    │
  │  ╚███╔███╔╝██║  ██║   ██║   ███████║███████╗██║  ██║   ██║   ███████╗  │
  │   ╚══╝╚══╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝╚══════╝╚═╝  ╚═╝   ╚═╝   ╚══════╝  │
  │                TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE                │
  └────────────────────────────────────────────────────────────────────────┘
```
