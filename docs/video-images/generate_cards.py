# -*- coding: utf-8 -*-
"""Generate 16 editorial scene cards (1920x1080 PNG) for the NexusDeck video.

Style follows the redesigned NexusDeck website and its reference template
(cream #FAF9F6, sage #588157, Lora / Playfair Display / Montserrat, arch frames
and soft glass notes). Every card embeds a REAL screenshot captured from the
live companion app / Studio / redesigned site — no AI mockups.

Requirements:
    pip install pillow

Fonts (optional — searched in this order):
    1. $NEXUSDECK_FONT_DIR
    2. %TEMP%/nd-fonts   (Lora.ttf, Playfair.ttf, Montserrat.ttf)
    3. ./fonts next to this script
    4. system fallbacks (Georgia / DejaVu)

Run on Windows or Linux:
    python generate_cards.py

Images are written next to this script as s01-hook.png ... s16-outro.png.
The real source screenshots live in ./real/ and ../../website/assets/img/.
"""
import os
import sys

# Optional local dependency folder (used during generation on this machine).
_extra = os.path.join(os.environ.get("TEMP", ""), "nd-imgtools")
if os.path.isdir(_extra) and _extra not in sys.path:
    sys.path.insert(0, _extra)

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
REAL = os.path.join(HERE, "real")
SITE_IMG = os.path.join(REPO, "website", "assets", "img")

W, H = 1920, 1080
S = 2  # supersampling factor for crisp curves

# Palette — mirrors website/assets/style.css
BG = (250, 249, 246)          # #FAF9F6
SURFACE = (241, 244, 235)     # #F1F4EB
FOOTER_BG = (234, 238, 223)   # #EAEEDF
SAGE = (88, 129, 87)          # #588157
PRIMARY = (74, 107, 83)       # #4A6B53
SAGE_DARK = (58, 90, 64)      # #3A5A40
BUTTON = (192, 207, 178)      # #C0CFB2
OLIVE = (163, 177, 138)       # #A3B18A
TEXT = (31, 46, 35)           # #1F2E23
MUTED = (75, 99, 83)          # #4B6353
BODY = (42, 62, 49)
SUBTITLE_BROWN = (84, 51, 35) # #543323


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


SAGE_SOFT = mix(BG, SAGE, 0.16)
SAGE_LINE = mix(BG, SAGE, 0.22)
BORDER = mix(BG, SAGE, 0.34)

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

FONT_DIRS = []
if os.environ.get("NEXUSDECK_FONT_DIR"):
    FONT_DIRS.append(os.environ["NEXUSDECK_FONT_DIR"])
if os.environ.get("TEMP"):
    FONT_DIRS.append(os.path.join(os.environ["TEMP"], "nd-fonts"))
FONT_DIRS.append(os.path.join(HERE, "fonts"))

FONT_FILES = {
    "lora": ["Lora.ttf", "Lora-VariableFont_wght.ttf"],
    "playfair": ["Playfair.ttf", "PlayfairDisplay.ttf", "PlayfairDisplay-VariableFont_wght.ttf"],
    "montserrat": ["Montserrat.ttf", "Montserrat-VariableFont_wght.ttf"],
}

