# NexusDeck — Full Video Script (English, production-ready)

> **Concept:** A 16:9 explainer video, **~4:40 long**, that walks through NexusDeck
> from zero: the problem → the idea → the hardware → first boot → the companion app →
> Studio → actions → transport → security → updates → get started.
>
> **Production note:** AI video tools still distort real UI text and icons. Every
> scene card in `docs/video-images/` already embeds a **real screenshot** captured
> from the live NexusDeck app / Studio / redesigned website and carries the English
> on-screen copy. Use those cards as the base layer, and record real 1080p screen
> takes for the app scenes (S5–S13). AI is only for background textures and
> transitions. The English prompts below are kept for optional b-roll.

---

## 1) Production Sheet

| Item | Value |
|---|---|
| Total duration | ~4:40 (16 scenes) |
| Format | 1920×1080 · 16:9 · 30fps |
| Language | English (clear, calm, confident) |
| Subtitles | Optional English SRT; burn-in only on muted autoplay versions |
| Fonts | **Lora SemiBold** for titles · **Playfair Display** for the logo · **Montserrat** for body & labels |
| Palette | Cream `#FAF9F6` · Surface `#F1F4EB` · Sage `#588157` / `#4A6B53` · Pill `#C0CFB2` · Text `#1F2E23` · Muted `#4B6353` |
| Visual style | Editorial sage-and-cream template: arch-framed real screenshots, rounded glass cards, soft shadows, pill buttons, thin sage rules |
| Music | Warm minimal electronic/editorial bed (110–115 BPM), ducked under voiceover |
| Scene cards | `docs/video-images/s01-hook.png` … `s16-outro.png` (1920×1080 PNG, real screenshots embedded) |
| Real stills | `docs/video-images/real/*.png` + `website/assets/img/*.png` |

**Visual identity across every scene (reuse in any prompt):**
> `soft cream #FAF9F6 editorial studio background with sage #588157 accents, warm natural window light, minimal rounded glass cards, subtle paper texture, arch-shaped image frames, 16:9, cinematic`

---

## 2) Scene by Scene

### S1 — The Hook · 0:00 – 0:10 (10s)

- **Scene card:** `docs/video-images/s01-hook.png` — real device crop from the live Player view (`website/assets/img/hero-device.png`).
- **Visual:** Open on the arch-framed real deck. Quick cut-in from the card to a close-up of the 12-key grid; a finger taps a tile and the highlight responds. Keep the motion simple and tactile.
- **On-screen text:** `One small screen. Your whole desk, within reach.` — then a small pill: `ESP32 CYD · 12 keys · Windows & Linux`
- **Voiceover (EN):**
  > "Imagine turning a ten-dollar ESP32 touchscreen into a full Stream Deck for your desk. Twelve keys. One tap each. Designed by you."
- **Sound / music:** Soft whoosh + warm beat drop on the first tap; music settles under the VO.
- **Optional b-roll prompt (EN):**
  > `Macro close-up of a fingertip tapping a bright 4x3 tile grid on a small landscape ESP32 touchscreen sitting on a clean cream desk, warm morning light, sage green accents, shallow depth of field, 16:9, no text`

---

### S2 — The Problem · 0:10 – 0:22 (12s)

- **Scene card:** `docs/video-images/s02-problem.png` — real Player view (`real/real-deck-player.png`).
- **Visual:** Quick montage of desktop friction: too many windows, repeated shortcuts, hunting for the audio slider. Cut back to the calm real deck as the answer. Keep the palette cream/sage even in the "friction" cuts so the tone stays editorial.
- **On-screen text:** `Everything takes too many steps.` — then bullets appear: `Window switching · Shortcuts · Audio settings · Again and again`
- **Voiceover (EN):**
  > "Every day it's the same dance: hunt through windows, repeat the same shortcuts, dig into audio settings, and start over again. Why isn't all of that on one button?"
