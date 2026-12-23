# NexusDeck Simulator 🎮

**محاكي NexusDeck الافتراضي - Virtual macro control deck simulator**

محاكي واقعي ثلاثي الأبعاد لجهاز تحكم (Control Deck) يعمل الآن كتطبيق سطح مكتب بنافذة أصلية (وأيضاً في المتصفح عند الحاجة)، مع أزرار تفاعلية، ويدجت حية، ومحرر مرئي للتخصيص.

A realistic 3D virtual macro control deck simulator that runs in its own native desktop window (with optional browser access), featuring interactive buttons, live widgets, and a visual editor for customization.

---

## ✨ المميزات / Features

### 🎯 المميزات الأساسية / Core Features

- **أزرار LCD واقعية ثلاثية الأبعاد** / Realistic 3D LCD buttons with glassmorphism effects
- **تأثيرات ميكانيكية تفاعلية** / Physical press animations with haptic feedback
- **أصوات نقر اختيارية** / Optional click sounds using Web Audio API
- **أزرار مدمجة/ممتدة على عدة خلايا** / Merged/spanning buttons across 2+ adjacent grid cells (width/height in Studio, **Split 1×1** to restore)
- **تحكم صوت الكمبيوتر** / PC audio control: master volume slider, mute and output device selector in **⚙ Settings → Audio**, plus **Audio Volume** / **Audio Output Device** button actions and macro steps (Windows Core Audio or Linux `pactl`/`wpctl`/`amixer`)
- **دعم أحجام متعددة** / Multiple deck sizes:
  - NexusDeck Mini (3×2 = 6 buttons)
  - CYD NexusDeck (4×3 = 12 buttons)
  - NexusDeck Classic (5×3 = 15 buttons)
  - NexusDeck XL (8×4 = 32 buttons)

### 🚀 أنواع الإجراءات / Action Types

1. **إجراءات النظام** / System Actions:
   - فتح روابط (Open URLs) — مع اختيار المتصفح لكل زر أو المتصفح الافتراضي / choose a browser per button or use the system default
   - تشغيل برامج (Launch Applications)
   - تنفيذ أوامر PowerShell/CMD (Execute Shell Commands)
   - نسخ نصوص (Copy Text to Clipboard)

2. **إجراءات الشبكة** / Network Actions:
   - فحص صحة الروابط (HTTP Health Checks)
   - اختبار ping للسيرفرات (Ping Monitoring)
   - أوامر Docker (Docker Commands)

3. **إجراءات متقدمة** / Advanced Actions:
   - ماكرو متعدد الخطوات (Multi-step Macros)
   - التحكم في صوت الجهاز ومخرجاته (PC Audio Volume + Output Device)
   - التنقل بين الصفحات (Page Navigation)
   - سكربتات مخصصة (Custom Scripts)

4. **إجراءات OBS Studio** / OBS Studio Actions:
   - تغيير المشهد (Change Scene)
   - بدء/إيقاف/تبديل التسجيل (Start/Stop/Toggle Recording)
   - إظهار/إخفاء مصدر (Show/Hide Source)
   - فحص حالة اتصال OBS (OBS Connection Status Check)

### 📊 الويدجت الحية / Live Widgets

- **⏰ ساعة حية** / Live Clock (HH:MM:SS)
- **📅 تاريخ حي** / Live Date Display
- **📊 مراقب CPU و RAM** / CPU & RAM Monitor with gauges
- **⏱️ ساعة إيقاف** / Stopwatch (Start/Stop/Reset)
- **⏲️ مؤقت عد تنازلي** / Countdown Timer with alerts
- **📡 مراقب Ping** / Network Ping Monitor
- **⏳ وقت التشغيل** / Session Uptime Counter

### 🎨 محرر الاستوديو / Studio Editor