FONT_FALLBACKS = {
    "lora": [r"C:\Windows\Fonts\georgia.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"],
    "playfair": [r"C:\Windows\Fonts\georgia.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"],
    "montserrat": [r"C:\Windows\Fonts\segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}

_FONT_PATH = {}
_FONT_CACHE = {}


def font_path(kind):
    if kind in _FONT_PATH:
        return _FONT_PATH[kind]
    found = None
    for d in FONT_DIRS:
        for name in FONT_FILES[kind]:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                found = p
                break
        if found:
            break
    if not found:
        for p in FONT_FALLBACKS[kind]:
            if os.path.isfile(p):
                found = p
                break
    if not found:
        raise RuntimeError(
            "No font found for %r. Set NEXUSDECK_FONT_DIR or place %s in ./fonts."
            % (kind, FONT_FILES[kind][0])
        )
    _FONT_PATH[kind] = found
    return found


def font(kind, size, weight=500):
    key = (kind, size, weight)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    f = ImageFont.truetype(font_path(kind), px(size))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    _FONT_CACHE[key] = f
    return f


# ---------------------------------------------------------------------------
# Geometry helpers (design coordinates are in 1920x1080 base units)
# ---------------------------------------------------------------------------

def px(v):
    return int(round(v * S))


def pxbox(x0, y0, x1, y1):
    return [px(x0), px(y0), px(x1), px(y1)]


def text_w(draw, text, f):
    return draw.textlength(text, font=f) / S


def wrap(draw, text, f, max_w):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if not cur or text_w(draw, trial, f) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_tracked(draw, x, y, text, f, fill, tracking):
    cx = px(x)
    for ch in text:
        draw.text((cx, px(y)), ch, font=f, fill=fill)
        cx += draw.textlength(ch, font=f) + px(tracking)


def tracked_w(draw, text, f, tracking):
    if not text:
        return 0
    total = 0.0
    for ch in text:
        total += draw.textlength(ch, font=f) / S
    return total + tracking * (len(text) - 1)


def draw_tracked_right(draw, x_right, y, text, f, fill, tracking):
    x = x_right - tracked_w(draw, text, f, tracking)
    draw_tracked(draw, x, y, text, f, fill, tracking)


# ---------------------------------------------------------------------------
# Scenes — every title/subtitle/bullet is English; `image` is a real screenshot.
# `crop` is a fractional (left, top, right, bottom) box on the source image;
# `pos` is the cover-fit focal point (0..1, 0..1).
# ---------------------------------------------------------------------------

SCENES = [
    dict(
        name="s01-hook",
        kicker="THE HOOK",
        title="One small screen.\nYour whole desk,\nwithin reach.",
        subtitle="Turn a $10 ESP32 touchscreen into your own Stream Deck.",
        bullets=[
            "12 tactile tap targets on a 4×3 grid",
            "Real companion app for Windows & Linux",
            "Design every key in your browser",
            "Open source · free to start",
        ],
        image=os.path.join(SITE_IMG, "hero-device.png"),
        crop=None,
        note=('ESP32 CYD · 2.8" touch', "Live over Bluetooth or Wi-Fi"),
    ),
    dict(
        name="s02-problem",
        kicker="THE PROBLEM",
        title="Everything takes\ntoo many steps.",
        subtitle="Window switching, shortcut hunting, audio settings — again and again.",
        bullets=[
            "Alt-tab through windows all day",
            "Repeat the same shortcuts by hand",
            "Open system settings to change audio",
            "Start over every single time",
        ],
        image=os.path.join(REAL, "real-deck-player.png"),
        crop=(0.31, 0.17, 0.69, 0.83),
        note=("12 taps vs. 12 steps", "One deck, one tap"),
    ),
    dict(
        name="s03-what-is",
        kicker="THE SYSTEM",
        title="What is\nNexusDeck?",
        subtitle="A touch deck, a desktop companion, and a browser Studio that work as one.",
        bullets=[
            "ESP32 touch deck with 12 keys",
            "Companion app runs actions on your PC",
            "Web Studio designs keys & pages",
            "Changes sync in about one second",
        ],
        image=os.path.join(REAL, "real-day-studio.png"),
        crop=(0.30, 0.05, 0.82, 0.94),
        note=("Device · Companion · Studio", "One connected system"),
    ),
    dict(
        name="s04-hardware",
        kicker="HARDWARE",
        title="Built on the\nESP32 CYD.",
        subtitle="ESP32-2432S028 — a 2.8-inch landscape touchscreen you flash yourself.",
        bullets=[
            "2.8\" touch display · 4×3 grid",
            "8×8 WS2812B LED matrix support",
            "PIR motion sensor · DHT22 · speaker",
            "Wi-Fi and Bluetooth on one board",
        ],
        image=os.path.join(REAL, "real-deck-widget.png"),
        crop=None,
        fit="contain",
        fit_bg=(10, 12, 20),
        note=("ESP32-2432S028", '2.8" touch · 12 keys'),
    ),
    dict(
        name="s05-first-boot",
        kicker="FIRST BOOT",
        title="No router.\nNo pairing.",
        subtitle="First boot asks how to connect — and Bluetooth-only is ready in seconds.",
        bullets=[
            "Wi-Fi · Bluetooth only · Setup portal",
            "NaxusKey appears with no pairing",
            "Idle 30 seconds → Bluetooth auto-selects",
            "Long-press the status bar 2.5s to re-choose",
        ],
        image=os.path.join(REAL, "real-system-panel.png"),
        crop=(0.39, 0.00, 1.00, 1.00),
        note=("NaxusKey · Bluetooth only", "Wi-Fi radio off · 2.8 ms"),
    ),
    dict(
        name="s06-companion",
        kicker="COMPANION APP",
        title="One install\non your desktop.",
        subtitle="Windows installer, portable ZIP, or Linux package — straight from the site.",
        bullets=[
            "Windows Setup.exe maps nexusdeck",
            "Portable ZIP and Linux tar.gz builds",
            "Runs quietly in the background",
            "Verify the published SHA-256 checksum",
        ],
        image=os.path.join(REAL, "real-website-downloads.png"),
        crop=(0.075, 0.43, 0.41, 1.00),
        note=("Windows · Linux", "Direct downloads · SHA-256"),
    ),
    dict(
        name="s07-studio",
        kicker="STUDIO EDITOR",
        title="Design keys.\nMerge layouts.",
        subtitle="Open Studio with Ctrl+E and shape your deck in the browser.",
        bullets=[
            "Pick icons, labels & colors per key",
            "Merge cells into 2×1 or 2×2 buttons",
            "Split back to 1×1 anytime",
            "Apply Changes → deck updates in ~1s",
        ],
        image=os.path.join(REAL, "real-action-list.png"),
        crop=(0.42, 0.02, 1.00, 1.00),
        note=("Ctrl+E opens Studio", "Apply Changes · sync ~1s"),
    ),
    dict(
        name="s08-home",
        kicker="HOME SCREEN",
        title="A desk clock\nthat gets to work.",
        subtitle="Clock, date, temperature, prayer times, four profiles and a Pomodoro timer.",
        bullets=[
            "Clock · date · temperature · prayer times",
            "Four profile shortcuts + Pomodoro",
            "Rich rendered pages with Arabic support",
            "Swipe the edge or tap the status bar to go back",
        ],
        image=os.path.join(REAL, "real-day-player.png"),
        crop=(0.31, 0.17, 0.69, 0.83),
        note=("Home · Pomodoro · Profiles", "Rich pages · Arabic-ready"),
    ),
    dict(
        name="s09-actions",
        kicker="ACTIONS",
        title="One tap.\nAlmost anything.",
        subtitle="Apps, URLs, shortcuts, macros, streaming, smart home and your audio.",
        bullets=[
            "Open apps & URLs · choose your browser",
            "Keyboard shortcuts & multi-step macros",
            "OBS · Home Assistant · Spotify · Calendar",
            "Audio · WS2812 LEDs · Docker · Ping · MP3",
        ],
        image=os.path.join(REAL, "real-action-config.png"),
        crop=(0.42, 0.00, 1.00, 1.00),
        note=("20 action types", "Focuses running apps"),
    ),
    dict(
        name="s10-widgets",
        kicker="LIVE WIDGETS",
        title="Live info.\nRich pages.",
        subtitle="Timers, system stats, LED lighting and fully rendered pages in Arabic or English.",
        bullets=[
            "Timer · stopwatch · Pomodoro",
            "CPU & RAM live widgets",
            "Vector icons drawn on the device",
            "Rich rendered pages with Arabic text",
        ],
        image=os.path.join(REAL, "real-widget-config.png"),
        crop=(0.41, 0.00, 1.00, 1.00),
        note=("Live Widget · Clock", "Timers · CPU/RAM · LED"),
    ),
    dict(
        name="s11-transport",
        kicker="TRANSPORT",
        title="Wi-Fi, Bluetooth,\nor both.",
        subtitle="Pick the link that fits your desk — and let Bluetooth rescue a failed Wi-Fi session.",
        bullets=[
            "Wi-Fi (LAN) — classic network link",
            "Bluetooth + Wi-Fi backup",
            "Bluetooth only (Wi-Fi radio off)",
            "Automatic rescue when Wi-Fi drops",
        ],
        image=os.path.join(SITE_IMG, "system-panel.png"),
        crop=(0.00, 0.235, 1.00, 1.00),
        note=("NaxusKey · touch-v21-ble", "Bluetooth only (Wi-Fi off)"),
    ),
    dict(
        name="s12-security",
        kicker="SECURITY",
        title="Locked down\nby default.",
        subtitle="Pairing tokens, local-only CORS, rate limiting and backups before every change.",
        bullets=[
            "LAN pairing token for phones & ESP32",
            "Local CORS + rate limiting",
            "Automatic backups before edits",
            "Audit log for every change",
        ],
        image=os.path.join(REAL, "real-security-panel.png"),
        crop=(0.40, 0.00, 1.00, 1.00),
        note=("LAN pairing token", "Local CORS · rate limits"),
    ),
    dict(
        name="s13-updates",
        kicker="UPDATES",
        title="Always on the\nlatest build.",
        subtitle="NexusDeck checks GitHub Releases at startup and every six hours.",
        bullets=[
            "Automatic update checks every 6 hours",
            "Update badge in the toolbar",
            "One-click download inside the app",
            "Current version shown at all times",
        ],
        image=os.path.join(SITE_IMG, "system-panel.png"),
        crop=None,
        note=("v2.4.17 · Check now", "Built-in GitHub update checks"),
    ),
    dict(
        name="s14-who",
        kicker="WHO IS IT FOR?",
        title="For makers\nof every kind.",
        subtitle="A deck on your desk, a player in your browser, a view on your phone.",
        bullets=[
            "Content creators & streamers",
            "Developers & DevOps teams",
            "Smart home builders",
            "Anyone who wants faster control",
        ],
        image=os.path.join(REAL, "real-mobile-player.png"),
        crop=None,
        pos=(0.5, 0.36),
        arch_w=620,
        note=("Desktop · Mobile · Browser", "Your deck follows you"),
    ),
    dict(
        name="s15-get-started",
        kicker="GET STARTED",
        title="Download.\nFlash. Enjoy.",
        subtitle="Everything is free and open source — no account, no telemetry, no GitHub detour.",
        bullets=[
            "Windows installer · portable ZIP · Linux",
            "Ready-to-flash ESP32 firmware binary",
            "github.com/mostafa-elwakil/NexusDeck",
            "Verify the SHA-256, then start building",
        ],
        image=os.path.join(REAL, "real-website-hero.png"),
        crop=(0.52, 0.13, 0.91, 0.795),
        note=("Free & open source", "Download · Flash · Enjoy"),
    ),
    dict(
        name="s16-outro",
        kicker="THANKS FOR WATCHING",
        title="Build your own.\nShare the build.",
        subtitle="Star NexusDeck on GitHub, share it with a maker, and flash your own deck.",
        bullets=[
            "Star the project on GitHub",
            "Share the video with a maker",
            "Build and share your own profiles",
            "More tutorials coming soon",
        ],
        image=os.path.join(SITE_IMG, "hero-device.png"),
        crop=None,
        note=("Open source · Free to start", "github.com/mostafa-elwakil/NexusDeck"),
    ),
]

ARCH_H = 810
ARCH_CENTER_X = 1425
ARCH_RADIUS_BOTTOM = 48


# ---------------------------------------------------------------------------
# Drawing building blocks
# ---------------------------------------------------------------------------

def make_background():
    w, h = px(W), px(H)
    base = Image.new("RGBA", (w, h), BG + (255,))
    blobs = [
        (1580, 110, 520, SAGE, 36),
        (1290, 1010, 420, OLIVE, 42),
        (130, 1045, 480, BUTTON, 44),
        (830, 30, 300, OLIVE, 24),
    ]
    for bx, by, r, col, alpha in blobs:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse(
            pxbox(bx - r, by - r, bx + r, by + r), fill=col + (alpha,)
        )
        layer = layer.filter(ImageFilter.GaussianBlur(px(110)))
        base = Image.alpha_composite(base, layer)
    return base


def arch_mask(size, inset, radius_bottom):
    """Mask for an arch-framed shape: semicircle top + rounded bottom corners."""
    w, h = size
    m = Image.new("L", size, 0)
    ins = px(inset)
    bw, bh = w - 2 * ins, h - 2 * ins
    if bw <= 0 or bh <= 0:
        return m
    top_r = bw / 2.0
    br = max(px(radius_bottom) - ins, 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle(
        [ins, ins + top_r - 2, ins + bw, ins + bh], radius=br, fill=255
    )
    d.ellipse([ins, ins, ins + bw, ins + bw], fill=255)
    return m


def load_cover(path, crop, pos, tw, th, fit="cover", fit_bg=(10, 12, 20)):
    im = Image.open(path).convert("RGB")
    if crop:
        cw, ch = im.size
        im = im.crop(
            (
                int(round(crop[0] * cw)),
                int(round(crop[1] * ch)),
                int(round(crop[2] * cw)),
                int(round(crop[3] * ch)),
            )
        )
    if fit == "contain":
        scale = min(tw / im.width, th / im.height)
        nw = max(1, int(round(im.width * scale)))
        nh = max(1, int(round(im.height * scale)))
        im = im.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGB", (tw, th), fit_bg)
        left = (tw - nw) // 2
        top = int(round((th - nh) * pos[1]))
        canvas.paste(im, (left, top))
        return canvas
    scale = max(tw / im.width, th / im.height)
    nw = max(tw, int(round(im.width * scale)))
    nh = max(th, int(round(im.height * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left = int(round((nw - tw) * pos[0]))
    top = int(round((nh - th) * pos[1]))
    return im.crop((left, top, left + tw, top + th))


def paste_arch(canvas, scene, box):
    x0, y0, x1, y1 = [px(v) for v in box]
    tw, th = x1 - x0, y1 - y0

    # soft elevated shadow
    sh_mask = arch_mask((tw, th), 0, ARCH_RADIUS_BOTTOM)
    full_sh = Image.new("L", canvas.size, 0)
    full_sh.paste(sh_mask, (x0, y0 + px(24)))
    full_sh = full_sh.filter(ImageFilter.GaussianBlur(px(32)))
    full_sh = full_sh.point(lambda p: int(p * 0.20))
    sh_layer = Image.new("RGBA", canvas.size, TEXT + (0,))
    sh_layer.putalpha(full_sh)
    canvas.alpha_composite(sh_layer)

    # sage border rim
    border_mask = arch_mask((tw, th), 0, ARCH_RADIUS_BOTTOM)
    border_layer = Image.new("RGBA", (tw, th), SAGE + (255,))
    border_layer.putalpha(border_mask.point(lambda p: int(p * 0.78)))
    canvas.alpha_composite(border_layer, (x0, y0))

    # real screenshot, cover-fitted inside the arch
    img_mask = arch_mask((tw, th), 2.6, ARCH_RADIUS_BOTTOM)
    cover = load_cover(
        scene["image"],
        scene.get("crop"),
        scene.get("pos", (0.5, 0.5)),
        tw,
        th,
        fit=scene.get("fit", "cover"),
        fit_bg=scene.get("fit_bg", (10, 12, 20)),
    ).convert("RGBA")
    cover.putalpha(img_mask)
    canvas.alpha_composite(cover, (x0, y0))

    # inner cream mat line
    m_out = arch_mask((tw, th), 16, ARCH_RADIUS_BOTTOM)
    m_in = arch_mask((tw, th), 17.6, ARCH_RADIUS_BOTTOM)
    ring = ImageChops.subtract(m_out, m_in)
    white = Image.new("RGBA", (tw, th), BG + (0,))
    white.putalpha(ring.point(lambda p: int(p * 0.65)))
    canvas.alpha_composite(white, (x0, y0))


def draw_note(canvas, nx, ny, nw, nh, title, sub):
    x, y, w, h = px(nx), px(ny), px(nw), px(nh)
    rr = px(26)

    # shadow
    sh = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle(
        [x, y + px(12), x + w, y + h + px(12)], radius=rr, fill=255
    )
    sh = sh.filter(ImageFilter.GaussianBlur(px(18))).point(lambda p: int(p * 0.20))
    shl = Image.new("RGBA", canvas.size, TEXT + (0,))
    shl.putalpha(sh)
    canvas.alpha_composite(shl)

    # blurred glass backdrop
    region = canvas.crop((x, y, x + w, y + h)).filter(
        ImageFilter.GaussianBlur(px(14))
    )
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=rr, fill=255)
    region.putalpha(mask)
    canvas.alpha_composite(region, (x, y))

    # translucent tint + border
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle(
        [x, y, x + w, y + h],
        radius=rr,
        fill=BG + (208,),
        outline=SAGE + (118,),
        width=max(1, px(1.2)),
    )
    canvas.alpha_composite(ov)

    # status dot + halo
    ov2 = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d2 = ImageDraw.Draw(ov2)
    cx, cy = x + px(32), y + h // 2
    r_halo = px(13)
    d2.ellipse(
        [cx - r_halo, cy - r_halo, cx + r_halo, cy + r_halo],
        fill=SAGE + (52,),
    )
    r_dot = px(6)
    d2.ellipse([cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot], fill=SAGE + (255,))
    canvas.alpha_composite(ov2)

    draw = ImageDraw.Draw(canvas)
    max_note_text = nw - 86
    f_title = font("montserrat", 16, 600)
    title_size = 16
    while title_size > 11 and text_w(draw, title, f_title) > max_note_text:
        title_size -= 0.5
        f_title = font("montserrat", title_size, 600)
    f_sub = font("montserrat", 12.5, 500)
    sub_size = 12.5
    while sub_size > 10 and text_w(draw, sub, f_sub) > max_note_text:
        sub_size -= 0.25
        f_sub = font("montserrat", sub_size, 500)
    draw.text((px(nx + 62), px(ny + 21)), title, font=f_title, fill=TEXT)
    draw.text((px(nx + 62), px(ny + 48)), sub, font=f_sub, fill=MUTED)


def draw_scene_card(scene, idx, out_dir):
    canvas = make_background()
    draw = ImageDraw.Draw(canvas)

    # ---- Top brand bar -----------------------------------------------------
    f_logo = font("playfair", 31, 600)
    draw.text((px(110), px(50)), "NexusDeck", font=f_logo, fill=SAGE)
    f_logo_sub = font("montserrat", 9.5, 700)
    draw_tracked(draw, 113, 94, "ESP32 MACRO DECK", f_logo_sub, SUBTITLE_BROWN, 2.5)

    # scene counter pill (top right)
    f_pill = font("montserrat", 12.5, 700)
    pill_txt = "SCENE %02d / 16" % (idx + 1)
    pill_w = tracked_w(draw, pill_txt, f_pill, 1.8) + 38
    pill_h = 34
    pill_x1 = 1810
    pill_x0 = pill_x1 - pill_w
    pill_y0 = 58
    pill_y1 = pill_y0 + pill_h
    pill_ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(pill_ov).rounded_rectangle(
        pxbox(pill_x0, pill_y0, pill_x1, pill_y1),
        radius=px(pill_h / 2),
        fill=BG + (170,),
        outline=SAGE + (105,),
        width=max(1, px(1.2)),
    )
    canvas.alpha_composite(pill_ov)
    draw = ImageDraw.Draw(canvas)
    draw_tracked_right(
        draw, pill_x1 - 18, pill_y0 + 10.5, pill_txt, f_pill, SAGE_DARK, 1.8
    )

    # ---- Arch-framed real screenshot (right column) ------------------------
    arch_w = scene.get("arch_w", 760)
    ax0 = ARCH_CENTER_X - arch_w / 2
    ax1 = ARCH_CENTER_X + arch_w / 2
    ay0 = 156
    ay1 = ay0 + ARCH_H
    paste_arch(canvas, scene, (ax0, ay0, ax1, ay1))

    # floating glass note overlapping the arch
    note_w, note_h = 370, 92
    note_x = max(940, ax0 - 88)
    note_y = ay1 - 168
    draw_note(canvas, note_x, note_y, note_w, note_h, scene["note"][0], scene["note"][1])

    # ---- Kicker / title / subtitle / bullets (left column) -----------------
    draw = ImageDraw.Draw(canvas)
    left_x = 110
    max_text_w = 820

    # kicker rule + label
    draw.rounded_rectangle(
        pxbox(left_x, 173, left_x + 40, 176), radius=px(1.5), fill=SAGE
    )
    f_kicker = font("montserrat", 14, 700)
    draw_tracked(
        draw, left_x + 56, 162, scene["kicker"], f_kicker, SAGE_DARK, 2.4
    )

    # title — auto-fit Lora SemiBold so explicit lines always fit
    title_lines = scene["title"].split("\n")
    title_size = 78
    f_title = font("lora", title_size, 600)
    while title_size > 52 and max(text_w(draw, ln, f_title) for ln in title_lines) > max_text_w:
        title_size -= 2
        f_title = font("lora", title_size, 600)
    line_h = title_size * 1.07
    y = 210
    for ln in title_lines:
        draw.text((px(left_x), px(y)), ln, font=f_title, fill=TEXT)
        y += line_h
    title_bottom = y

    # subtitle
    f_sub = font("montserrat", 22, 500)
    sub_lines = wrap(draw, scene["subtitle"], f_sub, 760)
    y = title_bottom + 16
    for ln in sub_lines:
        draw.text((px(left_x), px(y)), ln, font=f_sub, fill=MUTED)
        y += 34
    sub_bottom = y

    # divider
    div_y = sub_bottom + 24
    draw.rounded_rectangle(
        pxbox(left_x, div_y, left_x + 64, div_y + 3),
        radius=px(1.5),
        fill=SAGE,
    )

    # bullets
    f_bullet = font("montserrat", 21, 500)
    y = div_y + 30
    for bullet in scene["bullets"]:
        lines = wrap(draw, bullet, f_bullet, 754)
        cy = y + 14.5
        draw.ellipse(
            pxbox(left_x + 3, cy - 11, left_x + 25, cy + 11), fill=SAGE_SOFT
        )
        draw.ellipse(
            pxbox(left_x + 8.5, cy - 5.5, left_x + 19.5, cy + 5.5), fill=SAGE
        )
        for ln in lines:
            draw.text((px(left_x + 38), px(y)), ln, font=f_bullet, fill=BODY)
            y += 31
        y += 13

    # ---- Footer ------------------------------------------------------------
    draw.line(
        [(px(left_x), px(982)), (px(1810), px(982))],
        fill=SAGE_LINE,
        width=max(1, px(1)),
    )
    bar_x0, bar_x1, bar_y = left_x, 1810, 995
    draw.rounded_rectangle(
        pxbox(bar_x0, bar_y, bar_x1, bar_y + 4), radius=px(2), fill=SAGE_SOFT
    )
    fill_x1 = bar_x0 + (bar_x1 - bar_x0) * (idx + 1) / 16.0
    draw.rounded_rectangle(
        pxbox(bar_x0, bar_y, fill_x1, bar_y + 4), radius=px(2), fill=SAGE
    )

    f_foot_logo = font("playfair", 19, 600)
    f_foot = font("montserrat", 13.5, 500)
    f_foot_b = font("montserrat", 13.5, 600)
    base_y = 1042
    draw.text((px(left_x), px(base_y)), "NexusDeck", font=f_foot_logo, fill=SAGE_DARK, anchor="ls")
    logo_w = text_w(draw, "NexusDeck", f_foot_logo)
    draw.text(
        (px(left_x + logo_w + 12), px(base_y - 1)),
        "·  DIY macro control deck for your PC",
        font=f_foot,
        fill=MUTED,
        anchor="ls",
    )
    draw.text(
        (px(1810), px(base_y - 1)),
        "github.com/mostafa-elwakil/NexusDeck",
        font=f_foot_b,
        fill=MUTED,
        anchor="rs",
    )

    out_path = os.path.join(out_dir, scene["name"] + ".png")
    final = canvas.convert("RGB").resize((W, H), Image.LANCZOS)
    final.save(out_path, "PNG", optimize=True)
    return out_path


def main():
    rendered = []
    for i, scene in enumerate(SCENES):
        rendered.append(draw_scene_card(scene, i, HERE))
    for p in rendered:
        print("saved", p)


if __name__ == "__main__":
    main()