- **Sound / music:** Light tense pulse, then a clean stop when the deck appears.
- **Optional b-roll prompt (EN):**
  > `Clean editorial overhead shot of a busy desk with many open windows on a monitor, hand moving quickly between mouse and keyboard, cream tones with muted sage shadows, soft natural light, cinematic, 16:9, no readable text`

---

### S3 — What is NexusDeck? · 0:22 – 0:40 (18s)

- **Scene card:** `docs/video-images/s03-what-is.png` — real Studio Player view (`real/real-day-studio.png`), focused on the live deck.
- **Visual:** Three labels orbit the arch frame — **Device**, **Companion**, **Studio** — connected by thin sage lines. The real deck sits in the center; a small sync check appears.
- **On-screen text:** `Device + Companion + Studio` — then `12-key touch deck · desktop companion · browser editor · ~1s sync`
- **Voiceover (EN):**
  > "NexusDeck is three pieces working as one: a 12-key ESP32 touch deck, a free companion app that runs actions on your computer, and Studio, a browser editor where you design every key and page. Changes sync in about a second."
- **Sound / music:** Light success chime as the three labels connect.

---

### S4 — Hardware: ESP32 CYD · 0:40 – 0:58 (18s)

- **Scene card:** `docs/video-images/s04-hardware.png` — real 12-tile deck close-up (`real/real-deck-widget.png`).
- **Visual:** Arch frame holds the real dark deck screenshot. Hardware callouts animate in around it: `2.8" touch`, `4×3 = 12 keys`, `8×8 WS2812B`, `PIR`, `DHT22`, `speaker`.
- **On-screen text:** `ESP32-2432S028 CYD · 2.8" touch · 4×3 = 12 keys` — then `8×8 LED matrix · PIR motion · DHT22 · speaker`
- **Voiceover (EN):**
  > "The hardware is the ESP32-2432S028 CYD: a 2.8-inch landscape touchscreen with a four-by-three grid. Add an 8 by 8 LED matrix, a PIR motion sensor, a temperature sensor, and a speaker for alerts."
- **Sound / music:** Soft interface ticks as each hardware callout lands.

---

### S5 — First Boot: No Wi-Fi Required · 0:58 – 1:26 (28s)

- **Scene card:** `docs/video-images/s05-first-boot.png` — real System panel (`real/real-system-panel.png`) showing the Bluetooth-only deck connection.
- **Visual:** **[Real screen recording preferred]** Start on the real ESP32 first-boot chooser: `Wi-Fi` · `Bluetooth only` · `Wi-Fi setup portal`. A finger taps **Bluetooth only**. Show the status dot turning sage and the companion panel confirming `NaxusKey` with no pairing. Then show the Wi-Fi radio off, and a small hold-timer ring (`2.5s`) on the status bar.
- **On-screen text:** `Wi-Fi · Bluetooth only · Wi-Fi setup portal` — then `NaxusKey appears with no pairing · Wi-Fi radio off` — then `Idle 30s → Bluetooth auto-selects · Hold status bar 2.5s to re-choose`
- **Voiceover (EN):**
  > "And here's the best part: no router, no Wi-Fi setup, no pairing. On first boot the deck asks how to connect: Wi-Fi, Bluetooth only, or a setup portal. Leave it untouched for thirty seconds and Bluetooth is selected automatically. It appears as NaxusKey and connects instantly, with the Wi-Fi radio completely off. To choose again, just press and hold the status bar for two and a half seconds."
- **Sound / music:** Bluetooth connect beep when the status dot lights; quiet bed under the explanation.
- **Real shot to record:** ESP32 first-boot screen (4s), tapping Bluetooth and status dot lighting (3s), companion panel showing `Deck connection · Bluetooth only (Wi-Fi off) · NaxusKey` (4s).

---

### S6 — The Companion App · 1:26 – 1:44 (18s)

