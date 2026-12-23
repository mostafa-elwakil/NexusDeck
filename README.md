# NexusDeck

A network-connected macro control deck built around the ESP32-2432S028 CYD display and a Windows companion simulator + Flask server.

## Features

- **12-button ESP32 touch interface** — fixed 4×3 grid in landscape mode, matching the web simulator exactly
- **Merged / spanning buttons** — widen or heighten any button to span 2+ adjacent grid cells (e.g. 2×1, 2×2) in Studio; merged cards draw larger on the ESP32 and web deck, covered cells are cleared after confirmation, and **Split 1×1** restores them
- **No hardcoded Wi-Fi or server IP** — on a blank deck the first boot shows an on-device **connection chooser**: tap **Bluetooth** to run without Wi-Fi (radio off, no portal), tap **Wi-Fi** for the `NexusDeck-Setup` captive portal, or tap **Wi-Fi Setup Portal** directly. Holding the top status bar for ~2.5s reopens the chooser anytime
- **~1 second profile synchronization** — the ESP32 polls the server every second; changing a profile on either side syncs to the other automatically
- **Real drawn icons** — button icons render as vector shapes on the ESP32 screen (play, clock, camera, envelope, gear, tomato, …), with text fallback for unknown icons
- **Live widgets with real countdowns on ESP32** — timer, stopwatch, clock, uptime, CPU/RAM
- **Home page** — boots into a main screen: top bar with outside temperature, next prayer, and date (each toggleable); big digital clock; four profile buttons labeled with the real profile names; Pomodoro button plus a back (`<`) button. Every profile grid shows a `< HOME` button in the status bar — tap it (or anywhere on the status bar, or the home clock circle) to return home
- **Pomodoro timer with full control + dedicated full-screen page** — focus / short break / long break cycles, configurable durations, tap = start/pause, double-tap = reset, hold = open page (START/PAUSE, RESET, BACK); phase end triggers a **backlight blink alert**
- **Profile switching from the ESP32** — a `Switch Profile` button cycles through all profiles (or jumps to a named one) and both screens update instantly
- **Background color control** — per-profile background synced from the web, overridable from the ESP32 setup portal color picker
- **Windows actions** — open URLs (in the system default browser or a browser you choose per button) and apps/commands, keyboard shortcuts (Ctrl/Alt/Shift/Win combos, function/media keys), **multi-step macros with pauses** (built in the Studio step editor, executed server-side so ESP32 buttons can run them), **Home Assistant device control** (lights, switches, scripts, scenes… via REST API), OBS Studio control (WebSocket), Docker, ping/HTTP checks, custom scripts. If an app is already running, its window is restored and brought to the front instead of launching a second copy
- **PC audio control (Windows + Linux)** — master volume slider, mute toggle and output-device selector in **⚙ Settings → Audio**, plus deck actions **Audio Volume** (up/down/set/mute/unmute/toggle) and **Audio Output Device** (next/previous/set) usable from buttons, macros, browser simulator and the ESP32. Windows uses Core Audio (`pycaw`/`comtypes`); Linux uses `pactl` (PulseAudio/PipeWire), `wpctl` (PipeWire) or `amixer` (ALSA fallback for volume/mute)
- **Wi-Fi or Bluetooth LE transport** — the deck reaches the companion over your LAN (Wi-Fi) or directly over Bluetooth LE as **`NaxusKey`** (no pairing needed). Bluetooth can run as the primary link with a warm Wi-Fi backup, or as **Bluetooth only (Wi-Fi off)** which turns the ESP32's Wi-Fi radio off completely
- **Native desktop app + Studio editor** — NexusDeck opens in its own desktop window (WebView2 on Windows, no browser tab or address bar) with the full deck UI, live widgets, Studio profile editor and system panels; every Apply syncs to the server and the ESP32. The same UI is still served at `https://nexusdeck/` for optional browser access
- **Built-in update check** — the companion itself checks GitHub Releases on startup and every 6 hours; when a newer version exists, the toolbar shows an **Update** button and **⚙ Settings → General → Updates** offers **Check now** plus a download link
- **Hardened companion server** — rate limiting, CORS restricted to localhost, input validation, command-injection protection

