# Video Scene Cards (English)

This folder contains **16 ready-to-use scene cards (1920×1080 PNG)** for the
English NexusDeck explainer video (`../VIDEO_SCRIPT.md`).

The cards follow the redesigned website's editorial **sage & cream** theme
(inspired by the Site123 "Breathe & Balance" reference template) and embed
**real screenshots** captured from the live NexusDeck companion server / Studio
v2.4.17 and the redesigned landing page — no AI-generated mockups.

- Palette: cream `#FAF9F6`, sage `#588157` / `#4A6B53`, pill `#C0CFB2`, text `#1F2E23`, muted `#4B6353`
- Fonts: **Lora SemiBold** titles, **Playfair Display** logo, **Montserrat** body/labels
- Layout: arch-framed real screenshot on the right, glass status note, editorial text column on the left, scene counter pill, brand footer and progress bar

## Files

| Card | Scene | Real screenshot embedded | Duration |
|---|---|---|---|
| `s01-hook.png` | The Hook | `website/assets/img/hero-device.png` (live day-player device crop) | 10s |
| `s02-problem.png` | The Problem | `real/real-deck-player.png` | 12s |
| `s03-what-is.png` | What is NexusDeck? | `real/real-day-studio.png` | 18s |
| `s04-hardware.png` | Hardware: ESP32 CYD | `real/real-deck-widget.png` | 18s |
| `s05-first-boot.png` | First Boot: No Wi-Fi Required | `real/real-system-panel.png` | 28s |
| `s06-companion.png` | Companion App | `real/real-website-downloads.png` | 18s |
| `s07-studio.png` | Studio Editor & Merged Buttons | `real/real-action-list.png` | 20s |
| `s08-home.png` | The Home Screen | `real/real-day-player.png` | 16s |
| `s09-actions.png` | Actions | `real/real-action-config.png` | 36s |
| `s10-widgets.png` | Live Widgets & Rich Pages | `real/real-widget-config.png` | 16s |
| `s11-transport.png` | Wi-Fi, Bluetooth, or Both | `website/assets/img/system-panel.png` | 18s |
| `s12-security.png` | Security & Reliability | `real/real-security-panel.png` | 14s |
| `s13-updates.png` | Built-in Updates | `website/assets/img/system-panel.png` | 14s |
| `s14-who.png` | Who Is It For? | `real/real-mobile-player.png` | 14s |
| `s15-get-started.png` | Get Started | `real/real-website-hero.png` | 16s |
| `s16-outro.png` | Outro | `website/assets/img/hero-device.png` (bookend with S1) | 12s |

The `real/` folder also holds the full uncropped live captures used as sources
(`real-*.png`) — desktop Player in light/dark themes, Studio Inspector / Profiles
/ Actions / Widgets, System / Security / Transport panels, LED panel, mobile
player, and the redesigned website hero + downloads section.

## Style reference video

`style-reference.mp4` is a ~22-second 1920×1080 30fps motion style reference
built from 9 of the scene cards (`s01`, `s03`, `s04`, `s05`, `s07`, `s09`,
`s11`, `s15`, `s16`). It demonstrates the intended motion language: slow
editorial Ken Burns pushes/pulls, dip-to-cream transitions (no overlapping
typography), a warm ambient pad bed, and a clean fade in/out. Use it as the
motion/typography/color reference when assembling the full English video.

## Regenerate the cards

Requires Python 3 with Pillow:

```bash
pip install pillow
cd docs/video-images
python generate_cards.py
```

Font resolution order (optional — falls back to system serif/sans if absent):

1. `$NEXUSDECK_FONT_DIR`
2. `%TEMP%/nd-fonts` (Windows temp folder with `Lora.ttf`, `Playfair.ttf`, `Montserrat.ttf`)
3. `./fonts` next to `generate_cards.py`
4. system fallbacks (Georgia / DejaVu)

On this machine the fonts were placed in
`C:\Users\<user>\AppData\Local\Temp\nd-fonts` and Pillow in
`%TEMP%\nd-imgtools` (auto-added to `sys.path` if present).

Each card is rendered at 2× supersampling (3840×2160) and downscaled with Lanczos
to 1920×1080 for crisp arch curves and text.

## Notes

- Edit titles, subtitles, bullets, notes, crops, or image paths in the `SCENES`
  list at the top of `generate_cards.py`.
- Crop boxes are fractional `(left, top, right, bottom)` boxes on the source
  image; `pos` is the cover-fit focal point. `fit="contain"` letterboxes a
  screenshot inside the arch on a solid dark background (used for S4 so no tile
  labels are clipped).
- Do not regenerate the cards from AI mockups — if the UI changes, re-capture
  the real screenshot into `real/` (or `website/assets/img/`) first, then re-run
  the script.
- Required output format: **1920×1080 (16:9) PNG**.