- **Scene card:** `docs/video-images/s06-companion.png` — real downloads section of the redesigned site (`real/real-website-downloads.png`), Windows installer card.
- **Visual:** **[Real screen recording]** Show the live site's download section. Cursor clicks **Windows installer**; cut to the installer running and `https://nexusdeck/` opening without a certificate warning. Overlay a small terminal card verifying the `.sha256` file.
- **On-screen text:** `Windows Setup.exe · Portable ZIP · Linux tar.gz` — then `https://nexusdeck` — then `Verify the published SHA-256`
- **Voiceover (EN):**
  > "On your computer, install the companion app: a Windows setup that maps nexusdeck automatically, a portable ZIP, or a Linux package. It runs quietly in the background. Every release publishes a SHA-256 checksum so you can verify the download."
- **Sound / music:** Clean UI clicks + a soft confirmation chime.

---

### S7 — Studio Editor & Merged Buttons · 1:44 – 2:04 (20s)

- **Scene card:** `docs/video-images/s07-studio.png` — real Studio Inspector (`real/real-action-list.png`) with merge controls and Split 1×1.
- **Visual:** **[Real screen recording]** Press `Ctrl+E`, pick a key, change its icon/label/color. Merge two cells into `2×1`, then into `2×2`, and press `Split 1×1` to restore. Click **Apply Changes**; cut to the physical deck updating.
- **On-screen text:** `Ctrl+E = Studio` — then `Merge 2×1 / 2×2 · Split 1×1` — then `Apply Changes → deck syncs in ~1s`
- **Voiceover (EN):**
  > "Press Control plus E to open Studio. Pick any key and change its icon, label, and color. Merge cells into wider or taller buttons — two by one, two by two — and split them back to one by one anytime. Hit Apply Changes and the deck updates in about a second."
- **Sound / music:** Soft snap on merge, light whoosh on sync.

---

### S8 — The Home Screen · 2:04 – 2:20 (16s)

- **Scene card:** `docs/video-images/s08-home.png` — real day-theme Player view (`real/real-day-player.png`).
- **Visual:** **[Real screen recording]** Close shots of the home screen: clock, date, temperature, prayer times, four profile shortcuts, and the Pomodoro page (Start / Pause / Reset). Finish with a swipe from the screen edge back to home.
- **On-screen text:** `Clock · Date · Temperature · Prayer times` — then `4 profile shortcuts + Pomodoro`
- **Voiceover (EN):**
  > "The home screen keeps useful info close: a large clock, date, temperature, prayer times, four profile shortcuts, and a full Pomodoro timer with start, pause, and reset. Swipe from the edge or tap the status bar to go back."
- **Sound / music:** Soft clock tick layered lightly into the music.

---

### S9 — Actions: What the Buttons Can Do · 2:20 – 2:56 (36s)

- **Scene card:** `docs/video-images/s09-actions.png` — real Studio action config (`real/real-action-config.png`).
- **Visual:** **[Real screen recording + quick cuts]** Start in the Studio Inspector with the real **Action Type** list (`Open URL`, `Open Application`, `Run Command`, `Keyboard Shortcut`, `Audio Volume`, `Audio Output Device`, `Home Assistant`, `OBS Control`, `Copy Text`, `HTTP Health Check`, `Ping Host`, `Docker Command`, `Switch Profile`, `Calendar (Google)`, `Spotify Control`, `Music (SD MP3)`, `WS2812 LED Matrix`, `Macro`, `Live Widget`). Then demonstrate four fast examples: opening an app (focusing the running window), an OBS Control button, a Home Assistant toggle, and changing audio output.
- **On-screen text:** `Apps & URLs · choose your browser` — `Keyboard shortcuts & multi-step macros` — `OBS · Home Assistant · Spotify · Calendar` — `Audio · WS2812 LEDs · Docker · Ping · HTTP · MP3`
- **Voiceover (EN):**
  > "Every button can do real work. Open an app or a URL — pick which browser to use, and bring an already-running app to the front instead of launching it twice. Run keyboard shortcuts or multi-step macros with delays. Control OBS Studio for streaming, Home Assistant lights, switches and scenes, Spotify, and Google Calendar. Adjust system volume or output device, drive the LED matrix, run Docker commands, ping a host, check HTTP endpoints, or play MP3s from the deck."