## Project Structure

```text
esp32-firmware/       PlatformIO Arduino firmware for ESP32-2432S028
streamdeck-simulator/ Desktop app UI, Studio profile editor, and Flask server
  server/             server.py, requirements.txt, profile_state.json, server_settings.json
  presets/            devops, media, obs, productivity profiles (all 4×3)
esp32-micropython/    MicroPython alternative implementation
```

## Requirements

- ESP32-2432S028 / CYD board
- Windows PC on the same network as the ESP32 for Wi-Fi (**2.4 GHz** — ESP32 does not support 5 GHz), or nearby for Bluetooth LE (no network required)
- Linux audio control needs one of `pactl` (`pulseaudio-utils`), `wpctl` (`wireplumber`) or `amixer` (`alsa-utils`) installed; output-device switching requires `pactl` or `wpctl`
- Python 3.8 or newer
- PlatformIO (for firmware builds)
- USB cable and an available serial port
- Windows Firewall must allow inbound TCP traffic on port `8765`
- Microsoft Edge WebView2 Runtime on Windows 10 (built into Windows 11 and current Edge installs); Linux uses a Chromium/Chrome/Edge `--app` window (or pywebview if installed)

## Download (No Python Needed)

Get the latest release from **GitHub → Releases**:

| File | Platform | Contents |
| --- | --- | --- |
| `NexusDeck-Setup-vX.Y.Z-windows-x64.exe` | Windows 10/11 64-bit | **Recommended installer**: maps + trusts `https://nexusdeck/` (one UAC prompt), optional desktop icon + start at logon |
| `NexusDeck-vX.Y.Z-windows-x64.zip` | Windows 10/11 64-bit | Portable: `NexusDeckCompanion.exe` + launcher, UI built in |
| `NexusDeck-vX.Y.Z-linux-x64.tar.gz` | Linux 64-bit (Ubuntu 22.04+) | Portable binary + launcher + `install.sh` installer |
| `firmware-esp32-2432S028-vX.Y.Z.bin` (+ `.sha256` files) | ESP32-2432S028 (CYD) | Ready-to-flash firmware |

1. **Windows**: run the `Setup-*.exe` installer — or extract the zip and run `Run-NexusDeck.bat`.
   **Linux**: extract the tarball and run `./install.sh` (add `--enable-background` to start at login, `--uninstall` to remove) — or just run `./run-nexusdeck.sh` portably.
2. NexusDeck opens in its own desktop window — no browser needed. The companion also still serves `https://nexusdeck/` (or `http://localhost:8765/` on portable copies) for the ESP32 and optional browser access.
3. Your profiles/settings are saved next to the executable and survive updates — just overwrite the old executable with the new one.

### Verify downloads (SHA-256)

Every release asset has a matching `.sha256` file, and the release workflow
verifies every checksum before publishing (it fails if a hash does not match or
if an asset is missing its checksum).

**Windows (PowerShell):**
```powershell
Get-FileHash .\NexusDeck-Setup-latest-windows-x64.exe -Algorithm SHA256
Get-Content .\NexusDeck-Setup-latest-windows-x64.exe.sha256
```
Compare the two hashes (case-insensitive); they must match.

**Linux:**
```bash
sha256sum -c NexusDeck-latest-linux-x64.tar.gz.sha256
sha256sum -c firmware-esp32-2432S028-latest.bin.sha256
```

### Run in background (autostart at login)

Click the **⚙ Settings** button in the app toolbar and turn on **Run in background**:
- **Windows**: creates a Startup-folder shortcut (per-user, no admin) that launches minimized — no console popup at logon. Turn it off to remove it.
- **Linux**: installs a `--user` systemd service. Turn it off to remove it.
- The **Updates** row shows the running version and checks GitHub Releases automatically (on startup and every 6 hours); **Check now** forces an immediate check and **Download update** opens the installer when a newer release exists. The toolbar also shows an **Update** button whenever a newer version is available.
- The **Quit** button in the same panel stops the server (relaunch it from the app menu / shortcut).
- Closing the desktop window keeps the companion server running in the background so your ESP32 never disconnects. Relaunching NexusDeck attaches a fresh window to that running server.

