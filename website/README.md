# NexusDeck Website

A static marketing landing page for NexusDeck — plain HTML/CSS with a tiny bit of
progressive-enhancement JavaScript. No build step, no frameworks, no bundler.

The visual design follows the Site123 **"Breathe & Balance"** editorial template
reference (`https://ar.site123.com/templates/preview/12272582`): cream background,
sage green accents, serif headings, arch-framed images, rounded glass cards, pill
buttons and soft shadows. All product visuals are **real screenshots** captured
from the live NexusDeck companion server / Studio v2.4.17 and the redesigned page
itself — no AI-generated mockups.

## Files

```
website/
├── index.html              # landing page: header → hero → story → features → details → setup → downloads → pricing → FAQ → get-started CTA → footer
├── assets/
│   ├── style.css           # full theme via CSS variables (sage & cream palette, arch frames, glass cards, responsive nav)
│   ├── main.js             # mobile nav toggle, reveal-on-scroll, GitHub direct-download resolver
│   └── img/
│       ├── hero-device.png # real day-theme Player device crop (hero arch)
│       ├── studio-edit.png # real Studio dark Inspector crop (story arch)
│       ├── system-panel.png# real System panel: Audio, Updates v2.4.17, Deck transport (BT-only)
│       └── light-panel.png # real LED matrix / light control crop
└── README.md
```

## Design tokens

| Token | Value | Use |
|---|---|---|
| `--background-color` | `#FAF9F6` | Page cream |
| `--surface-color` | `#F1F4EB` | Alternating section surface |
| `--footer-bg` | `#EAEEDF` | Footer band |
| `--primary-color` / `--accent-color` | `#4A6B53` / `#588157` | Sage headings, buttons, links, accents |
| `--button-color` | `#C0CFB2` | Soft pill buttons |
| `--primary-hover` | `#A5BA95` | Button hover |
| `--text-color` / `--text-muted` | `#1F2E23` / `#4B6353` | Body / secondary text |
| `--font-heading` | `Lora`, Georgia, serif | Section headings & hero H1 |
| `--font-logo` | `Playfair Display`, Georgia, serif | NexusDeck wordmark |
| `--font-body` | `Montserrat`, system-ui, sans-serif | Body, nav, labels, buttons |

Fonts are loaded from Google Fonts (Playfair Display, Lora, Montserrat) with
system fallbacks; the layout still works offline.

## Real screenshots

The images in `assets/img/` are cropped from real captures stored in
`docs/video-images/real/`:

- `hero-device.png` ← real day-theme Player view (device crop)
- `studio-edit.png` ← real Studio dark theme with Profiles + Inspector
- `system-panel.png` ← real System panel (updates, audio, Bluetooth-only transport)
- `light-panel.png` ← real WS2812B LED control panel

Re-capture from the live app if the UI changes; avoid replacing these with
generated mockups.

## Sections

| Anchor | Purpose |
|---|---|
| `#top` | Split hero with arch-framed real device, pill CTAs, trust badges, floating status note |
| `#about` | Story / "why it exists" with arch-framed Studio screenshot and stat cards |
| `#features` | 6 feature cards: Wi-Fi, Bluetooth LE (`NaxusKey`), Bluetooth-only, Studio merged buttons, actions & widgets, security/updates |
| `#details` | 4-detail grid + asymmetric real System panel image |
| `#setup` | 3-step quick start (flash, install companion, open `https://nexusdeck/`) |
| `#download` | Windows installer, ESP32 firmware, Linux companion cards (`data-download` hooks) + SHA-256 checksum note |
| `#pricing` | Free / Pro / Full device plans (Gumroad links) |
| `#faq` | Collapsible FAQ including the Arabic line (`dir="rtl" lang="ar"`) |
| `#get-started` | Closing CTA with latest release card (v2.4.17) |
| Footer | Three-column sage footer with quick links, resources and small print |

## Direct downloads (no GitHub releases page)

All download buttons point to
`releases/latest/download/<fixed-name>` and never send visitors to the releases
page. The fixed-name assets are produced by `.github/workflows/release.yml` on
every tag:

| Asset | Produced by |
| --- | --- |
| `NexusDeck-Setup-latest-windows-x64.exe` (+ `.sha256`) | build-installer-windows |
| `firmware-esp32-2432S028-latest.bin` (+ `.sha256`) | build-firmware |
| `NexusDeck-latest-linux-x64.tar.gz` (+ `.sha256`) | build-linux |

`assets/main.js` resolves the buttons through the GitHub API
(`releases/latest`) and swaps the hrefs for the newest matching asset, so the
buttons work immediately — even before the first release that carries the
`latest` names. Keep the `MATCH` regexes intact when editing `main.js`.

## TODO before launch — store (Gumroad)

The `#pricing` section ships with placeholder store links/prices:

- [ ] Create the two Gumroad products and put the **real URLs** in `index.html`:
  - `https://mostafaelwakil.gumroad.com/l/nexusdeck-pro` → your real Pro product URL
  - `https://mostafaelwakil.gumroad.com/l/nexusdeck-device` → your real device product URL
- [ ] Replace the **placeholder prices** ($14 Pro / $99 device) with your real ones.
- [ ] (Optional) Set a custom Gumroad subdomain, e.g. `nexusdeck.gumroad.com`.

## Publish to GitHub Pages

GitHub Pages serves static files straight from your repo — pick **one** of these options:

### Option A — deploy from `main` (root or `/docs`)

1. Go to your repo on GitHub → **Settings** → **Pages** (under "Code and automation").
2. Under **Build & deployment** → **Source**, choose **Deploy from a branch**.
3. Pick branch `main` and folder:
   - `/docs` — if you prefer to keep the repo root clean. Copy the contents of
     `website/` into a `docs/` folder and commit those instead.
   - `/ (root)` — only sensible if the repo root *is* the site.
4. Click **Save**. After a minute the site is live at
   `https://mostafa-elwakil.github.io/NexusDeck/`.

### Option B — dedicated `gh-pages` branch (recommended)

Keeps the repo root untouched:

```sh
git subtree push --prefix website origin gh-pages
```

Then in **Settings → Pages**, set Source = **Deploy from a branch**, branch =
`gh-pages`, folder `/ (root)`.

### Option C — GitHub Actions (already set up in this repo)

`.github/workflows/pages.yml` does exactly this and is already committed — no
need to create anything. Just set **Settings → Pages → Source = GitHub Actions**.
Every push to `main` that touches `website/` redeploys automatically.

## Test locally

```sh
cd website
python -m http.server 8080
```

Open http://localhost:8080 — the page is self-contained, so even just
double-clicking `index.html` works offline (fonts fall back to system serif/sans).

## Notes

- Fonts: Google Fonts with local system fallbacks — nothing else is fetched from
  the network except the GitHub Releases API call in `main.js`.
- Feature copy covers Wi-Fi and Bluetooth LE (`NaxusKey`), Bluetooth-only mode
  (Wi-Fi radio off), browser choice for URLs, focusing already-running apps,
  audio control, OTA/update checks, SHA-256 verification, merged buttons, Studio
  editor, live widgets, rich rendered pages and Arabic support.
- The Arabic FAQ line is `dir="rtl"` and `lang="ar"` for correct rendering.
- Mobile navigation toggles via `#nav-toggle` / `#nav-links` and closes on link
  click or `Escape`.
- Motion respects `prefers-reduced-motion`; scroll reveals fall back to visible
  when JavaScript is disabled.