- **تعديل مرئي للأزرار** / Visual button editor with live preview
- **اختيار ألوان متقدم** / Advanced color picker with presets
- **محرر إجراءات سهل** / Easy-to-use action configuration
- **إدارة البروفايلات** / Profile management (Create/Load/Save/Delete)
- **استيراد وتصدير** / Import/Export profiles as JSON
- **معاينة فورية** / Live preview while editing
- **فحص التحديثات تلقائياً من GitHub** / Built-in update check against GitHub Releases (toolbar Update button + ⚙ Settings → General → Updates with **Check now** / **Download update**)

---

## 📦 التثبيت / Installation

### المتطلبات / Requirements

- **Windows 10/11 أو Linux** مع WebView2 Runtime (مدمج في Windows 11) أو متصفح Chromium/Chrome/Edge لنافذة التطبيق / Windows 10/11 or Linux with WebView2 Runtime (built into Windows 11) or Chromium/Chrome/Edge for the app window
- **Python 3.8+** (للسيرفر المساعد والتطبيق) / (for Companion Server + desktop app)

### خطوات التشغيل / Setup Steps

#### 1️⃣ تشغيل سريع (نافذة سطح المكتب) / Quick Start (Desktop App)

```bash
# Windows: شغّل run_simulator.bat / run run_simulator.bat
# Linux:   شغّل run_simulator.sh / run ./run_simulator.sh
# تُفتح نافذة NexusDeck الأصلية تلقائياً — بدون متصفح
# The native NexusDeck window opens automatically — no browser tab
```

#### 2️⃣ تشغيل كامل (مع السيرفر) / Full Setup (With Server)

**على Windows:**

```cmd
# تشغيل بنقرة واحدة
run_simulator.bat
```

**يدوياً / Manually:**

```bash
# 1. انتقل لمجلد السيرفر
cd streamdeck-simulator/server

# 2. أنشئ بيئة افتراضية (اختياري)
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate

# 3. ثبت المكتبات
pip install -r requirements.txt

# 4. شغل التطبيق (يفتح نافذة سطح المكتب ويشغل السيرفر معاً)
python server.py
# للوصول من المتصفح فقط: python server.py --browser
# للخلفية بدون نافذة:      python server.py --minimized
```

---

## 🎮 طريقة الاستخدام / Usage Guide

### وضع المشغل / Player Mode

الوضع الافتراضي لاستخدام الأزرار وتنفيذ الإجراءات.

Default mode for using buttons and executing actions.

- **انقر على زر** لتنفيذ إجراءه / Click a button to execute its action
- **الأزرار الحية** تتحدث تلقائياً / Live widgets update automatically
- **حالات الأزرار**: خامل (Idle)، مضغوط (Pressed)، قيد التنفيذ (Running)، نجاح (Success)، خطأ (Error)

### وضع الاستوديو / Studio Mode

وضع التعديل والتخصيص.

Editing and customization mode.

**تفعيل/إلغاء**: اضغط زر "Studio" أو `Ctrl+E`

**Activate**: Click "Studio" button or press `Ctrl+E`

#### تعديل زر / Editing a Button:

1. **انقر على الزر** الذي تريد تعديله / Click the button you want to edit
2. **لوحة Inspector** ستفتح على اليمين / Inspector panel opens on the right
3. **عدّل**: / Edit:
   - Label (النص)
   - Icon (الأيقونة أو إيموجي)
   - Background Color (اللون)
   - Action Type (نوع الإجراء)
   - Action Configuration (إعدادات الإجراء)
4. **اضغط "Apply Changes"** / Click "Apply Changes"
5. **اختبر الإجراء** بزر "Test Action" / Test with "Test Action" button

#### إدارة البروفايلات / Managing Profiles:

- **حفظ التعديلات**: `Ctrl+S` أو زر "Save" / Save changes: `Ctrl+S` or "Save" button
- **تحميل بروفايل**: من القائمة الجانبية / Load profile: from sidebar
- **إنشاء جديد**: زر "+ New Profile" / Create new: "+ New Profile" button
- **حذف بروفايل**: زر 🗑️ بجانب البروفايل / Delete: 🗑️ button next to profile
- **تصدير**: زر "Export" لحفظ كملف JSON / Export: "Export" button to save as JSON
- **استيراد**: زر "Import" لتحميل ملف JSON / Import: "Import" button to load JSON file

---

## ⚙️ واجهة برمجة السيرفر / Server API

السيرفر المساعد يوفر API endpoints لتنفيذ الإجراءات المتقدمة.

The Companion Server provides API endpoints for advanced actions.

### Endpoints:

#### `GET /api/health`
فحص حالة السيرفر / Check server health

```json
{
  "status": "ok",
  "server": "NexusDeck Companion Server",
  "version": "2.4.17",
  "transport": "wifi",
  "bt_only": false,
  "bt": { "connected": false, "phase": "idle" }
}
```

`transport` هي القناة المختارة (`wifi` أو `bt`) — الجهاز يقرأها ويبدّل الاتصال. وعند `bt_only: true` يتخلى الجهاز عن WiFi تماماً ويُغلق راديوه. / `transport` is the selected pipe (`wifi` or `bt`); the deck reads it and switches. With `bt_only: true` the deck abandons WiFi completely and turns its radio off.

#### `GET /api/system-stats`
الحصول على موارد النظام / Get system resource usage

```json
{
  "success": true,
  "cpu": 45.2,
  "ram": 62.5,
  "disk": 78.9
}
```

#### `POST /api/open-app`
فتح تطبيق / Open an application

```json
{
  "app": "code",
  "args": []
}
```

إذا كان التطبيق مفتوحاً بالفعل، تُحضر نافذته إلى المقدمة (وتُستعاد إن كانت مصغّرة) بدلاً من فتح نسخة ثانية.
If the app is already running, its window is brought to the front (restored if minimized) instead of starting a second copy.

#### `GET /api/update-check`
فحص أحدث إصدار على GitHub Releases ومقارنته بإصدار السيرفر الحالي (النتيجة محفوظة 6 ساعات؛ أضف `?force=1` لفحص GitHub فوراً) / Compare the running companion version with the latest GitHub release (cached 6 h; pass `?force=1` to check immediately)

```json
{
  "success": true,
  "update": {
    "available": true,
    "current": "2.4.17",
    "latest": "2.4.17",
    "status": "update-available",
    "name": "NexusDeck v2.4.17",
    "url": "https://github.com/mostafa-elwakil/NexusDeck/releases/download/v2.4.17/NexusDeck-Setup-latest-windows-x64.exe",
    "release_url": "https://github.com/mostafa-elwakil/NexusDeck/releases/tag/v2.4.17",
    "checked_at": 1760000000,
    "error": ""
  }
}
```

السيرفر المساعد نفسه يفحص GitHub عند التشغيل وكل 6 ساعات؛ عند وجود إصدار جديد يظهر زر **Update** في شريط الأدوات، وقسم **⚙ Settings → General → Updates** يعرض الإصدار الحالي وآخر فحص مع زرّي **Check now** و**Download update**.
The companion checks GitHub itself on startup and every 6 hours; when a newer release exists the toolbar shows an **Update** button, and **⚙ Settings → General → Updates** shows the current version, last check time, **Check now**, and **Download update**.

#### `GET /api/browsers`
قائمة المتصفحات المكتشفة على هذا الجهاز لاختيار متصفح فتح الروابط في الاستوديو / Browsers detected on this PC for the Studio open-url picker

```json
{
  "success": true,
  "browsers": [
    { "id": "chrome", "name": "Google Chrome", "exe": "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" },
    { "id": "edge", "name": "Microsoft Edge", "exe": "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" }
  ]
}
```

لاختيار المتصفح عند فتح رابط أرسل حقل `browser` مع إجراء `open_url` (قيمة فارغة = المتصفح الافتراضي):
To choose the browser for a URL send `browser` with the `open_url` action (empty = system default):