- **Sound / music:** Staccato UI ticks on each example; music lifts slightly through the list.

---

### S10 — Live Widgets & Rich Rendered Pages · 2:56 – 3:12 (16s)

- **Scene card:** `docs/video-images/s10-widgets.png` — real Studio Live Widget config (`real/real-widget-config.png`).
- **Visual:** **[Real screen recording]** Show a Timer counting down, Stopwatch running, CPU/RAM bars updating, and a richly rendered page with Arabic and English labels. Emphasize the crisp drawn icons and typography.
- **On-screen text:** `Timer · Stopwatch · CPU/RAM` — then `Vector icons · Rich rendered pages with Arabic support`
- **Voiceover (EN):**
  > "The deck also shows live information: timers, a stopwatch, CPU and RAM usage, and crisp vector icons. And richly rendered pages support Arabic and English text beautifully, instead of the default pixel font."
- **Sound / music:** Gentle chime; keep the bed light so UI feedback reads clearly.

---

### S11 — Transport: Wi-Fi, Bluetooth, or Both · 3:12 – 3:30 (18s)

- **Scene card:** `docs/video-images/s11-transport.png` — real System panel transport controls (`website/assets/img/system-panel.png`, bottom crop).
- **Visual:** **[Real screen recording]** Show the three transport buttons in the System panel: `Wi-Fi (LAN)`, `Bluetooth + Wi-Fi backup`, and `Bluetooth only (Wi-Fi off)`. Select Bluetooth-only so the status line shows `NaxusKey` and `Wi-Fi radio off`. Then briefly show the automatic rescue when Wi-Fi drops.
- **On-screen text:** `Wi-Fi (LAN) · Bluetooth + Wi-Fi backup · Bluetooth only` — then `Automatic rescue when Wi-Fi fails`
- **Voiceover (EN):**
  > "There are three ways to link the deck and your computer: classic Wi-Fi on your local network, Bluetooth with automatic Wi-Fi backup, or Bluetooth only with the Wi-Fi radio switched off. If Wi-Fi fails at runtime, Bluetooth takes over automatically as a rescue link."
- **Sound / music:** Connection pulse + soft confirm tone.

---

### S12 — Security & Reliability · 3:30 – 3:44 (14s)

- **Scene card:** `docs/video-images/s12-security.png` — real System security panel (`real/real-security-panel.png`) showing LAN pairing token.
- **Visual:** **[Real screen recording]** Show the System panel's **LAN Security (pairing token)** card with Save / Copy / New token buttons, then scroll past Google Calendar / Spotify connection cards. Cut to a file-folder / backup icon and a short audit-log highlight.
- **On-screen text:** `LAN pairing token · Local CORS · Rate limiting` — then `Automatic backups · Audit log`
- **Voiceover (EN):**
  > "Security is local-first: LAN devices pair with a token, CORS is restricted to the local machine, requests are rate-limited, and every change is backed up with an audit log."
- **Sound / music:** Subtle lock click.

---

### S13 — Built-in Updates · 3:44 – 3:58 (14s)