> **Windows note:** the `.exe` is unsigned, so SmartScreen may show an "Unknown publisher" prompt on first run — click *More info → Run anyway*. Since v2.4.17 the installer stores the payload uncompressed (the companion exe is already compressed by PyInstaller), which avoids the nested-compression pattern that made Kaspersky flag v2.4.16 as `Trojan.Win64.Agent` even though the companion exe itself scanned clean. If another engine still flags it, verify its SHA-256 above, then add an exclusion or report it as a false positive instead of disinfecting — the portable zip is always a clean fallback. The installer also auto-closes a running instance before updating.
>
> The installed/portable `.exe` shows **no console window at all** — launching it opens the NexusDeck desktop window, and closing that window leaves the companion running silently in the background. Server logs go to `companion.log` in the state folder above. To stop it: app **⚙ Settings → General → Quit**, Task Manager (`NexusDeckCompanion.exe`), or `taskkill /IM NexusDeckCompanion.exe /F`. Start-at-logon passes `--minimized` so no window pops up at login.

> Every push of a version tag (e.g. `git tag v1.0.0 && git push origin v1.0.0`) builds and publishes these files automatically via GitHub Actions.

## Start the Simulator (From Source)

From the repository root, run:

```powershell
cd streamdeck-simulator
.\run_simulator.bat        # Windows
```

```bash
cd streamdeck-simulator
chmod +x run_simulator.sh && ./run_simulator.sh   # Linux
```

A native NexusDeck desktop window opens automatically and the companion also listens on:

```text
http://localhost:8765
```

The server must be running for profile synchronization and computer actions. The URL still works in a browser if you prefer (`python server.py --browser` forces browser mode; `--minimized` starts the server without a window for autostart/background use). On Linux, install `pywebview` + WebKit2 for a native GTK window; otherwise NexusDeck opens a dedicated Chromium/Chrome/Edge `--app` window and falls back to the default browser only if none is installed.

## Configure the ESP32 (No Code Editing Needed)

Wi-Fi credentials, the server URL, and the background color are entered through a
captive portal — `esp32-firmware/include/config.h` values are **ignored** by the firmware.

1. Flash the firmware (see below) and power the ESP32.
2. On first boot the screen shows **“Choose connection”** with three touch buttons:
   - **Wi-Fi** — use saved Wi-Fi or continue to the setup portal,
   - **Bluetooth** (Only) — use the deck over Bluetooth LE with no Wi-Fi and the Wi-Fi radio turned off,
   - **Wi-Fi Setup Portal** — open `NexusDeck-Setup` directly.
   If nothing is tapped for 30s it defaults to Bluetooth only, so the deck is usable without any network.
3. For Wi-Fi setup, connect to the **`NexusDeck-Setup`** Wi-Fi network (password: `password123`).
4. Open **`http://192.168.4.1`** and enter:
   - your home/office Wi-Fi SSID + password,
   - **Server URL**, e.g. `http://192.168.1.50:8765` (your PC’s LAN IP — find it with `ipconfig`),
   - **Background color** from the picker (or leave it to follow the active profile),
   - optionally tick **Use Bluetooth only - Wi-Fi off** to skip Wi-Fi entirely and turn its radio off.
5. Save — the ESP32 restarts and connects automatically. Settings persist across reboots.

To change connection later, **hold the top status bar for ~2.5 seconds** to reopen the connection chooser (Wi-Fi, Bluetooth only, or the Wi-Fi setup portal).

> If the server PC gets a new DHCP address, just reopen the portal and update the Server URL —
> or reserve a static IP for the PC in your router to avoid this entirely.

### Bluetooth LE (optional, no Wi-Fi needed)

The ESP32 also speaks Bluetooth LE directly to the companion — no pairing, no router, no setup portal:

- The device always advertises as **`NaxusKey`** (shown on the boot splash); the status bar shows a **BT** dot — cyan while connected, orange while advertising.
- On first boot you can pick **Bluetooth** directly on the ESP32 screen — no `NexusDeck-Setup` portal and no Wi-Fi required; the Wi-Fi radio stays off. Hold the top status bar to reopen the chooser and switch back to Wi-Fi.
- Switch transport from the Studio selector:
  - **Wi-Fi (LAN)** — classic LAN transport.
  - **Bluetooth** — Bluetooth is primary; the deck keeps its Wi-Fi link warm as an automatic backup if Bluetooth drops.
  - **Bluetooth only (Wi-Fi off)** — Bluetooth only, with the Wi-Fi radio turned off completely.
- The companion scans for `NaxusKey` as soon as Bluetooth is selected; every API call travels over the BLE tunnel unchanged, and manual controls are at `/api/bt/connect`, `/api/bt/disconnect` and `/api/bt/status`.
- Bluetooth carries control only (buttons, profiles, LEDs, stats); music streaming always needs Wi-Fi.
- If Wi-Fi fails at boot, the BLE link starts automatically as a rescue path.

## Build and Upload Firmware

```powershell
cd esp32-firmware
pio run
pio run -t upload
pio device monitor --baud 115200
```

Close the serial monitor before uploading. Libraries (`TFT_eSPI`, `ArduinoJson`,
XPT2046 Touch, `WiFiManager`, `ESP8266Audio`, DHT, …) are fetched automatically
from `platformio.ini`. The firmware uses the `huge_app` partition (3MB app,
no OTA) to fit the MP3 decoder.

## Onboard Hardware (Speaker, SD Card, Sensors)

The CYD has more than a screen — all wired in `main.cpp` config defines:

| Part | Wiring (defaults) | What you get |
|---|---|---|
| Speaker (JST) | GPIO **26** (verify with multimeter) | Button clicks, pomodoro/timer alarms, error buzz. MP3 uses the internal DAC (pins 25+26). If silent, move the wire / change `SPEAKER_PIN`. |
| Micro SD | Built-in slot (SCK 18 / MISO 19 / MOSI 23 / **CS 5**) | `/profiles/*.json` auto-backup + offline boot (no WiFi → loads last profile, music/alarms keep working). `/mp3/*.mp3` music library. |
| DHT22 | Data → GPIO **22** (+ 3V3, GND) | Real room temperature on the home page (replaces the API value) + humidity in Serial log. Absent sensor = silently skipped. |
| PIR motion | OUT → GPIO **27** (+ 5V, GND) | Screen wakes on approach, sleeps after 90s idle (`PIR_IDLE_SEC`). Touch also wakes. |