```json
{
  "actionType": "open_url",
  "actionData": "{\"url\": \"https://example.com\", \"browser\": \"chrome\"}"
}
```

#### `POST /api/run-command`
تنفيذ أمر / Execute a command

```json
{
  "command": "git status",
  "shell": "powershell"
}
```

#### `POST /api/ping`
فحص اتصال بمضيف / Ping a host

```json
{
  "host": "8.8.8.8"
}
```

#### `POST /api/obs-control`
التحكم في OBS Studio / Control OBS Studio

```json
{
  "operation": "set_scene",
  "scene": "Game",
  "host": "127.0.0.1",
  "port": 4455,
  "password": ""
}
```

**العمليات المتاحة / Available operations:**

| Operation | الوصف / Description | الحقول المطلوبة / Required fields |
|-----------|---------------------|-----------------------------------|
| `set_scene` | تغيير المشهد / Change scene | `scene` |
| `start_recording` | بدء التسجيل / Start recording | - |
| `stop_recording` | إيقاف التسجيل / Stop recording | - |
| `toggle_recording` | تبديل التسجيل / Toggle recording | - |
| `set_source_visibility` | إظهار/إخفاء مصدر / Show/hide source | `scene`, `source`, `visible` |

> ملاحظة: الحقول `host` و `port` و `password` اختيارية، ويمكن أيضًا ضبطها عبر متغيرات البيئة `OBS_WS_HOST` و `OBS_WS_PORT` و `OBS_WS_PASSWORD`.
>
> Note: `host`, `port` and `password` are optional and can also be set via environment variables `OBS_WS_HOST`, `OBS_WS_PORT`, `OBS_WS_PASSWORD`.

#### `POST /api/obs-status`
فحص حالة اتصال OBS وحالة التسجيل / Check OBS connectivity and recording state

```json
{
  "host": "127.0.0.1",
  "port": 4455,
  "password": ""
}
```

**الاستجابة / Response:**
```json
{
  "success": true,
  "connected": true,
  "obs_version": "30.0.0",
  "recording": false
}
```

---

## 🎥 إعداد التحكم في OBS / OBS Control Setup

لتفعيل أزرار OBS يجب تشغيل خادم WebSocket داخل OBS أولاً / To enable OBS buttons, first enable the WebSocket server inside OBS:

1. **افتح OBS Studio** / Open OBS Studio
2. **اذهب إلى**: `Tools → WebSocket Server Settings` / Go to: `Tools → WebSocket Server Settings`
3. **فعّل**: ✅ `Enable WebSocket server`
4. **تأكد من المنفذ**: `4455` (الافتراضي) / Confirm port: `4455` (default)
5. **كلمة المرور**: إن وُجدت، أدخلها في إعدادات زر OBS داخل الاستوديو أو اضبط `OBS_WS_PASSWORD` / If set, enter it in the OBS button settings in Studio mode or set `OBS_WS_PASSWORD`
6. **اختبر الاتصال**: في وضع الاستوديو (`Ctrl+E`)، اختر `OBS Control` ثم اضغط `🔌 Test OBS Connection` / Test: in Studio mode (`Ctrl+E`), pick `OBS Control` then click `🔌 Test OBS Connection`

**إنشاء بروفايل OBS جاهز:** يوجد بروفايل مدمج باسم **OBS Studio** يحتوي على أزرار جاهزة (تغيير المشاهد، الكاميرا، بدء/إيقاف/تبديل التسجيل). عدّل أسماء المشاهد والمصادر لتطابق إعداداتك في OBS.

**Ready OBS profile:** A built-in profile named **OBS Studio** ships with ready buttons (scene switching, camera, start/stop/toggle recording). Edit the scene/source names to match your OBS setup.

---

## 🎨 تخصيص البروفايلات / Profile Customization

