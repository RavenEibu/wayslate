# Wayslate Visual Identity

## Meaning and Symbolism

- **Name:** **WAYSLATE**, a durable slate for your knowledge, rules and workflows across every AI session.
- **Headline:** *Borrow every mind. Belong to none.*
- **Motto:** **`TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE`** (*Your knowledge · Your laws · With any mind*).
- **Design lineage:** condensed capitals and an old map drawn in ink. One orange trail runs through everything: it cuts the letters, it crosses the valley, and it marks what still waits for a person.
- **Two marks:**
  1. **Wordmark (`wayslate-wordmark-*`):** `WAYSLATE` in condensed capitals, cut by one rising line. Used for headers, banners, slides and covers. It stays readable at 20 pixels of height. Leave at least half the height of the letters free on every side.
  2. **Square Mark (`wayslate-mark-*`):** a geometric W split by the same rising line, drawn with straight lines only. Used for profile pictures, app and browser icons, and any small space. It stays readable at 16 pixels and inside a circle. The browser and phone icons of the site show it 1.24 times larger, because nothing crops them to a circle.
- **Retired:** the wordmark with branches and a motto, and the laurel emblem (`wayslate-emblem-*`). Their details were lost at the size of a page header. The emblem files stay in this folder for the places that already link to them, and the older wordmark is in the Git history.

## Colors

The two marks are pure black or pure white. Never add gradients, drop shadows or an accent color to them.

Everything around them uses the tokens at the top of [`site/css/style.css`](../../site/css/style.css), the only place that holds a color. `tests/test_site_accessibility.py` checks their contrast in both themes.

| Token | Dark theme | Light theme | Role |
|---|---|---|---|
| `--bg` | `#0A0604` | `#FAF9F4` | Page |
| `--ink` | `#F0E0CB` | `#1C1C18` | Text |
| `--ink-strong` | `#FFFFFF` | `#0A0604` | Titles and buttons |
| `--accent` | `#FF8126` | `#A83508` | Links |
| `--trail` | `#FF6A00` | `#E3511A` | The trail: the current place, and the closing band |
| `--slab`, `--slab-ink` | `#000000`, `#FFC27A` | `#0A0604`, `#FFC27A` | Files and terminals, amber on black in both themes |

Three colors carry a state. They always come with their sign and their word, so nobody has to tell colors apart:

| Token | Color | Sign | Meaning |
|---|---|---|---|
| `--wait` | `#FF6A00` | ● | Waiting for a person |
| `--ok` | `#3DFFA8` | ✓ | Approved, or still valid |
| `--no` | `#FF2A2A` | × | Skipped, or no longer valid |

## Letters

- **Archivo** for titles and text: narrow (75%) and heavy (800) for titles, regular width for reading.
- **Wayslate Mono**, a subset of IBM Plex Mono, for files and commands.

Both have the SIL Open Font License and come from [`site/assets/fonts/`](../../site/assets/fonts/), so a visit contacts no font service. Their license is [next to them](../../site/assets/fonts/OFL.txt) and in the [third-party notices](../../THIRD_PARTY_NOTICES.md).

## Drawing

[`trail.webp`](../../site/assets/trail.webp) is one drawing for both themes: the dark theme turns its ink light in the browser and keeps the trail and the sun orange. Show it whole, in its own proportions (3:2), with nothing on top. The [README banners](banner-dark.webp) and the [card for shared links](../../site/assets/social.png) follow the same rule.

## Official Assets

The square mark is in [`site/assets/brand/`](../../site/assets/brand/), so that the site and everybody else use the same files:

| File | Variant | Use |
|---|---|---|
| [`wayslate-mark-dark-1024.png`](../../site/assets/brand/wayslate-mark-dark-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-dark-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-dark.svg) | White on black | Profile pictures and app icons (the default) |
| [`wayslate-mark-light-1024.png`](../../site/assets/brand/wayslate-mark-light-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-light-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-light.svg) | Black on white | Profile pictures on dark pages, print |
| [`wayslate-mark-white-transparent-1024.png`](../../site/assets/brand/wayslate-mark-white-transparent-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-white-transparent-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-white-transparent.svg) | White on transparent | On your own dark background |
| [`wayslate-mark-black-transparent-1024.png`](../../site/assets/brand/wayslate-mark-black-transparent-1024.png), [`-512`](../../site/assets/brand/wayslate-mark-black-transparent-512.png), [`.svg`](../../site/assets/brand/wayslate-mark-black-transparent.svg) | Black on transparent | On your own light background |
| [`favicon.svg`](../../site/assets/favicon.svg), [`apple-touch-icon.png`](../../site/assets/apple-touch-icon.png) | White on black | Browser tab and phone home screen of the site |

The wordmark is in this folder. The two transparent variants are also in [`site/assets/brand/`](../../site/assets/brand/), for the brand page:

| File | Variant | Use |
|---|---|---|
| [`wayslate-wordmark-dark.png`](wayslate-wordmark-dark.png), [`.svg`](wayslate-wordmark-dark.svg) | White on black | Dark covers, presentations |
| [`wayslate-wordmark-light.png`](wayslate-wordmark-light.png), [`.svg`](wayslate-wordmark-light.svg) | Black on white | Light covers, print |
| [`wayslate-wordmark-white-transparent.png`](wayslate-wordmark-white-transparent.png), [`.svg`](wayslate-wordmark-white-transparent.svg) | White on transparent | On your own dark background |
| [`wayslate-wordmark-black-transparent.png`](wayslate-wordmark-black-transparent.png), [`.svg`](wayslate-wordmark-black-transparent.svg) | Black on transparent | On your own light background |
| [`banner-dark.webp`](banner-dark.webp), [`banner-light.webp`](banner-light.webp) | Logo, line and drawing | Top of the README |
| [`social.png`](../../site/assets/social.png) | 1200 by 630 pixels | The card that apps show for a shared link |

## Terminal Banner

Printed by `wayslate start`:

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