- **Scene card:** `docs/video-images/s13-updates.png` — real System panel Updates section (`website/assets/img/system-panel.png`) showing `v2.4.17` and **Check now**.
- **Visual:** **[Real screen recording]** Show the System panel's Updates card: `You're up to date (v2.4.17)`, `Check now`, and the note that it checks GitHub Releases at startup and every six hours. Then show the toolbar update badge state.
- **On-screen text:** `Automatic checks every 6 hours` — then `Update badge · One-click download inside the app`
- **Voiceover (EN):**
  > "NexusDeck checks GitHub Releases on startup and every six hours. When a new version is out, the toolbar shows an update badge and you can download it without leaving the app."
- **Sound / music:** Light notification chime.

---

### S14 — Who Is It For? · 3:58 – 4:12 (14s)

- **Scene card:** `docs/video-images/s14-who.png` — real mobile player view (`real/real-mobile-player.png`).
- **Visual:** Three quick lifestyle cuts in the cream/sage palette: a creator streaming, a developer at dual monitors, a smart-home desk with warm lighting. End on the real phone/browser player showing the same deck everywhere.
- **On-screen text:** `Content creators & streamers · Developers & DevOps · Smart home builders · Makers`
- **Voiceover (EN):**
  > "Whether you're a streamer switching scenes, a developer running macros and commands, or a smart-home builder, NexusDeck puts it all one tap away — on desktop, in the browser, or on your phone."
- **Sound / music:** Music lifts and opens up.

---

### S15 — Get Started · 4:12 – 4:28 (16s)

- **Scene card:** `docs/video-images/s15-get-started.png` — real redesigned website hero (`real/real-website-hero.png`).
- **Visual:** Show the live site hero and download section. Overlay a QR code to the GitHub repo and a clean line of release assets: `Setup.exe`, portable ZIP, Linux `.tar.gz`, firmware `.bin`, `.sha256`. Keep the URL on screen for the full 4 seconds.
- **On-screen text:** `Download. Flash. Enjoy.` — then `github.com/mostafa-elwakil/NexusDeck` — then `Free & open source · no account · no telemetry`
- **Voiceover (EN):**
  > "Everything is free and open source on GitHub: the Windows installer, portable ZIP, Linux package, and ready-to-flash firmware. No account, no telemetry — just verify the checksum, download, flash, and enjoy."
- **Sound / music:** Music reaches its peak, then eases into the outro.

---

### S16 — Outro · 4:28 – 4:40 (12s)

- **Scene card:** `docs/video-images/s16-outro.png` — real device crop bookending S1 (`website/assets/img/hero-device.png`).
- **Visual:** Calm end card with the NexusDeck wordmark and the real deck in the arch frame. Small pill CTAs fade in: **Star on GitHub**, **Share the video**, **Build your own**.
- **On-screen text:** `Star on GitHub · Share the project · Build your own` — with `github.com/mostafa-elwakil/NexusDeck` held at the bottom.
- **Voiceover (EN):**
  > "If this looks useful, star the project on GitHub and share it with a maker. Build your own deck, and share what you make. Thanks for watching."
- **Sound / music:** Warm final chord and gentle fade out.

---

## 3) Quick Storyboard Table

| Scene | Card file | Real screenshot used | Duration | On-screen headline |
|---|---|---|---|---|
| S1 | `s01-hook.png` | real Player device crop (`website/assets/img/hero-device.png`) | 10s | One small screen. Your whole desk, within reach. |
| S2 | `s02-problem.png` | `real/real-deck-player.png` | 12s | Everything takes too many steps. |
| S3 | `s03-what-is.png` | `real/real-day-studio.png` | 18s | What is NexusDeck? |
| S4 | `s04-hardware.png` | `real/real-deck-widget.png` | 18s | Built on the ESP32 CYD. |
| S5 | `s05-first-boot.png` | `real/real-system-panel.png` | 28s | No router. No pairing. |
| S6 | `s06-companion.png` | `real/real-website-downloads.png` | 18s | One install on your desktop. |
| S7 | `s07-studio.png` | `real/real-action-list.png` | 20s | Design keys. Merge layouts. |
| S8 | `s08-home.png` | `real/real-day-player.png` | 16s | A desk clock that gets to work. |
| S9 | `s09-actions.png` | `real/real-action-config.png` | 36s | One tap. Almost anything. |
| S10 | `s10-widgets.png` | `real/real-widget-config.png` | 16s | Live info. Rich pages. |
| S11 | `s11-transport.png` | `website/assets/img/system-panel.png` | 18s | Wi-Fi, Bluetooth, or both. |
| S12 | `s12-security.png` | `real/real-security-panel.png` | 14s | Locked down by default. |
| S13 | `s13-updates.png` | `website/assets/img/system-panel.png` | 14s | Always on the latest build. |
| S14 | `s14-who.png` | `real/real-mobile-player.png` | 14s | For makers of every kind. |
| S15 | `s15-get-started.png` | `real/real-website-hero.png` | 16s | Download. Flash. Enjoy. |
| S16 | `s16-outro.png` | real Player device crop (`website/assets/img/hero-device.png`) | 12s | Build your own. Share the build. |

---

## 4) Master Prompts

### A) Optional b-roll / transitions — Veo / Sora / Runway / Kling
```text
A 16:9 cinematic editorial b-roll shot for a DIY macro control deck.
Soft cream #FAF9F6 studio environment with sage #588157 accents and warm natural window light.
[INSERT SCENE DESCRIPTION]
Minimal rounded glass cards, arch-shaped frames, subtle paper texture, slow push-in or gentle parallax,
shallow depth of field, 4k, 30fps. No on-screen text, no logos.
```

### B) Voiceover — ElevenLabs / HeyGen
```text
English narrator, warm confident tone, neutral international English, measured pace
around 150 words per minute, slight enthusiasm on feature reveals, pause 0.3s between
sentences. 30–40 years old, clean studio audio, no background noise.
```

### C) Background music — Suno / Udio / ElevenLabs Music
```text
Warm minimal editorial tech promo, 112 BPM, soft piano and synth plucks, gentle marimba,
light organic pulse, optimistic and calm, no vocals, about 2 minutes 30 seconds with a
gentle intro and a clean fade-out.
```

### D) Thumbnail / cover image
```text
YouTube thumbnail, 16:9, cream #FAF9F6 background with sage #588157 accents, left side
reserved for a bold serif headline, right side a real ESP32 touchscreen deck with a
colourful 4x3 icon grid inside a rounded arch frame, soft natural shadows, crisp,
high contrast, editorial magazine style, no text.
```

---

## 5) Real Screen-Recording Shot List (S5–S13)

Record these takes from the live app/device in 1080p (OBS or Xbox Game Bar) and place
them over the matching scene cards. Stills from the same screens are already captured
in `docs/video-images/real/`.

1. `https://nexusdeck/` opens in the browser with no certificate warning — 4s.
2. ESP32 first-boot screen: `Wi-Fi` / `Bluetooth only` / `Wi-Fi setup portal` — 4s.
3. Tap Bluetooth; status dot lights; companion panel shows `NaxusKey` with no pairing — 3s.
4. Studio: `Ctrl+E` opens editor, then change one key's icon/label/color — 5s.
5. Merge two cells into `2×1`, then `2×2`, then `Split 1×1` — 5s.
6. Press **Apply Changes** and show the deck syncing in about one second — 4s.
7. Home screen: clock, date, temperature, prayer times, four profiles, Pomodoro — 4s.
8. Run four actions: open/focus an app, OBS Control, Home Assistant, audio output — 8s.
9. Live widgets: Timer / Stopwatch, CPU/RAM, LED panel — 3s.
10. System panel: transport buttons (Wi-Fi LAN / Bluetooth + Wi-Fi backup / Bluetooth only) and status — 4s.
11. System panel: Updates card (`v2.4.17`, Check now) — 3s.
12. Security card: LAN pairing token + connected services — 3s.

---

## 6) Production Tips

- **Use real UI recordings for the app** — AI-generated interfaces mangle labels and icons. The 16 scene cards already use real screenshots; keep the motion takes real too.
- **Stay consistent:** keep the same cream/sage palette, Lora headings, Montserrat labels, arch frames, and glass notes across every cut.
- **Pacing:** never cut away before the on-screen text can be read; the voiceover sets the tempo.
- **On-screen text:** 3–5 words per line, animate in with the sentence, clear out before the next scene.
- **Final CTA:** hold the GitHub URL and QR code on screen for a full 4 seconds.
- **Accessibility:** ship an English `.srt` file; keep contrast high (dark `#1F2E23` text on cream `#FAF9F6`).
- **Regenerate cards** after UI changes: run `python generate_cards.py` inside `docs/video-images/` (see `docs/video-images/README.md`).