### مثال على بروفايل JSON / Example Profile JSON:

```json
{
  "name": "My Custom Profile",
  "size": "cyd",
  "rows": 3,
  "cols": 4,
  "buttons": [
    {
      "label": "VS Code",
      "icon": "💻",
      "color": "#007acc",
      "action": {
        "type": "open_app",
        "app": "code"
      }
    },
    {
      "label": "",
      "icon": "🕐",
      "color": "#1a1a3e",
      "widget": {
        "type": "clock"
      }
    }
  ]
}
```

### البروفايلات الجاهزة / Pre-built Profiles:

- **DevOps Dashboard**: أدوات المطورين / Developer tools
- **Media Control**: التحكم بالوسائط + تسجيل OBS / Media controls + OBS recording
- **OBS Studio**: تحكم كامل في OBS (مشاهد، كاميرا، تسجيل) / Full OBS control (scenes, camera, recording)
- **Productivity**: أدوات الإنتاجية / Productivity apps

---

## 📶 توصيل الجهاز: WiFi أو Bluetooth / Deck transport: WiFi or Bluetooth

الجهاز (ESP32) يتصل بالسيرفر المساعد عبر **WiFi** (الافتراضي) أو عبر **Bluetooth LE** — والتبديل متاح من الاستوديو أو من شاشة الجهاز نفسها. اسم البلوتوث ثابت: **`NaxusKey`**، ويبدأ البث فور الإقلاع (قبل الـ WiFi) ويظهر أيضاً على شاشة البداية. عند أول تشغيل لجهاز جديد تظهر شاشة **Choose connection** على الجهاز لاختيار **Wi-Fi** أو **Bluetooth only** (بدون شبكة وبراديو WiFi مغلق) أو فتح بوابة الإعداد مباشرة — وضغط مطوّل على شريط الحالة يعيد فتحها في أي وقت.

The deck reaches the companion over **WiFi** or **Bluetooth LE**; switch from the Studio or from the deck screen itself. The BLE name is always **`NaxusKey`**, advertising starts at boot (before WiFi is even attempted) and the name is drawn on the splash screen. On a fresh deck the first boot shows an on-device **Choose connection** screen: **Wi-Fi**, **Bluetooth only** (no network, WiFi radio off), or the **Wi-Fi Setup Portal** directly. Holding the top status bar reopens it anytime.

1. افتح **System** في الاستوديو ثم قسم **Deck connection**.
   Open **⚙ Settings → Deck → Deck connection**.
2. اختر **Bluetooth**: السيرفر يبدأ البحث عن `NaxusKey`، والجهاز يقرأ الاختيار من `/api/health` ويعيد التشغيل على البلوتوث خلال ثوانٍ.
   Pick **Bluetooth**: the companion scans for `NaxusKey`, the deck reads the choice from `/api/health` and restarts into BLE within seconds.
3. لا يوجد اقتران (no pairing): الاتصال يعمل كقناة بيانات فقط، وكل أوامر `API` تمر كما هي عبر البلوتوث.
   No pairing is needed — every `API` call travels over the BLE tunnel unchanged.
4. للتخلي عن WiFi تماماً اختر **Bluetooth only (WiFi off)**: الجهاز يعمل عبر البلوتوث فقط ويُغلق راديو WiFi (لا خط احتياطي ولا محاولات اتصال بالشبكة).
   To give up WiFi completely pick **Bluetooth only (WiFi off)**: the deck runs on Bluetooth alone and turns its WiFi radio off (no backup link, no network attempts).
5. للرجوع اختر **WiFi (LAN)**، أو أوقف السيرفر المساعد: الجهاز يرجع تلقائياً للـ WiFi إن كانت شبكته متاحة.
   Switch back with **WiFi (LAN)**, or just quit the companion: the deck falls back to WiFi when its network is reachable.