**MP3 player:** copy `.mp3` files to the `music` folder inside the state dir (`Documents\NexusDeck\music\`), add a button with action **Music (SD MP3)** → tap opens the player (list, prev/play/stop/next, volume, tap track to play). Tracks stream from the companion over WiFi (server must run); playback stops when the page closes.
> Note: the onboard SD slot shares the touch SPI bus on this unit (first-init-wins) and cannot coexist with touch input, so SD support is disabled in firmware.

The CYD display uses these hardware connections:

| Function | GPIO |
| --- | ---: |
| TFT MISO | 12 |
| TFT MOSI | 13 |
| TFT SCLK | 14 |
| TFT CS | 15 |
| TFT DC | 2 |
| TFT backlight | 21 |
| Touch SCLK | 25 |
| Touch MISO | 39 |
| Touch MOSI | 32 |
| Touch CS | 33 |
| Touch IRQ | 36 |

## WS2812B LED Matrix (8x8, 64 LEDs)

أضِف مصفوفة LED قابلة للتخصيص (WS2812B-64) للوحة — تُسحب التعريفات من
`esp32-firmware/src/ledmatrix.h` وتعمل عبر أزرار النوع `ws2812`.

### التوصيل

| WS2812B | إلى |
| --- | --- |
| VCC (5V) | 5V من منفذ USB للوحة (أو مصدر 5V خارجي عند رفع السطوع) |
| GND | GND مشترك مع الـ ESP32 (إلزامي) |
| Din (Data In) | GPIO **22** — الرجل الثالثة في القابس الأبيض CN1 بلا لحام (باب Dupont) — DHT معطّل في الفيرموير |

> ملاحظات مهمة:
> - المنفذ يغذي مصفوفة من **USB فقط**، لذلك السطوع مقيد في الفيرم-وير حتى
>   **80** (من 255) — يكفي لمصباح حالة/زينة. للاستخدام الكامل السطوع استخدم
>   مصدر 5V خارجي ~4A وارفع `WS2812_BRIGHTNESS_MAX` في `ledmatrix.h`.
> - إذا كانت بكسلات الشبكة مقلوبة/مائلة، بدّل `WS2812_SERPENTINE` بين 0 و 1.
> - إذا كان الترتيب أزرق/أحمر معكوساً، غيّر `GRB` في `ledSetup()` إلى `RGB`.
> - البنود الافتراضية: السطوع 40، اللون سماوي (#008080)، والوضع المحفوظ يعود
>   تلقائياً بعد إعادة التشغيل (محفوظ في NVS namespace `leds`).

### التحكم من الاستوديو

1. شغّل خادم `streamdeck-simulator` (NexusDeck Companion).
2. افتح نافذة NexusDeck (تُفتح تلقائياً) — أو `http://localhost:8765/` في المتصفح إن أردت — واضغط `Ctrl+E` (Studio).
3. اختر زراً → **Action Type: WS2812 LED Matrix**.
4. حدد: **LED Mode** (Off / Solid / Rainbow / Breathe / Chase)، **Color**،
   و**Brightness (0–80)**، ثم **Apply Changes**.
5. المس الزر على الـ ESP32 — فتُطبَّق الإعدادات فوراً، ولا تنتقل الشبكة.

يمكن أيضاً تغيير الوضع ببرمجية HTTP على الجهاز نفسه (الأزرار تفعل ذلك):

```json
{"actionType": "ws2812", "actionData": {"mode": "rainbow", "brightness": 50}}
```

الوضع المتاح في `ledmatrix.h`: `off`, `solid`, `rainbow`, `breathe`, `chase`
(يستخدم رينبو/تشيس الكل من 64 بكسل بمصفوفة 8x8).

## Use the Device

1. Start the simulator server.
2. Power the ESP32 and complete the Wi-Fi setup portal (first boot only), or use Bluetooth-only mode with no Wi-Fi at all.
3. Use the NexusDeck desktop window that opens automatically (or open `http://localhost:8765/` in a browser).
4. Press `Ctrl+E` for Studio mode, edit buttons, and click **Apply Changes** — the ESP32 updates within ~1 second.
5. Touch a button on the ESP32 to execute its configured action on the companion computer.

### Navigation gestures (ESP32)

| Gesture | Result |
| --- | --- |
| Swipe left from the right screen edge | Back to the home page |
| Tap `< HOME` (status bar) | Back to the home page |
| Tap home clock circle | Open the button grid |

Buttons now execute on release, so a swipe never triggers the button under your finger.

### Pomodoro gestures (ESP32)

| Gesture | Result |
| --- | --- |
| Tap pomodoro button | Start / pause |
| Double-tap pomodoro button | Reset session |
| Hold pomodoro button (~1s) | Open dedicated full-screen page |
| Page buttons | START/PAUSE · RESET · BACK |

When a focus/break phase ends, the **backlight blinks for ~6 seconds** as the alert
(plus the on-screen `DONE!` flash). The timer keeps running if you leave the page.

### Switching profiles from the ESP32

Assign any button the **Switch Profile (Cycle)** action type in Studio (optionally with a
target profile name). Each press switches the server profile and refreshes both screens.

The serial monitor (115200 baud) prints Wi-Fi status, profile synchronization, touch coordinates, action payloads, and action responses.

## Web Studio Quick Reference

| Shortcut / Button | Action |
| --- | --- |
| `Ctrl+E` | Toggle Studio mode |
| `Ctrl+S` | Save current profile |
| `ESC` | Close Inspector |
| Apply Changes | Save + sync to server and ESP32 instantly |
| Test Action | Execute the selected button’s action from the browser |

## Server API

Base URL: `http://<pc-ip>:8765`

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/health` | GET | Server health check (includes `transport` and `bt_only`) |
| `/api/update-check` | GET | Compare the companion version with the latest GitHub release (cached 6 h; `?force=1` checks now) |
| `/api/system-stats` | GET | CPU/RAM stats for widgets |
| `/api/get-profile` | GET | Active profile (ESP32 polls this; sends `X-Server-IP`) |
| `/api/set-profile` | POST | Replace the active profile |
| `/api/execute-action` | POST | Execute an action (`open_app`, `run_command`, `obs_control`, `audio_volume`, `audio_output`, `switch_profile`, …) |
| `/api/audio/status` | GET | Current master volume, mute state, active output device and available output devices |
| `/api/audio/volume` | POST | Set master volume: `{"level": 0-100}`, `{"delta": ±N}`, `{"muted": true/false}` or `{"toggle_mute": true}` |
| `/api/audio/output` | POST | Switch output device: `{"device_id": "…"}` (optionally `device_name`), or `{"operation": "next" \| "previous"}` |
| `/api/device-status` | GET | Companion + ESP32 sync status for the app UI |
| `/api/settings` | GET/POST | Server/device settings database |
| `/api/set-background` | POST | Update active profile background color (`#rrggbb`) |
| `/api/set-esp-ip` | POST | Record the ESP32 address |
| `/api/open-app` | POST | Open an application (focuses an already-running instance instead of relaunching) |
| `/api/browsers` | GET | Browsers detected on the companion PC for the Studio URL picker |
| `/api/bt/status` | GET | Bluetooth link state (phase, device, Wi-Fi backup address) |
| `/api/bt/connect` | POST | Scan for and connect to `NaxusKey` over Bluetooth LE |
| `/api/bt/disconnect` | POST | Disconnect the Bluetooth LE link |
| `/api/keypress` | POST | Send a keyboard shortcut, e.g. `{"keys": "ctrl+c"}` |
| `/api/ha-control` | POST | Call an HA service, e.g. `{"domain":"light","service":"turn_on","entity_id":"light.bedroom"}` |
| `/api/ha-status` | POST | Check Home Assistant connectivity and token validity |
| `/api/profiles` | GET | Ordered profile names (P1–P4 mapping for the ESP32 home page) |
| `/api/home-info` | GET | Home-page data: server time/date, outside temperature, next prayer |
| `/api/run-command` | POST | Run a shell command |
| `/api/ping` | POST | Ping a host |
| `/api/http-proxy` | POST | Proxied HTTP check |
| `/api/obs-control` | POST | OBS WebSocket actions |
| `/api/obs-status` | POST | OBS connectivity + recording state |

Persistent server files (survive restarts) — one shared folder for installed
and dev copies, so they can never diverge (old copies migrate automatically,
newest file wins):

- Windows: `Documents\NexusDeck\` (visible + backed up) · Linux: `~/.local/share/nexusdeck/`
  - Override with `NEXUSDECK_DATA_DIR` env var (old `%APPDATA%\NexusDeck\`,
    Store-Python redirect, exe-dir and repo copies all migrate in).
  - `profile_state.json` — last active profile (written atomically)
  - `server_settings.json` — settings DB (ESP32 IP, ports, options)
  - `profiles_store.json` — every customized profile by name
  - `companion.log` — server logs (frozen builds)
  - `state_changes.log` — audit trail: every write with time + source
    (endpoint/IP), so nothing changes silently — see ⚙ Settings → Security & data → State folder & history
  - `backups/` — snapshot before every overwrite (newest 8 per file),
    restorable from ⚙ Settings or `POST /api/state/restore`
- `presets/*.json` — built-in profiles, all fixed to the 4×3 CYD layout
- Only one server instance runs at a time (a second launch exits with a message)

## Home Assistant Setup

1. In Home Assistant go to your user profile → **Security** → create a **Long-lived access token**.
2. In Studio, set any button action to **Home Assistant**. At the top of the action panel:
   - enter the **HA Server** URL (e.g. `http://192.168.1.50:8123`) and paste the token,
   - click **💾 Save server settings** (stored in `server_settings.json` on the PC only — never in profiles or git),
   - verify with **🔌 Test HA Connection**.
   - (Alternative: set `HA_URL` / `HA_TOKEN` environment variables and restart the server.)
3. Click **🔄 Load devices** to list every entity from your HA with live states, pick one from the dropdown — the Entity ID and domain fill in automatically.
4. A ready-made **Home Assistant** profile (lights, fan, plugs, scenes, lock, climate…) ships with the app — point its buttons at your own entity IDs via the device picker.

Buttons work from the web simulator, ESP32 hardware, and inside macros.

## Home Page Location Setup (Temperature + Prayer)

The home page clock and date work with no configuration. For temperature and prayer times, set your city once (free APIs, no keys needed):

```powershell
Invoke-RestMethod http://localhost:8765/api/settings -Method Post `
  -Body (@{ home_city='Cairo'; home_country='Egypt'; prayer_method=5 } | ConvertTo-Json) `
  -ContentType 'application/json'
```

Optional keys: `home_lat` / `home_lon` (skip geocoding), `prayer_method` (0–15, default 5). The ESP32 refreshes this data every minute while the home page is open.

### Home Screen Customization (Studio → Profiles → ESP32 home page)

- **Top bar widgets**: toggle Date, Prayer, and Temp individually (remaining ones spread evenly).
- **Screen brightness**: 10–100% slider ( applied instantly on the ESP32, backlight alerts still blink on top of it).

## Spotify Setup (Control + Now Playing on ESP)

Tap a **Spotify** button on the ESP32 to see the current track + transport
(prev/play/next). One-time setup (needs Spotify Premium + Spotify open on
phone/PC — the API drives your devices, sound comes from them):

1. Go to [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) → create an app.
2. App settings → add Redirect URI `http://localhost:8765/api/spotify/callback` (match your server port).
3. Open **⚙ Settings → Integrations → Spotify**: paste Client ID + Client secret → **Save** → **Connect** → approve.
4. Button actions: **Spotify Control** (Play/Pause/Next/Previous/Toggle/Now Playing).

Tokens stay on this PC only. **Forget** disconnects anytime.

## Audio Control (Volume + Output Device)

### ⚙ Settings → Audio
Open the **System** panel in the app toolbar to see and control the companion PC's audio:
- **Volume** slider (0–100%) and **Mute / Unmute** button.
- **Output** selector listing active playback devices; switching takes effect immediately.
- **🔄** refreshes devices (for example after plugging in headphones or installing a Linux audio backend).

### Deck buttons and macros
In Studio, choose action type **Audio Volume** (`volume_up`, `volume_down` with a step size, `set` with a level, `toggle_mute`, `mute`, `unmute`) or **Audio Output Device** (`next`, `previous`, `set` to a specific device). Both work from ESP32 buttons, the browser simulator, **Test Action**, and as steps inside **Macros**.

### Platform backends
- **Windows**: Core Audio via `pycaw` + `comtypes` (installed automatically by `requirements.txt` and bundled in the companion `.exe`).
- **Linux**: first available of `pactl` (PulseAudio/PipeWire), `wpctl` (PipeWire/wireplumber), or `amixer` (ALSA volume/mute only — switching outputs needs `pactl`/`wpctl`). The active backend is shown under the controls.
- If no backend or output device is available, the API returns a clear unsupported/unavailable error instead of failing silently.

## Google Calendar Setup

Tap a **Calendar** button on the ESP32 to see upcoming events on its screen (or test in the web simulator). Two ways to connect (in **⚙ Settings → Integrations → Google Calendar**):

**Easy (recommended): secret calendar link — no setup.**
1. Open [Google Calendar](https://calendar.google.com/) → ⚙ Settings → your calendar → **Integrate calendar** → copy the **Secret address in iCal format**.
2. Paste it in Studio and **Save**. Done — events (including recurring) flow within a minute.

**Advanced: Google login (OAuth).**
1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create a project → enable the **Google Calendar API**.
2. **APIs & Services → OAuth consent screen** → External → fill app name/email → add scope `.../auth/calendar.readonly` → add yourself as test user.
3. **Credentials → Create Credentials → OAuth client ID** → type **Web application** → add redirect URI `http://localhost:8765/api/google/callback` (match your server port).
4. Paste Client ID + Client secret → **Save** → **Connect** → approve in the Google tab.

Secrets/tokens stay on this PC only (like the HA token). **Forget** disconnects the OAuth login anytime.

## LAN Security (Pairing Token)

Every `/api/*` endpoint (except health check) requires auth:
- **Same-PC browsers are trusted automatically** (loopback needs nothing).
- **ESP32 + phones + other LAN devices** must send the pairing token
  (`X-NexusDeck-Token` header). Pair once:
  1. On the PC open **⚙ Settings → Security & data → LAN Security** → copy the token
     (🎲 New token rotates it; same-PC only).
  2. ESP: join **NexusDeck-Setup** WiFi → paste into **API token** → save.
  3. Phones: paste once in the same System section (remembered per browser).
- Without the token the server answers **401** (and logs the rejected IP).
  The ESP prints "API token rejected" hints to Serial.
- Run only on a trusted network: traffic is plain HTTP (the token stops
  other LAN clients, not passive eavesdroppers). Secrets live in
  `%APPDATA%\NexusDeck\server_settings.json` (user-private folder).

## Two Editions: Classic Board + S3 Board

- **Classic (this firmware, CYD ESP32)**: everything works through the
  companion over WiFi. No USB-HID: the classic ESP32 + CH340 has no native
  USB, so PC actions always go through the server.
- **S3 edition (planned)**: ESP32-S3 boards (e.g. Guition JC3248W535) with
  native USB → real USB-HID keyboard/mouse like OpenDeck, working with no
  app running.

## Rendered Pages (OpenDeck-style rich graphics)

Instead of primitives, the server can render each profile to a 320x240 JPEG
(Pillow, Arabic-shaped labels, icon glyphs) that the ESP32 displays with
TJpg_Decoder. Touch mapping is unchanged (same grid geometry).

- Studio → Profiles → enable **Rich rendered pages**, Save home settings.
- The device picks it up on the next home-info sync; any fetch failure
  falls back to native drawing automatically.

## Pretty URL: https://nexusdeck (primary address)

The Windows installer does all of this automatically (maps the name, generates
and trusts the self-signed cert). Manual equivalent — HTTPS runs alongside
plain HTTP, which the ESP32 keeps using:

1. **Name**: run `tools\setup-hostname.ps1` **as Administrator** (adds `127.0.0.1 nexusdeck` to hosts).
2. **HTTPS is on by default** (optional `NEXUSDECK_HTTPS_PORT`, default 443 — falls back to 8443; disable with `NEXUSDECK_HTTPS=0`). A self-signed cert is auto-created in the state folder on first start.
3. **Trust** (removes the browser warning): run `tools\trust-cert.ps1` **as Administrator**, then reopen the NexusDeck window (or restart the browser).
4. The desktop app prefers `https://nexusdeck/` when its certificate is trusted, otherwise it falls back to `http://localhost:8765/`. Open `https://nexusdeck/` in a browser too if you like — Studio detects the origin automatically. OAuth redirect URIs (Google/Spotify dashboards) must use the new origin if you use them.

## Tests

Regression tests guard the persistence fixes (settings must survive restarts):

```powershell
python -m unittest discover -s tests -t . -v   # server (isolated temp state dir, never touches yours)
node --test tests/profiles.test.js        # web: boot pulls server truth, never pushes stale cache
node --test tests/grid-spans.test.js      # web: span normalization / merge planning
```

## Notes

- For Wi-Fi, the ESP32 and computer must be on the same 2.4 GHz network; Bluetooth LE needs no network or pairing — just proximity to the companion computer.
- The grid is locked to 4×3 on both web and ESP32 — it cannot be resized, but individual buttons can span/merge adjacent cells (`colSpan`/`rowSpan`). Covered cells are stored empty so older profiles and firmware remain compatible.
- Keep `esp32-firmware/include/config.h` private (it is ignored by Git).
- The companion server executes configured computer actions, so run it only on a trusted network.