**البلوتوث هو النقل الأساسي وWiFi خط احتياطي:** بعد اختيار Bluetooth يبقى الجهاز مبحِراً باسم `NaxusKey`، ويُبقي شبكته المحلية جاهزة في الخلفية (بدون بوابة إعداد وبدون رسائل على الشاشة). كل طلب يخرج عبر البلوتوث ما دام الكومبانيون متصلاً، وإن غاب يُنفَّذ الطلب نفسه عبر WiFi تلقائياً، ويعود إلى البلوتوث فور عودته. وإذا تعذّر الاتصال بـ WiFi يعمل الجهاز بالبلوتوث وحده.

**Bluetooth is the primary transport, WiFi the backup:** once Bluetooth is selected the deck keeps advertising `NaxusKey` and keeps its LAN link warm in the background (no setup portal, no splash messages). Every request goes over Bluetooth while the companion is attached; when it is gone the same request is served over WiFi automatically, and the deck returns to Bluetooth as soon as it is back. If WiFi cannot join, the deck simply runs on Bluetooth alone.

### ⚙️ إعدادات الجهاز من الاستوديو / Deck settings from the Studio

قسم **Deck settings** في لوحة System يضبط الجهاز نفسه — ويصل عبر WiFi أو البلوتوث على السواء، بدون بوابة إعداد ولا كابل USB:

The **Deck settings** row in **⚙ Settings → Deck** configures the deck itself — over WiFi or Bluetooth, no setup portal and no USB cable:

- **WiFi SSID + password**: تُحفظ في الجهاز ويستخدمها عند الإقلاع التالي على WiFi (أو فوراً بعد إعادة التشغيل من الاستوديو).
  **WiFi SSID + password**: stored on the deck and used on its next WiFi boot.
- **Server URL**: عنوان السيرفر (اتركه فارغاً للاكتشاف التلقائي).
  **Server URL**: the companion address (leave blank for auto).
- **Brightness + background color**: تُطبَّق فوراً، ويمكن تثبيت اللون بدل اتباع البروفايل.
  **Brightness + background color**: applied immediately; the color can be pinned or left to follow the profile.
- **Reboot deck** و**Touch calibration**: أوامر تُنفَّذ مرة واحدة عند المزامنة التالية.
  **Reboot deck** and **Touch calibration**: one-shot commands delivered on the next sync.

القيم تُرسل كـ headers (`X-Deck-*`) مع رد `/api/get-profile`، أي على نفس الطلب الموثّق الذي يطلبه الجهاز — والتغيير يرفع `deck_rev` فيتغير `profile_hash` ويجلب الجهاز الرد الجديد.
The values ride as `X-Deck-*` headers on the deck's own `/api/get-profile` reply; a change bumps `deck_rev`, which changes `profile_hash`, so the deck pulls once.

**ملاحظات / Notes**

- بدون شبكة WiFi؟ اختر **Bluetooth** من شاشة **Choose connection** على الجهاز عند أول تشغيل (أو من الاستوديو باختيار **Bluetooth only (WiFi off)**)، أو علّم **Use Bluetooth only - WiFi off** في البوابة (يُغلق راديو WiFi تماماً). وإن فشل الاتصال بـ WiFi عند الإقلاع فسيفتح البلوتوث تلقائياً كخط إنقاذ.
  No WiFi at all? Pick **Bluetooth** on the deck's **Choose connection** screen at first boot (or **Bluetooth only (WiFi off)** in the Studio), or tick **Use Bluetooth only - WiFi off** in the portal (turns the WiFi radio off completely). If WiFi fails at boot the BLE link starts automatically as a rescue path.
- بث الموسيقى يحتاج WiFi دائماً؛ البلوتوث للتحكم فقط (أزرار، بروفايلات، LED، إحصائيات).
  Music streaming always needs WiFi; Bluetooth carries control only (buttons, profiles, LED, stats).
- البلوتوث يظهر في شريط الحالة كنقطة **BT** سماوية عند الاتصال وبرتقالية أثناء البحث.
  The status bar shows a **BT** dot: cyan while connected, orange while advertising.
- حالة الرابط المباشرة: `GET /api/bt/status`، والتشغيل اليدوي: `POST /api/bt/connect` و`POST /api/bt/disconnect`.
  Live link state lives at `GET /api/bt/status`; manual control with `POST /api/bt/connect` and `POST /api/bt/disconnect`.
- في وضع البلوتوث يعرض الاستوديو عنوان الخط الاحتياطي (WiFi backup) بجانب النقل، ويُرسله الجهاز مع كل فحص صحة، فتعرف فوراً إن كانت الشبكة الاحتياطية جاهزة أم لا.
  In Bluetooth mode the Studio shows the backup address (`WiFi backup`) next to the transport; the deck reports it on every health call, so it is obvious whether the LAN fallback is ready.
- إذا تغيّر عنوان السيرفر (شبكة أو راوتر جديد) والجهاز على WiFi: لا يفتح بوابة الإعداد، بل يسأل `NaxusKey` عن العنوان الصحيح ويتبنّاه إن كان على نفس الشبكة، ويبقى قابلاً للتحكم عبر البلوتوث حتى تعود WiFi.
  If the deck is on WiFi and the server address went stale (new network/router), it no longer drops into the setup portal: it asks `NaxusKey` for the address, adopts it when it belongs to its own subnet, and stays controllable over Bluetooth until WiFi answers again.

---

## ⌨️ اختصارات لوحة المفاتيح / Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+E` | تبديل وضع الاستوديو / Toggle Studio Mode |
| `Ctrl+S` | حفظ البروفايل الحالي / Save Current Profile |
| `ESC` | إغلاق الـ Inspector / Close Inspector Panel |

---

## 🔧 استكشاف الأخطاء / Troubleshooting

### المشكلة: السيرفر لا يعمل / Server not working

**الحل / Solution:**
```bash
# تأكد من تثبيت المكتبات
pip install -r requirements.txt

# تأكد من عدم استخدام البورت 8765
netstat -ano | findstr :8765
```

### المشكلة: الأزرار لا تستجيب / Buttons not responding

**الحل / Solution:**
- تأكد من فتح Console في المتصفح للتحقق من الأخطاء / Check browser console for errors
- تأكد من تحميل جميع ملفات JS بشكل صحيح / Ensure all JS files loaded correctly
- جرب إعادة تحميل الصفحة / Try refreshing the page

### المشكلة: الويدجت الحية لا تتحدث / Live widgets not updating

**الحل / Solution:**
- إذا كان السيرفر مطفأ، بعض الويدجت ستعمل بوضع محاكاة / Some widgets work in demo mode without server
- للحصول على بيانات حقيقية، شغّل السيرفر / For real data, start the companion server
- تحقق من اتصال السيرفر في Console / Check server connection in console

### المشكلة: أزرار OBS لا تعمل / OBS buttons not working

**الحل / Solution:**
- تأكد أن OBS **يعمل** وأن WebSocket مفعّل: `Tools → WebSocket Server Settings → Enable WebSocket server` / Ensure OBS is **running** with WebSocket enabled
- تأكد أن إضافة `obsws-python` مثبتة: `pip install obsws-python` / Ensure `obsws-python` is installed
- تأكد من صحة **المنفذ** (4455) و**كلمة المرور** / Verify the **port** (4455) and **password**
- أسماء المشاهد/المصادر في الأزرار يجب أن تطابق أسماءها في OBS **حرفيًا** / Scene/source names must match OBS **exactly**
- استخدم زر `🔌 Test OBS Connection` في وضع الاستوديو لتشخيص المشكلة / Use the `🔌 Test OBS Connection` button in Studio mode to diagnose

---

## 📱 الاستخدام على الهاتف / Mobile Usage

يمكن استخدام المحاكي على الهواتف والتابلت كـ NexusDeck محمول!

The simulator works on phones and tablets as a portable NexusDeck!

1. **افتح `index.html` في متصفح الهاتف** / Open `index.html` in mobile browser
2. **أضف للشاشة الرئيسية** / Add to Home Screen (Chrome: ⋮ → Add to Home screen)
3. **استخدم باللمس** / Use with touch controls
4. **بعض الإجراءات قد لا تعمل بدون السيرفر** / Some actions require companion server

---

## 🏗️ البنية التقنية / Technical Architecture

### Frontend Stack:
- **Vanilla JavaScript** (ES6+)
- **CSS3** with Glassmorphism effects
- **Web Audio API** for haptic feedback
- **LocalStorage** for persistence

### Backend (Optional):
- **Python 3.8+**
- **Flask** web framework
- **psutil** for system monitoring
- **CORS** enabled for browser access

### File Structure:
```
streamdeck-simulator/
├── index.html              # Main interface
├── css/
│   ├── deck.css           # Deck styling
│   └── studio.css         # Studio editor styling
├── js/
│   ├── deck-core.js       # Core deck engine
│   ├── actions.js         # Actions execution
│   ├── live-keys.js       # Live widgets
│   ├── profiles.js        # Profile management
│   └── studio-ui.js       # Studio editor
├── server/
│   ├── server.py          # Python companion server
│   └── requirements.txt   # Python dependencies
├── presets/
│   ├── devops_profile.json
│   ├── media_profile.json
│   ├── obs_profile.json
│   └── productivity_profile.json
├── run_simulator.bat      # Windows launcher
└── README.md              # This file
```

---

## 🌟 أمثلة على الاستخدام / Use Cases

### للمطورين / For Developers:
- **اختصارات Git**: تنفيذ أوامر git بنقرة واحدة / One-click git commands
- **Docker Control**: إدارة الحاويات / Container management
- **مراقبة الخوادم**: فحص صحة APIs / Health checks for APIs
- **فتح أدوات التطوير**: VS Code, Terminal, Browser / Open dev tools quickly

### للمبدعين / For Creators:
- **التحكم بالوسائط**: Spotify, YouTube, OBS / Media control
- **اختصارات التسجيل**: بدء/إيقاف التسجيل / Recording shortcuts
- **أدوات التحرير**: فتح برامج التحرير / Open editing software

### للإنتاجية / For Productivity:
- **فتح التطبيقات بسرعة**: Gmail, Calendar, Slack / Quick app launcher
- **أتمتة المهام**: تنفيذ سكربتات مخصصة / Task automation
- **المؤقتات والتنبيهات**: Pomodoro timer / Timers and alerts

---

## 🤝 المساهمة / Contributing

المشروع مفتوح المصدر، المساهمات مرحب بها!

This project is open source, contributions are welcome!

1. Fork المشروع / Fork the repository
2. أنشئ فرع للميزة / Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit التعديلات / Commit changes: `git commit -m 'Add amazing feature'`
4. Push للفرع / Push to branch: `git push origin feature/amazing-feature`
5. افتح Pull Request

---

## 📄 الترخيص / License

هذا المشروع مرخص تحت MIT License - يمكنك استخدامه وتعديله بحرية.

This project is licensed under the MIT License - feel free to use and modify.

---

## 👨‍💻 المطور / Developer

تم تطويره بواسطة **DarkAI Team**

Developed by **DarkAI Team**

---

## 🙏 شكر وتقدير / Acknowledgments

- **مجتمع المطورين** للأدوات والمكتبات / Developer community for tools

---

## 📞 الدعم / Support

للأسئلة أو المشاكل:

For questions or issues:

- افتح Issue على GitHub / Open a GitHub issue
- تحقق من قسم Troubleshooting أعلاه / Check the Troubleshooting section

---

**استمتع باستخدام NexusDeck Simulator! 🎮**

**Enjoy using NexusDeck Simulator! 🎮**
