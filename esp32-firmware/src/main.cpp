/**
 * ESP32-2432S028 NexusDeck Firmware
 * Hardware: Cheap Yellow Display (CYD)
 * Display: ILI9341 240x320 TFT with XPT2046 Touch
 *
 * Features:
 * - 4x3 Grid (12 buttons) optimized for CYD
 * - WiFi connectivity to companion server
 * - Touch screen button detection
 * - Profile synchronization
 * - Live widgets support
 */

#include <Arduino.h>
#include <TFT_eSPI.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <XPT2046_Touchscreen.h>
#include <SPI.h>
#include <Preferences.h>
#include <WiFiManager.h>
#include <qrcode.h>
#if ENABLE_DHT
#include <DHT.h>
#endif
#include <AudioFileSourceHTTPStream.h>
#include <AudioFileSourceBuffer.h>
#include <AudioGeneratorMP3.h>
#include <AudioOutputI2S.h>
#include "ledmatrix.h"
#include "btlink.h"
#include "config.h"
#undef SERVER_URL
#define SERVER_URL serverIP.c_str()

// ===== Configuration & Settings =====
Preferences preferences;
String serverIP = "";
String bgColorHex = "#0d0f14";
bool bgColorCustom = false;
String apiToken = "";
// ===== Transport (WiFi or Bluetooth LE) =====
// btMode  : the user picked Bluetooth in the companion (persisted in NVS).
// btLinked: a companion app is connected to the deck over BLE right now.
// WiFi stays configured either way, so a dead BLE link never bricks the deck.
bool wifiConnected = false;
bool serverAvailable = false;
bool btMode = false;
// btOnly: Bluetooth without the WiFi backup (radio off). Persisted in NVS when
// the user picks "Bluetooth only" in the Studio or ticks the portal opt-in.
bool btOnly = false;
bool btLinked = false;
// btFallback: WiFi was unavailable at boot, so the BLE link was started as a
// rescue path. It is not persisted: the next boot tries WiFi again.
bool btFallback = false;
// When a new BLE link comes up the companion still has to exchange the MTU and
// subscribe to notifications; a request fired in that window is never answered
// and blocks the touch loop for the whole timeout.
unsigned long btReadyAt = 0;
inline bool btSettling() { return btLinked && (int32_t)(btReadyAt - millis()) > 0; }

inline bool netUp() { return wifiConnected || btLinked; }
// Only use the BLE pipe when Bluetooth is the selected transport. The link is
// advertised on every boot (so NaxusKey is always discoverable), but a stray
// connection from a BLE scanner must not hijack a deck that runs on WiFi.
inline bool useBt() { return btlink::connected() && (btMode || btFallback); }
inline bool btActive() { return btMode || btFallback; }
// Device settings pushed by the companion (see applyDeckSettings): the revision
// the deck is running, and whether applying them needs a reboot.
int appliedDeckRev = 0;
bool deckSettingsRestart = false;
// MP3 player state (used by loop() and loadSettings())
bool musicPageActive = false;
unsigned long musicOpenedAt = 0;
String mp3Tracks[12];
uint8_t mp3Count = 0;
int8_t mp3Index = -1;
bool musicPlaying = false;
float mp3Gain = 0.5;
AudioGeneratorMP3* mp3Decoder = nullptr;
AudioFileSourceHTTPStream* mp3Source = nullptr;
AudioFileSourceBuffer* mp3Buff = nullptr;
AudioOutputI2S* mp3Out = nullptr;

bool offlineMode = false;
float dhtTempC = NAN;
float dhtHumidity = NAN;
bool dhtOk = false;
unsigned long lastDhtRead = 0;
bool screenAwake = true;
unsigned long lastMotionAt = 0;

// ===== Onboard hardware (adjust to your wiring) =====
// CYD SD slot: SCK=18 MISO=19 MOSI=23 CS=5 (VSPI defaults).
#define SD_CS_PIN 5
// Speaker JST on most CYD revisions = GPIO26 (verify with a multimeter).
// MP3 output uses the internal DAC (pins 25+26), beeps use LEDC PWM.
#define SPEAKER_PIN 26
#define SPEAKER_CHANNEL 7
// DHT22 temperature/humidity on a free header pin.
// DISABLED by default: GPIO22 (its pin) is used by the WS2812B matrix data.
// Set ENABLE_DHT 1 and move the LED to another pin to get it back.
#define ENABLE_DHT 0
#define DHT_PIN 22
#define DHT_TYPE DHT22
// PIR motion sensor (HIGH on motion) for auto wake/sleep.
#define PIR_PIN 27
#define PIR_IDLE_SEC 90

#define ENABLE_CLICK true
#define ENABLE_SD 0 // 1 = SD on (breaks touch on shared bus!)
#if ENABLE_DHT
DHT dht(DHT_PIN, DHT_TYPE);
#endif

void loadSettings() {
    preferences.begin("deck", false);
    serverIP = preferences.getString("srv_ip", "");
    bgColorHex = preferences.getString("bg_color", "#0d0f14");
    bgColorHex.trim();
    if (bgColorHex.length() == 0) {
        bgColorHex = "#0d0f14";
    }
    bgColorCustom = preferences.getBool("bg_custom", false);
    apiToken = preferences.getString("api_token", "");
    apiToken.trim();
    mp3Gain = preferences.getFloat("mp3_gain", 0.5f);
    if (!(mp3Gain >= 0.1f && mp3Gain <= 1.0f)) mp3Gain = 0.5f;
    preferences.end();
}

void saveIP(String ip) {
    preferences.begin("deck", false);
    preferences.putString("srv_ip", ip);
    preferences.end();
    serverIP = ip;
}

void saveApiToken(String token) {
    token.trim();
    preferences.begin("deck", false);
    preferences.putString("api_token", token);
    preferences.end();
    apiToken = token;
}

// ===== NVS helpers for the transport choice =====
bool prefGetBool(const char* key, bool fallback) {
    preferences.begin("deck", true);
    bool value = preferences.getBool(key, fallback);
    preferences.end();
    return value;
}

void prefPutBool(const char* key, bool value) {
    preferences.begin("deck", false);
    preferences.putBool(key, value);
    preferences.end();
}

String prefGetString(const char* key, const char* fallback = "") {
    preferences.begin("deck", true);
    String value = preferences.getString(key, fallback);
    preferences.end();
    return value;
}

void prefPutString(const char* key, const String& value) {
    preferences.begin("deck", false);
    preferences.putString(key, value);
    preferences.end();
}

int prefGetInt(const char* key, int fallback) {
    preferences.begin("deck", true);
    int value = preferences.getInt(key, fallback);
    preferences.end();
    return value;
}

void prefPutInt(const char* key, int value) {
    preferences.begin("deck", false);
    preferences.putInt(key, value);
    preferences.end();
}

// ===== HTTP transport shim (WiFi or the Bluetooth LE tunnel) =====
// Call sites keep using the HTTPClient-style API; this class decides which
// pipe to use. On WiFi it wraps a real HTTPClient, on Bluetooth it asks the
// companion app to run the same request locally and send the reply back.
class DeckHttp {
public:
    void begin(const String& url) {
        _url = url;
        _path = url;
        int scheme = _path.indexOf("://");
        if (scheme >= 0) {
            int slash = _path.indexOf('/', scheme + 3);
            _path = (slash >= 0) ? _path.substring(slash) : String("/");
        }
        _hdrCount = 0;
        _respHeaders = "";
        _respBody = "";
        _status = -1;
    }

    void setTimeout(uint16_t ms) { _timeout = ms; }

    void addHeader(const char* name, const String& value) {
        if (_hdrCount >= kMaxHeaders) return;
        _hdrName[_hdrCount] = name;
        _hdrVal[_hdrCount] = value;
        _hdrCount++;
    }
    void addHeader(const String& name, const String& value) { addHeader(name.c_str(), value); }

    // Force one link for a single request: the recovery probes need to ask the
    // companion over Bluetooth while WiFi is selected (and the other way round)
    // without changing the transport the whole deck is using.
    void useWifiOnly() { _forceWifi = true; }
    void useBluetoothOnly() { _forceBt = true; }

    int GET() { return perform("GET", ""); }
    int POST(const String& body) { return perform("POST", body); }

    String getString() { return _respBody; }
    int status() const { return _status; }
    bool viaBluetooth() const { return _bt; }
    void end() {}

    String header(const char* name) const {
        const String key = String(name) + ":";
        int at = 0;
        while (at < (int)_respHeaders.length()) {
            int eol = _respHeaders.indexOf("\r\n", at);
            if (eol < 0) eol = _respHeaders.length();
            String line = _respHeaders.substring(at, eol);
            int colon = line.indexOf(':');
            if (colon > 0 && line.substring(0, colon).equalsIgnoreCase(key.substring(0, key.length() - 1))) {
                return trimCopy(line.substring(colon + 1));
            }
            at = eol + 2;
        }
        return String("");
    }

private:
    static const uint8_t kMaxHeaders = 6;

    static String trimCopy(String s) {
        s.trim();
        return s;
    }

    // One request over the BLE tunnel: the companion runs the same endpoint
    // locally and sends the reply back.
    int performBt(const char* method, const String& body) {
        String reqHeaders;
        for (uint8_t i = 0; i < _hdrCount; i++) {
            reqHeaders += _hdrName[i];
            reqHeaders += ": ";
            reqHeaders += _hdrVal[i];
            reqHeaders += "\r\n";
        }
        // BLE is reliable but slower than WiFi (chunked notifications, ~0.5-
        // 1 s round trip for a profile-sized payload) and some endpoints do
        // real network work (/api/home-info), so give the request a floor
        // instead of the short WiFi timeouts.
        uint16_t btTimeout = _timeout < 6000 ? 6000 : _timeout;
        return btlink::httpRequest(method, _path, reqHeaders, body,
                                   _respHeaders, _respBody, btTimeout);
    }

    // One request straight over the LAN.
    int performWifi(const char* method, const String& body) {
        if (!wifiConnected) return -1;

        HTTPClient client;
        client.setTimeout(_timeout);
        client.begin(_url);
        static const char* kCollect[] = {
            "X-Server-IP", "X-WiFi-SSID", "X-WiFi-Pass", "Content-Type",
            // Device setup pushed with the profile (see applyDeckSettings).
            "X-Deck-Rev", "X-Deck-Wifi-SSID", "X-Deck-Wifi-Pass",
            "X-Deck-Server-URL", "X-Deck-API-Token", "X-Deck-Brightness",
            "X-Deck-BG-Color", "X-Deck-BG-Custom", "X-Deck-Command",
            "X-Deck-Wifi-Reset"};
        const uint8_t kCollectCount = (uint8_t)(sizeof(kCollect) / sizeof(kCollect[0]));
        client.collectHeaders(kCollect, kCollectCount);
        for (uint8_t i = 0; i < _hdrCount; i++) client.addHeader(_hdrName[i], _hdrVal[i]);
        int code = (strcmp(method, "GET") == 0) ? client.GET() : client.POST(body);
        if (code > 0) {
            _respBody = client.getString();
            _respHeaders = "";
            for (uint8_t i = 0; i < kCollectCount; i++) {
                String v = client.header(kCollect[i]);
                if (v.length()) {
                    _respHeaders += kCollect[i];
                    _respHeaders += ": ";
                    _respHeaders += v;
                    _respHeaders += "\r\n";
                }
            }
        }
        client.end();
        return code;
    }

    int perform(const char* method, const String& body) {
        const bool get = (strcmp(method, "GET") == 0);
        _bt = _forceBt || (!_forceWifi && useBt());
        _status = _bt ? performBt(method, body) : performWifi(method, body);

        // Bluetooth is the primary pipe and WiFi the backup (the reverse on a
        // LAN deck). When the selected link stays silent, an idempotent GET is
        // retried on the other one instead of reporting the deck offline. POSTs
        // are never retried: a reply lost on the way back must not replay a
        // button action.
        if (_status > 0 || !get) return _status;
        if (_bt && !_forceBt && wifiConnected) {
            _respHeaders = "";
            _respBody = "";
            _status = performWifi(method, body);
            if (_status > 0) {
                _bt = false;
                Serial.println("Bluetooth silent - answered over the WiFi backup");
            }
        } else if (!_bt && !_forceWifi && btlink::connected() && btActive()) {
            _respHeaders = "";
            _respBody = "";
            _status = performBt(method, body);
            if (_status > 0) {
                _bt = true;
                Serial.println("WiFi silent - answered over the Bluetooth link");
            }
        }
        return _status;
    }

    String _url;
    String _path;
    String _hdrName[kMaxHeaders];
    String _hdrVal[kMaxHeaders];
    uint8_t _hdrCount = 0;
    String _respHeaders;
    String _respBody;
    uint16_t _timeout = 5000;
    int _status = -1;
    bool _bt = false;
    bool _forceBt = false;
    bool _forceWifi = false;
};

// Begin an authenticated server request (LAN pairing token + client id).
void espHttpBegin(DeckHttp& client, const String& url) {
    client.begin(url);
    client.addHeader("X-NexusDeck-Client", "esp32");
    if (apiToken.length() > 0) {
        client.addHeader("X-NexusDeck-Token", apiToken);
    }
}

#define TOUCH_CS 33
#define TOUCH_IRQ 36
#define TOUCH_SCLK 25
#define TOUCH_MISO 39
#define TOUCH_MOSI 32
#define TFT_BACKLIGHT 21

// WiFi Configuration
// WiFi and server values are stored in the ignored include/config.h file.
const int SYNC_INTERVAL = 3000; // Sync every 3 seconds to reduce display/power noise
// Bluetooth is a strictly synchronous pipe (~0.3-1 s per profile pull), so
// polling it every 3 s starves touch input: taps that start and end inside a
// request are never sampled. Push the whole cycle much further apart.
const int SYNC_INTERVAL_BT = 15000;
const int PRESET_SYNC_INTERVAL_BT = 60000;

// Grid Configuration (4x3 for CYD)
#define GRID_COLS 4
#define GRID_ROWS 3
#define BUTTON_COUNT (GRID_COLS * GRID_ROWS)

// Display Configuration
#define SCREEN_WIDTH 320
#define SCREEN_HEIGHT 240
#define BUTTON_PADDING 6
#define TFT_DARK_BG 0x18C5 // #1a1a2e (legacy default, kept for NVS fallback)

// Status bar + button grid layout
#define STATUS_BAR_HEIGHT 18
#define GRID_Y_OFFSET STATUS_BAR_HEIGHT
#define GRID_HEIGHT (SCREEN_HEIGHT - STATUS_BAR_HEIGHT)

// UI palette — modern dark theme (cards float on a near-black background,
// each button's configured color becomes an accent, not a full fill)
#define UI_BG      0x0862 // #0d0f14 near-black
#define UI_CARD    0x1906 // #1c2030 dark card
#define UI_CARD_HI 0x2126 // #232a3f hovered/lit card
#define UI_BORDER  0x2988 // #2b3145 subtle card border
#define UI_TEXT    0xE73C // #e8eaf0 soft white

// Calculate button dimensions (grid sits below the status bar)
#define BUTTON_WIDTH ((SCREEN_WIDTH - (BUTTON_PADDING * (GRID_COLS + 1))) / GRID_COLS)
#define BUTTON_HEIGHT ((GRID_HEIGHT - (BUTTON_PADDING * (GRID_ROWS + 1))) / GRID_ROWS)

// Home page pomodoro button geometry (shared by full + partial redraw)
#define HOME_POMO_X 84
#define HOME_POMO_Y 128
#define HOME_POMO_W 152
#define HOME_POMO_H 76

// ===== Objects =====
TFT_eSPI tft = TFT_eSPI();
XPT2046_Touchscreen touch(TOUCH_CS, TOUCH_IRQ);
DeckHttp http;

// ===== Button Structure =====
struct Button {
    String label;
    String icon;
    uint16_t color;
    String actionType;
    String actionData;
    bool hasWidget;
    String widgetType;
    uint8_t colSpan;        // merged grid width (1..GRID_COLS)
    uint8_t rowSpan;        // merged grid height (1..GRID_ROWS)
    uint8_t state; // 0=idle, 1=pressed, 2=running, 3=success, 4=error
    bool timerRunning;
    int timerRemaining;
    int timerDuration;
    unsigned long timerLastTick;
    uint8_t pomoPhase;      // 0=work, 1=short break, 2=long break
    uint8_t pomoDone;       // completed work sessions
    int pomoWorkSec;
    int pomoShortSec;
    int pomoLongSec;
    uint8_t pomoCycle;      // sessions before long break
    String pomoTask;        // task name shown on the pomo page
    bool pomoAlert;
    unsigned long pomoAlertUntil;
    unsigned long pomoLastTap;
};

Button buttons[BUTTON_COUNT];
// Maps each grid cell to its owning button anchor (cellToAnchor[i] == i for
// visible buttons; covered cells point at the spanning anchor).
int8_t cellToAnchor[BUTTON_COUNT];

struct ButtonResetSchedule {
    uint8_t index;
    unsigned long resetAt;
    bool active;
};

// ===== State Variables =====
unsigned long lastSyncTime = 0;
String appliedProfileHash = "";
unsigned long lastWidgetUpdate = 0;
unsigned long lastStatusBarDraw = 0;
unsigned long lastRunningBlink = 0;
unsigned long touchDebounceUntil = 0;
bool runningBlinkOn = false;
int8_t lastPressedButton = -1;
int cpuPercent = 0;
int ramPercent = 0;
unsigned long lastStatsFetch = 0;
String currentProfileName = "NexusDeck";
ButtonResetSchedule buttonReset = {255, 0, false};
bool statusBarDrawn = false;
uint16_t deckBackgroundColor = TFT_DARK_BG;
int syncFailCount = 0;
// Calendar events page state
bool calPageActive = false;
// Spotify now-playing page state (functions defined further below)
bool spotPageActive = false;
unsigned long spotOpenedAt = 0;
unsigned long spotLastRefresh = 0;
String spotTrack = "";
String spotArtist = "";
bool spotPlaying = false;
long spotProgressMs = 0;
long spotDurationMs = 0;
String spotError = "";
unsigned long calOpenedAt = 0;
struct CalEvent {
    String when;
    String end;
    String summary;
    String location;
    String desc;
};
CalEvent calEvents[8];
uint8_t calCount = 0;
String calError = "";
int8_t calDetail = -1; // -1 = list, else event index

// Pomodoro dedicated page state
bool pomoPageActive = false;
int pomoPageIndex = -1; // 0..11 grid button, 255 = standalone home pomodoro
bool pomoReturnHome = false;
int8_t pomoPressCandidate = -1;
unsigned long pomoPressStart = 0;
// Tap-vs-swipe state (grid): tap executes on release, right-edge swipe goes back
int8_t pendingButton = -1;
// Release hysteresis (time-based): a faulty panel can drop contact for a
// frame or two mid-press (pressure dip). Without hysteresis each dip looks
// like a lift + a brand-new touch, so ONE physical press fired several
// buttons in a row (Gmail -> Excel). Require this much steady "not
// touched" time before the contact really ends.
const unsigned long RELEASE_HYST_MS = 250;
unsigned long releaseStartedAt = 0;
// Home page profile slot armed by a press, executed on release only:
// the phantom contact never releases, so it can never switch profiles.
int8_t pendingHomeProfile = -1;
// Home page info strip: a tap opens the program grid (resolved on release so
// the 2.5 s status-bar portal hold keeps working for long presses).
bool pendingHomeGrid = false;
unsigned long homeGridPressStart = 0;
// One action per touch: the resistive panel drifts a few px during a press
// (Gmail->Calendar->Excel fired from ONE contact). Once a button fires for
// this contact, no other button may fire until the finger lifts.
bool touchContactFired = false;
int16_t gestureStartX = -1, gestureStartY = -1;
bool gestureFired = false;
// Ignore touches briefly after opening a page (finger may still be down)
unsigned long ignoreTouchUntil = 0;
// Fast back: right-edge swipe works on EVERY page (and the grid).
// swipeStartX == -1 means finger up; swipeDone stops repeat firing until release
int16_t swipeStartX = -1, swipeStartY = 0;
bool swipeDone = false;
bool homeFetchPending = false; // fetch home data AFTER drawing (fast back)
// Z-pressure floor: this unit's stuck phantom reads z≈400-520 in most
// sessions but has been measured as high as 632 — it DRIFTS over time. Real
// finger presses measured ≥1015 (typically 1700-3100). Z_MIN sits in the
// gap: high enough that the phantom can never pass even on its worst day,
// low enough that even a light real press gets through.
const int16_t Z_MIN = 800;

// Mapped touch coords for the current frame (shared by gesture + handlers)
uint16_t touchX = 0, touchY = 0;
// Moment of the last press/release: HTTP sync skips around it so touch
// polling is never interrupted mid-press (it froze the loop for seconds).
unsigned long lastTouchActivity = 0;

// (v16: the stuck phantom is blocked purely by the z-pressure floor; no
// position-based dead zones exist — they blocked real buttons in v13.)
unsigned long touchStartAt = 0;
int16_t touchStartRawX = -1, touchStartRawY = -1;
// Soft-frame release tracking: a low-z stretch ends a press; short soft dips
// while a real press is down are held out (the press position is kept).
unsigned long lowZSince = 0;
uint8_t zHighFrames = 0;
TS_Point lastGoodPoint;

// Ghost-touch filter: the CYD controller can emit a phantom frame (EMI /
// floating sensor) that acts like a tap. A real finger is still down and
// sampled again on the next frame(s), so require the same point across
// GHOST_FRAMES consecutive frames before any touch starts to count.
const uint8_t GHOST_FRAMES = 2;
int16_t ghostLastX = -1;
int16_t ghostLastY = -1;
uint8_t ghostFrames = 0;
bool ghostSettled = false;

// Per-unit touch calibration (NVS-persisted). Resistive panels differ by
// hundreds of raw counts between units, so a fixed map presses neighbor
// keys. The four values are the raw XPT2046 readings measured at the
// screen corners; defaults keep the original hard-coded map until the
// user runs calibration (home page: hold the clock 2.5s).
float calX0 = 806, calX1 = 3700;  // raw reading at screen x=0 / x=W-1
float calY0 = 1273, calY1 = 3208;  // raw reading at screen y=0 / y=H-1
bool calSwap = false;             // true: panel axes rotated 90° vs display
// Set when the stored calibration is missing/stale: the defaults can be so
// far off that the home page itself is unreachable, so the calibration
// screen opens on its own instead of waiting for the clock hold.
bool touchCalNeeded = false;
bool touchCalPageActive = false;
uint8_t tcalTarget = 0;           // 0..3 crosshair index
float tcalSumX = 0, tcalSumY = 0;
uint16_t tcalSamples = 0;
// Per-tap raw samples (z-filtered) — the corner value is their MEDIAN, so a
// few stray frames can't poison it (averaging did: phantom frames slipped
// above the z floor and every attempt ended "implausible — tap again").
#define TCAL_MAX_SAMPLES 32
int16_t tcalSampX[TCAL_MAX_SAMPLES], tcalSampY[TCAL_MAX_SAMPLES];
int16_t tcalRawX[4], tcalRawY[4];
bool tcalReady = false;           // armed after the opening finger lifts
// Verification screen after saving: dot must follow the finger exactly
bool tcalVerify = false;
// Armed only after the corner-tap finger lifts: otherwise the entry press
// counts as the "short tap to exit" and VERIFY closes instantly.
bool tcalVerifyArmed = false;
unsigned long tcalHoldStart = 0;
uint16_t tcalLastVX = 0xFFFF, tcalLastVY = 0xFFFF;
int pomoPageLastSecond = -1;
bool pomoPageDirty = true;
// Backlight alert state (phase-end notification)
bool backlightAlert = false;
unsigned long backlightAlertUntil = 0;
unsigned long backlightLastToggle = 0;
bool backlightLevel = true;
// Home page state
bool homePageActive = false;
unsigned long homeOpenedAt = 0; // when home was (re)opened; gates deferred fetch
String homeNames[4] = {"", "", "", ""};
String homeTime = "--:--";
String homeDate = "--";
String homeTemp = "--";
String homePrayerName = "--";
String homePrayerTime = "--:--";
String homeLastClock = "";
bool homePageDirty = true;
bool homePomoPressActive = false;
unsigned long homePomoPressStart = 0;
int homePomoPressX = 0;
int homePomoPressY = 0;
// Home clock circle: tap = open grid, hold 2.5s = touch calibration
bool homeClockPressActive = false;
unsigned long homeClockPressStart = 0;
unsigned long homeTimeFreshAt = 0;
unsigned long lastHomeInfoFetch = 0;
bool clockAnalog = true;
bool showTemp = true;
bool showPrayer = true;
bool showDate = true;
uint8_t screenBrightness = 255;
Button homePomo;

// ===== Function Declarations =====
void setupWiFi();
void serviceBackupWifi();
void openSetupPortal();
void drawSetupQR();

// On-device transport chooser (first boot + hold top bar). Returns one of
// these values; TX_CANCEL means the timeout expired or the screen was left.
enum TransportChoice {
    TX_CANCEL = 0,
    TX_WIFI = 1,
    TX_BT_ONLY = 2,
    TX_PORTAL = 3,
};
int showTransportChooser(uint32_t timeoutMs);
void redrawCurrentScreen();
void setupDisplay();
void setupTouch();
void drawButton(uint8_t index);
void drawDeckBackground();
void drawAllButtons();
void showGridOrPage();
void handleTouch();
void touchSelfTest();
void mapTouchRaw(const TS_Point& p, uint16_t& outX, uint16_t& outY);
void loadTouchCal();
void saveTouchCal();
void openTouchCalPage();
void drawTouchCalPage();
void handleTouchCalTouch();
void finishTouchCal();
extern TS_Point touchPoint;
extern bool touchDown;
int8_t getTouchedButton(uint16_t x, uint16_t y);
void executeButtonAction(uint8_t index);
void syncProfile(bool forceProfile = false);
void applyProfilePayload(const String& payload);
void clearButtonSlot(uint8_t index);
void updateWidgets();
void setButtonState(uint8_t index, uint8_t state);
uint16_t parseColor(String colorHex);
void drawStatusBar();
void updateSystemStats();
String displayIcon(const String& icon);
bool drawIconShape(TFT_eSprite& sprite, const String& icon, int cx, int cy, uint16_t fg, uint16_t bg);
void scheduleButtonReset(uint8_t index, unsigned long delayMs);
void processButtonResets();
void updateRunningIndicators();
String truncateText(const String& text, uint8_t maxLen);
bool anyOverlayActive();
void openPomoPage(uint8_t index);
void closePomoPage();
void openCalendarPage();
void closeCalendarPage();
void drawCalendarPage();
void handleCalTouch();
void openSpotifyPage();
void closeSpotifyPage();
void drawSpotifyPage();
void handleSpotTouch();
bool spotFetchNow();
void drawPomoPage();
void handlePomoPageTouch();
void pomoTapAction(uint8_t index);
void pomoResetSession(uint8_t index);
void pomoToggleRun(uint8_t index);
void pomoToggleRunBtn(Button& btn);
void pomoResetBtn(Button& btn);
void triggerBacklightAlert(unsigned long durationMs);
void updateBacklight();
void applyBacklight(bool on);
void pumpBuzzer();
void playToneSeq(const int* freqs, const int* durs, uint8_t len);
void clickSound();
void alarmSound(uint8_t kind);
bool setupSD();
void sdSaveProfile(const String& name, const String& payload);
bool sdLoadProfile(const String& name);
bool sdLoadLastProfile();
void ledSyncPresets();
void musicScanSD();
void openMusicPage();
void closeMusicPage();
void musicStop();
void drawMusicPage();
void handleMusicTouch();
void musicPump();
void updateDHT();
void updatePresence();
void tickPomo(Button& btn, bool gridFeedback, uint8_t idx, bool& needsRedraw);
bool anyOverlayActive();
Button& pomoViewButton();
void tickPomo(Button& btn, bool gridFeedback, uint8_t idx, bool& needsRedraw);
void openHomePage();
void closeHomeToGrid();
void drawHomePage();
void updateHomeClock();
void updateHomePomoButton();
void pomoAdjustMinutes(int deltaMin);
void handleHomeTouch();
void fetchHomeInfo(bool force);
void fetchProfileNames();
void switchToHomeProfile(uint8_t slot);
String homeClockHM();

// Build tag shown on the boot screen + Serial so the flashed version is
// visible on the device itself (no serial monitor needed to tell versions).
const char* FW_TAG = "touch-v21-ble";

// Bluetooth name shown to phones / the companion app. Fixed on purpose: the
// companion scans for this exact name, and the user asked to see "NaxusKey"
// from the very first boot.
const char* BT_DEVICE_NAME = "NaxusKey";

String btDeviceName() {
    return String(BT_DEVICE_NAME);
}

// ===== Setup =====
void setup() {
    Serial.begin(115200);
    Serial.println("\n=================================");
    Serial.println("NexusDeck ESP32-2432S028 Firmware");
    Serial.printf("FW-BUILD: %s\n", FW_TAG);
    Serial.println("=================================\n");

    // Bluetooth LE control link: advertising starts on EVERY boot, before the
    // display or WiFi, so "NaxusKey" is already visible in a scan within the
    // first second of power-up. The BLE pipe is only used as the transport when
    // Bluetooth is selected; on WiFi it stays idle and costs one advertising
    // interval instead of a second network stack round trip.
    btMode = prefGetBool("bt_mode", false);
    btOnly = btMode && prefGetBool("bt_only", false);
    btlink::setFwTag(FW_TAG);
    String btName = btDeviceName();
    btlink::begin(btName.c_str());
    Serial.printf("BLE advertising as %s (active=%d, transport=%s)\n",
                  btName.c_str(), btlink::advertising() ? 1 : 0,
                  btMode ? (btOnly ? "Bluetooth only" : "Bluetooth")
                         : "WiFi");

    // Pin scan runs before ANY peripheral claims pins (SD/TFT/touch).
    pinMode(TOUCH_CS, OUTPUT);
    digitalWrite(TOUCH_CS, HIGH);
    touchSelfTest();

#if ENABLE_SD
    // SD shares the touch VSPI bus on this unit: enabling it kills touch.
    // Kept for a future SoftSPI/independent-bus design.
    setupSD();
#endif

    // Initialize display FIRST
    setupDisplay();

    // Initialize touch
    setupTouch();
    loadTouchCal();

    // Load saved server IP and background color
    loadSettings();
    deckBackgroundColor = parseColor(bgColorHex);
    // Which device-settings revision the deck is already running (persisted so
    // a one-shot command is never replayed after a reboot).
    appliedDeckRev = prefGetInt("deck_rev", 0);
    int savedBright = prefGetInt("bright", 0);
    if (savedBright >= 10 && savedBright <= 100) {
        screenBrightness = (uint8_t)(savedBright * 255 / 100);
        applyBacklight(true);
    }

    pinMode(PIR_PIN, INPUT_PULLDOWN);
#if ENABLE_DHT
    dht.begin();
#endif

    // WS2812B matrix (data on GPIO 22 = CN1 header): restore last mode, then animate
    ledSetup();

    // Initialize buttons with defaults (before WiFi: an SD offline profile
    // loaded in setupWiFi() must survive instead of being wiped here)
    for (int i = 0; i < BUTTON_COUNT; i++) {
        buttons[i].label = String(i + 1);
        buttons[i].icon = "";
        buttons[i].color = TFT_DARK_BG;
        buttons[i].actionType = "";
        buttons[i].actionData = "";
        buttons[i].hasWidget = false;
        buttons[i].widgetType = "";
        buttons[i].colSpan = 1;
        buttons[i].rowSpan = 1;
        cellToAnchor[i] = (int8_t)i;
        buttons[i].pomoTask = "";
        buttons[i].state = 0;
        buttons[i].timerRunning = false;
        buttons[i].timerRemaining = 0;
        buttons[i].timerDuration = 300;
        buttons[i].timerLastTick = 0;
        buttons[i].pomoPhase = 0;
        buttons[i].pomoDone = 0;
        buttons[i].pomoWorkSec = 1500;
        buttons[i].pomoShortSec = 300;
        buttons[i].pomoLongSec = 900;
        buttons[i].pomoCycle = 4;
        buttons[i].pomoAlert = false;
        buttons[i].pomoAlertUntil = 0;
        buttons[i].pomoLastTap = 0;
    }

    // First boot on a blank deck: pick the transport on the deck itself
    // before any WiFi attempt. "Bluetooth only" boots straight into the BLE
    // link (WiFi radio off), so no router and no captive portal are needed.
    if (prefGetInt("boot_choice", 0) == 0 && !btMode) {
        bool hasSavedWifi = prefGetString("wifi_ssid").length() > 0;
        if (!hasSavedWifi) {
            int choice = showTransportChooser(30000);
            if (choice == TX_WIFI) {
                prefPutBool("bt_mode", false);
                prefPutBool("bt_only", false);
                prefPutInt("boot_choice", 1);
                btMode = false;
                btOnly = false;
                Serial.println("First boot: Wi-Fi selected");
            } else if (choice == TX_PORTAL) {
                prefPutBool("bt_mode", false);
                prefPutBool("bt_only", false);
                prefPutBool("portal_once", true);
                prefPutInt("boot_choice", 1);
                Serial.println("First boot: Wi-Fi setup portal selected - restarting");
                delay(250);
                ESP.restart();
            } else {
                // Bluetooth only (also the timeout default): the deck is
                // immediately usable over BLE with no network at all.
                prefPutBool("bt_mode", true);
                prefPutBool("bt_only", true);
                prefPutInt("boot_choice", 2);
                btMode = true;
                btOnly = true;
                Serial.println(choice == TX_BT_ONLY
                                   ? "First boot: Bluetooth only selected"
                                   : "First boot: no choice - defaulting to Bluetooth only");
            }
        }
    }

    // Connect to WiFi or launch NexusDeck-Setup portal
    setupWiFi();

    // Standalone home-page pomodoro (independent of grid buttons)
    homePomo.label = "25:00";
    homePomo.icon = "PLAY";
    homePomo.color = TFT_DARK_BG;
    homePomo.colSpan = 1;
    homePomo.rowSpan = 1;
    homePomo.actionType = "";
    homePomo.actionData = "{}";
    homePomo.hasWidget = true;
    homePomo.widgetType = "pomodoro";
    homePomo.state = 0;
    homePomo.timerRunning = false;
    homePomo.timerRemaining = 1500;
    homePomo.timerDuration = 1500;
    homePomo.timerLastTick = 0;
    homePomo.pomoPhase = 0;
    homePomo.pomoDone = 0;
    homePomo.pomoWorkSec = 1500;
    homePomo.pomoShortSec = 300;
    homePomo.pomoLongSec = 900;
    homePomo.pomoCycle = 4;
    homePomo.pomoAlert = false;
    homePomo.pomoAlertUntil = 0;
    homePomo.pomoLastTap = 0;

    // Boot into the home page
    openHomePage();

    Serial.println("Setup complete!");
}

// Median of 5 values (insertion sort, returns the middle element)
static int16_t median5(int16_t* v) {
    for (uint8_t i = 1; i < 5; i++) {
        int16_t k = v[i];
        int8_t j = i - 1;
        while (j >= 0 && v[j] > k) { v[j + 1] = v[j]; j--; }
        v[j + 1] = k;
    }
    return v[2];
}

// Median of n samples (n <= 32), insertion sort in place. Robust corner
// estimator for touch calibration.
static int16_t medianN(int16_t* v, uint8_t n) {
    for (uint8_t i = 1; i < n; i++) {
        int16_t k = v[i];
        int8_t j = i - 1;
        while (j >= 0 && v[j] > k) { v[j + 1] = v[j]; j--; }
        v[j + 1] = k;
    }
    return v[n / 2];
}

// Cancel everything a phantom/stuck contact may have armed: the pending
// tap, press candidates, active holds and the pressed-button highlight.
void cancelStuckPress() {
    pendingButton = -1;
    pomoPressCandidate = -1;
    pendingHomeProfile = -1;
    pendingHomeGrid = false;
    homeClockPressActive = false;
    homePomoPressActive = false;
    swipeStartX = -1;
    swipeDone = false;
    gestureStartX = -1;
    gestureFired = false;
    touchContactFired = false;
    touchDebounceUntil = millis() + 300;
    if (lastPressedButton >= 0) {
        setButtonState(lastPressedButton, 0);
        drawButton(lastPressedButton);
        lastPressedButton = -1;
    }
}

void loop() {
    // BLE control link: keep advertising alive and publish the link state.
    bool wasBtLinked = btLinked;
    btLinked = btlink::connected();
    btlink::loop();
    // Keep the LAN backup warm while Bluetooth is the selected transport.
    serviceBackupWifi();
    // The boot-time sync runs before the companion has connected, so a fresh
    // BLE link has to pull the profile (and presets) by itself. Wait a moment
    // first: right after the link comes up the companion is still finishing
    // the handshake, and a request fired too early blocks the loop until it
    // times out (measured: a 5 s freeze, then a 267 ms sync).
    static unsigned long btSyncAt = 0;
    if (btLinked && !wasBtLinked && btActive()) {
        btReadyAt = millis() + 2500;
        btSyncAt = btReadyAt;
    }
    if (btLinked && btSyncAt && millis() >= btSyncAt) {
        btSyncAt = 0;
        Serial.println("BLE link up - syncing profile");
        syncProfile(true);
    }

    // No usable touch calibration (fresh board, wiped NVS, layout bump): the
    // default map can be wide enough that even the home page is unreachable,
    // so open the 4-corner calibration by itself once per boot.
    static bool calAutoOpened = false;
    if (touchCalNeeded && !calAutoOpened) {
        calAutoOpened = true;
        Serial.println("Touch calibration required - opening calibration screen");
        openTouchCalPage();
    }
    // Backlight phase-end alert blinking (non-blocking)
    updateBacklight();
    // Non-blocking buzzer sequences + MP3 streaming pump
    pumpBuzzer();
    musicPump();
    // WS2812B matrix animation pump
    ledPump();
    // Proven path: library reads on the custom-mapped bus (first init wins).
    // SD stays disabled (ENABLE_SD 0) so nothing ever remaps the bus.
    if (touch.tirqTouched() && touch.touched()) {
        // Median of 5 raw reads: this panel scatters hundreds of counts
        // between reads for the same finger spot; the median rejects the
        // outliers so one spiky frame can't teleport the point into the
        // neighbouring cell.
        TS_Point samples[5];
        int16_t xs[5], ys[5], zs[5];
        for (uint8_t i = 0; i < 5; i++) {
            samples[i] = touch.getPoint();
            xs[i] = samples[i].x;
            ys[i] = samples[i].y;
            zs[i] = samples[i].z;
        }
        touchPoint = samples[0];
        touchPoint.x = median5(xs);
        touchPoint.y = median5(ys);
        touchPoint.z = median5(zs);
        releaseStartedAt = 0;

        // Z-pressure floor: anything softer than a real finger is not a
        // touch at all. This is what neutralizes the stuck phantom for
        // good — it reads z≈400-640 wherever it drifts, real presses
        // read z≈1000+.
        //
        // Soft frame handling: the phantom re-occupies the panel the moment
        // a real finger lifts, so "soft" is NOT "cancel". A soft stretch
        // while pressed means the finger left: end the press (release) and
        // let every handler resolve its pending action normally. Only a
        // >120ms soft stretch counts as a release so a panel dip mid-press
        // cannot cut a press short, and the last GOOD position is kept so
        // handlers never act on the phantom's location.
        if (touchPoint.z < Z_MIN) {
            zHighFrames = 0;
            if (touchDown) {
                if (lowZSince == 0) lowZSince = millis();
                if (millis() - lowZSince >= 120) {
                    touchDown = false;
                    touchStartRawX = -1;
                    lowZSince = 0;
                    lastTouchActivity = millis();
                    Serial.println("Touch released (finger lifted, soft panel)");
                } else {
                    touchPoint = lastGoodPoint; // hold the real press position
                }
            } else {
                static unsigned long lastLowZLog = 0;
                if (millis() - lastLowZLog > 2000) {
                    Serial.printf("Low-z contact ignored raw=%d,%d z=%d\n",
                                  touchPoint.x, touchPoint.y, touchPoint.z);
                    lastLowZLog = millis();
                }
                // Diagnostics: a REAL press that reads below the floor would
                // move its position frame to frame; the resting phantom does
                // not. Log soft frames whose position jumps — that is the
                // signal for lowering Z_MIN based on data, not guesses.
                static int16_t softLastX = -1, softLastY = -1;
                if (softLastX >= 0 &&
                    (abs(touchPoint.x - softLastX) > 150 ||
                     abs(touchPoint.y - softLastY) > 150)) {
                    Serial.printf("Soft press moved raw=%d,%d z=%d (was %d,%d)\n",
                                  touchPoint.x, touchPoint.y, touchPoint.z,
                                  softLastX, softLastY);
                }
                softLastX = touchPoint.x;
                softLastY = touchPoint.y;
            }
        } else {
            // Contact accepted as real. No dead zones, no position-based
            // blocking: every position is trustworthy as long as z is high
            // (v13 proved dead zones land on real buttons; the z filter is
            // the only guard the phantom needs).
            lowZSince = 0;
            lastGoodPoint = touchPoint;
            // Require 2 consecutive accepted frames: a single phantom drift
            // spike (z briefly over the floor) can never start a contact and
            // arm a button.
            if (zHighFrames < 255) zHighFrames++;
            if (!touchDown && zHighFrames >= 2) {
                // New contact begins: remember where and when it started
                touchStartAt = millis();
                touchStartRawX = touchPoint.x;
                touchStartRawY = touchPoint.y;
            }
            if (zHighFrames >= 2) {
                touchDown = true;
                lastTouchActivity = millis();
            }
        }
    } else {
        zHighFrames = 0;
        // Release hysteresis (time-based): only a STEADY absence of contact
        // ends it. A sub-250ms dip mid-press is a panel glitch, not a lift.
        if (touchDown) {
            if (releaseStartedAt == 0) releaseStartedAt = millis();
            if (millis() - releaseStartedAt >= RELEASE_HYST_MS) {
                lastTouchActivity = millis(); // genuine release moment
                touchDown = false;
                touchStartRawX = -1;
                releaseStartedAt = 0;
            }
        } else {
            releaseStartedAt = 0;
        }
    }

    // Map touch coords once per frame (shared by gesture + handlers)
    mapTouchRaw(touchPoint, touchX, touchY);

    // New touch starts / ends: reset swipe-back state on release
    if (touchDown) {
        if (swipeStartX < 0) {
            swipeStartX = touchX;
            swipeStartY = touchY;
            ghostSettled = false;
            ghostFrames = 0;
            ghostLastX = -1;
            ghostLastY = -1;
        }
    } else {
        swipeStartX = -1;
        swipeDone = false;
    }

    // Fast universal back — a horizontal edge swipe (RIGHT->LEFT or LEFT->RIGHT)
    // lands on the home page from anywhere (any page or the grid; home -> grid).
    // Strict gating so ordinary TAPS (esp. right-edge profile buttons) are
    // never stolen: the drag must travel far and stay nearly horizontal.
    if (touchDown && !swipeDone) {
        bool onGrid = !anyOverlayActive();
        bool onHome = homePageActive;
        // Home has profile buttons at x 248..312 -> only the last few px count
        int16_t edgeX = onHome ? 300 : (onGrid ? 250 : 285);
        int16_t moveNeed = (onGrid || onHome) ? 60 : 40;
        int16_t dxR = swipeStartX - (int16_t)touchX;      // right->left drag
        int16_t dxL = (int16_t)touchX - swipeStartX;      // left->right drag
        int16_t dx = (dxR > dxL) ? dxR : dxL;
        int16_t dy = abs((int)touchY - swipeStartY);
        bool nearEdge = swipeStartX > edgeX ||
                        swipeStartX < (int16_t)SCREEN_WIDTH - edgeX;
        if (nearEdge && dx > moveNeed && dy < 35 && dx > dy * 2) {
            swipeDone = true;
            pendingButton = -1;
            pomoPressCandidate = -1;
            pendingHomeProfile = -1;
            gestureFired = true;
            touchDebounceUntil = millis() + 600;
            ignoreTouchUntil = millis() + 600;
            if (homePageActive) {
                closeHomeToGrid(); // home -> grid
            } else {
                // Close any open page silently (no intermediate grid draw),
                // then draw home in one shot
                if (musicPageActive) musicStop();
                calPageActive = false;
                calDetail = -1;
                musicPageActive = false;
                spotPageActive = false;
                touchCalPageActive = false;
                pomoPageActive = false;
                pomoPageIndex = -1;
                openHomePage();
            }
            Serial.println("Swipe -> home");
        }
    }

    // Hold top area/status bar for 2.5s to open the connection chooser anytime.
    // The timer MUST reset on release, otherwise any later short tap opens it.
    static unsigned long portalHoldStart = 0;
    if (touchDown) {
        TS_Point p = touchPoint;
        if (p.y < 800) {
            if (portalHoldStart == 0) portalHoldStart = millis();
            if (millis() - portalHoldStart > 2500) {
                portalHoldStart = 0;
                int choice = showTransportChooser(20000);
                bool restart = false;
                if (choice == TX_WIFI) {
                    if (!btMode && !btOnly && wifiConnected) {
                        Serial.println("Transport chooser: staying on Wi-Fi");
                    } else {
                        prefPutBool("bt_mode", false);
                        prefPutBool("bt_only", false);
                        prefPutInt("boot_choice", 1);
                        Serial.println("Transport chooser: Wi-Fi selected - restarting");
                        restart = true;
                    }
                } else if (choice == TX_BT_ONLY) {
                    if (btMode && btOnly) {
                        Serial.println("Transport chooser: already Bluetooth only");
                    } else {
                        prefPutBool("bt_mode", true);
                        prefPutBool("bt_only", true);
                        prefPutInt("boot_choice", 2);
                        Serial.println("Transport chooser: Bluetooth only selected - restarting");
                        restart = true;
                    }
                } else if (choice == TX_PORTAL) {
                    prefPutBool("bt_mode", false);
                    prefPutBool("bt_only", false);
                    prefPutBool("portal_once", true);
                    prefPutInt("boot_choice", 1);
                    Serial.println("Transport chooser: Wi-Fi setup portal selected - restarting");
                    restart = true;
                }
                if (restart) {
                    delay(250);
                    ESP.restart();
                }
                ignoreTouchUntil = millis() + 600;
                touchDebounceUntil = millis() + 600;
                redrawCurrentScreen();
                return;
            }
        } else {
            portalHoldStart = 0;
        }
    } else {
        portalHoldStart = 0;
    }

    // Home clock: tap = open grid, hold 2.5s = touch calibration.
    // Guarded by homePageActive: an armed clock press must never fire after
    // the page changed under it.
    if (homeClockPressActive) {
        if (!homePageActive) {
            homeClockPressActive = false;
        } else if (!touchDown) {
            homeClockPressActive = false;
            if (millis() - homeClockPressStart < 2500) {
                closeHomeToGrid();
            }
        } else if (millis() - homeClockPressStart > 2500) {
            homeClockPressActive = false;
            openTouchCalPage();
        }
    }

    // Home profile buttons: deferred execution on release — a phantom
    // contact never genuinely releases, so it can never switch profiles.
    // Only valid while the home page is still on screen.
    if (pendingHomeProfile >= 0) {
        if (!homePageActive) {
            pendingHomeProfile = -1;
        } else if (!touchDown) {
            uint8_t slot = (uint8_t)pendingHomeProfile;
            pendingHomeProfile = -1;
            switchToHomeProfile(slot);
        }
    }

    // Home info strip: a tap opens the program grid. A long press is left to
    // the status-bar portal gesture, so the grid never hijacks it.
    if (pendingHomeGrid) {
        if (!homePageActive) {
            pendingHomeGrid = false;
        } else if (!touchDown) {
            pendingHomeGrid = false;
            closeHomeToGrid();
        } else if (millis() - homeGridPressStart > 2000) {
            pendingHomeGrid = false;
        }
    }

    // Pomodoro grid button: release = tap (toggle/reset), hold = open page.
    // Dropped if the page changed under the press (swipe/home opened).
    if (pomoPressCandidate >= 0) {
        if (homePageActive || pomoPageActive) {
            setButtonState(pomoPressCandidate, 0);
            pomoPressCandidate = -1;
        } else if (!touchDown) {
            uint8_t idx = pomoPressCandidate;
            pomoPressCandidate = -1;
            pomoTapAction(idx);
        } else if (millis() - pomoPressStart > 900) {
            uint8_t idx = pomoPressCandidate;
            pomoPressCandidate = -1;
            setButtonState(idx, 0);
            pomoReturnHome = false;
            openPomoPage(idx);
        }
    }

    unsigned long currentTime = millis();

    processButtonResets();
    updateRunningIndicators();

    // Handle touch input (pages or grid). Skip all handlers while a
    // swipe-back just fired so they cannot act on that touch's tail.
    if (swipeDone) {
        // swipe-back consumed this touch: no handler action until release
    } else if (pomoPageActive) {
        handlePomoPageTouch();
    } else if (homePageActive) {
        handleHomeTouch();
    } else if (calPageActive) {
        handleCalTouch();
    } else if (musicPageActive) {
        handleMusicTouch();
    } else if (spotPageActive) {
        handleSpotTouch();
    } else if (touchCalPageActive) {
        handleTouchCalTouch();
    } else {
        handleTouch();
    }
    updatePresence();

    // Music page auto-closes after 2 minutes idle (only when stopped)
    if (musicPageActive && !musicPlaying && millis() - musicOpenedAt > 120000) {
        closeMusicPage();
    }

    // Calendar page auto-closes after 2 minutes
    if (calPageActive && millis() - calOpenedAt > 120000) {
        closeCalendarPage();
    }

    // Spotify page: refresh now-playing every 10s, auto-close after 5 min
    if (spotPageActive) {
        if (millis() - spotLastRefresh > 10000) {
            spotLastRefresh = millis();
            if (spotFetchNow()) drawSpotifyPage();
        }
        if (millis() - spotOpenedAt > 300000) {
            closeSpotifyPage();
        }
    }

    // Sync profile from server. Never during/just-after a touch: the HTTP
    // round-trip blocks touch polling, which felt like a laggy, misplaced
    // deck. Back off to 10s when the server is unreachable, and to 15s on
    // Bluetooth where every pull costs far more than a LAN round trip.
    const unsigned long syncEvery = serverAvailable
        ? (unsigned long)(btActive() ? SYNC_INTERVAL_BT : SYNC_INTERVAL)
        : (unsigned long)10000;
    if (netUp() && !btSettling() && !touchDown && millis() - lastTouchActivity > 800 &&
        (currentTime - lastSyncTime > syncEvery)) {
        syncProfile();
        lastSyncTime = currentTime;
    }

    // Update live widgets
    if (currentTime - lastWidgetUpdate > 1000) {
        updateWidgets();
        lastWidgetUpdate = currentTime;
    }

    // Refresh pomodoro page once per second / on state change
    if (pomoPageActive && pomoPageIndex != -1) {
        Button& pb = pomoViewButton();
        if (pomoPageDirty || pb.timerRemaining != pomoPageLastSecond) {
            pomoPageLastSecond = pb.timerRemaining;
            pomoPageDirty = false;
            drawPomoPage();
        }
    }

    // Refresh home page clock once per minute / on state change + data refresh
    if (homePageActive) {
        // Deferred data fetch: wait 700ms after opening so the user's first
        // taps (profile buttons) are processed BEFORE the loop blocks on HTTP.
        static unsigned long homeFetchAt = 0;
        if (homeFetchPending && millis() - homeOpenedAt > 700) {
            homeFetchPending = false;
            homeFetchAt = millis();
            fetchProfileNames(); // throttled internally (10s)
            bool stale = millis() - lastHomeInfoFetch > 15000;
            fetchHomeInfo(stale); // force only when older than 15s
        }
        if (millis() - lastHomeInfoFetch > 60000) {
            fetchHomeInfo(false);
            fetchProfileNames();
        }
        String hm = homeClockHM();
        if (homePageDirty) {
            homeLastClock = hm;
            homePageDirty = false;
            drawHomePage();
        } else if (hm != homeLastClock) {
            // Minute changed: redraw only the clock text (no full-screen
            // fill, so there is no visible flicker)
            homeLastClock = hm;
            updateHomeClock();
        }
        // Live pomodoro countdown: redraw only the pomo button twice a second
        static unsigned long lastHomePomoDraw = 0;
        if ((homePomo.timerRunning || homePomo.pomoAlert) &&
            millis() - lastHomePomoDraw >= 500) {
            lastHomePomoDraw = millis();
            updateHomePomoButton();
        }
        // Home pomodoro press resolution: release = -/+1 min or
        // start-pause (double-tap = reset), hold 1500ms = full page.
        // MUST use the filtered touchDown, NOT raw touch.touched(): the raw
        // signal stays high forever (phantom), which made the release branch
        // unreachable and the hold branch fire on EVERY press-carry-over.
        // The hold also requires the finger to STAY on the pill: drifting
        // away cancels it (a sliding finger is not a hold).
        if (homePomoPressActive) {
            if (!touchDown) {
                homePomoPressActive = false;
                int px = homePomoPressX;
                unsigned long now = millis();
                if (px < HOME_POMO_X + 32) {
                    pomoAdjustMinutes(-1);
                } else if (px > HOME_POMO_X + HOME_POMO_W - 32) {
                    pomoAdjustMinutes(1);
                } else if (now - homePomo.pomoLastTap < 600) {
                    homePomo.pomoLastTap = 0;
                    pomoResetBtn(homePomo);
                    Serial.println("Home pomodoro reset");
                } else {
                    homePomo.pomoLastTap = now;
                    pomoToggleRunBtn(homePomo);
                }
                updateHomePomoButton();
            } else if (abs((int)touchX - homePomoPressX) > 25 ||
                       abs((int)touchY - homePomoPressY) > 25) {
                homePomoPressActive = false; // slid off the pill: not a hold
            } else if (millis() - homePomoPressStart > 1500) {
                homePomoPressActive = false;
                pomoReturnHome = true;
                openPomoPage(255);
            }
        }
    }

    // Refresh status bar periodically (CPU/RAM/profile name)
    if (!anyOverlayActive() && currentTime - lastStatusBarDraw > 5000) {
        drawStatusBar();
        lastStatusBarDraw = currentTime;
    }

    delay(10);
}

// ===== Display Setup =====
void setupDisplay() {
    Serial.println("Initializing display...");
    pinMode(TFT_BACKLIGHT, OUTPUT);
    applyBacklight(true);
    tft.init();
    tft.setRotation(1); // Landscape: 320x240
    // This CYD batch renders every channel inverted (red->cyan,
    // black->white): flip the controller output back to normal.
    tft.invertDisplay(true);
    Serial.print("TFT dimensions: ");
    Serial.print(tft.width());
    Serial.print("x");
    Serial.println(tft.height());
    tft.fillScreen(deckBackgroundColor);
    tft.setTextColor(TFT_WHITE);
    tft.setTextSize(1);

    // Show splash screen (with the build tag — tells the flashed version
    // just by watching the device at power-up) and the Bluetooth name, so the
    // deck can be found in a phone scan without reading the serial log.
    tft.fillScreen(deckBackgroundColor);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.drawString("NexusDeck CYD", SCREEN_WIDTH/2, SCREEN_HEIGHT/2 - 44, 4);
    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString("Bluetooth: NaxusKey", SCREEN_WIDTH/2, SCREEN_HEIGHT/2 - 2, 2);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Initializing...", SCREEN_WIDTH/2, SCREEN_HEIGHT/2 + 26, 2);
    tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
    tft.drawString(FW_TAG, SCREEN_WIDTH/2, SCREEN_HEIGHT/2 + 50, 2);
    delay(2000);

    Serial.println("Display initialized!");
}


// ===== Touch Setup =====
void setupTouch() {
    Serial.println("Initializing touch screen...");
    SPI.begin(TOUCH_SCLK, TOUCH_MISO, TOUCH_MOSI);
    touch.begin();
    SPI.begin(TOUCH_SCLK, TOUCH_MISO, TOUCH_MOSI);
    touch.setRotation(1);
    Serial.println("Touch screen initialized!");
}

// ===== Setup Portal (NexusDeck-Setup) =====
// QR helpers: scan to join the setup WiFi instead of typing the password.
#define SETUP_SSID "NexusDeck-Setup"
#define SETUP_PASS "password123"
#define QR_VERSION 5
static uint8_t qrModules[256]; // fits version <= 6 (41x41 modules)

bool drawQRCode(const char* text, int x, int y, int scale) {
    QRCode code;
    if (qrcode_initText(&code, qrModules, QR_VERSION, ECC_LOW, text) != 0) {
        return false;
    }
    int size = code.size;
    tft.fillRect(x - scale, y - scale,
                 size * scale + scale * 2, size * scale + scale * 2, TFT_WHITE);
    for (uint8_t row = 0; row < size; row++) {
        for (uint8_t col = 0; col < size; col++) {
            if (qrcode_getModule(&code, col, row)) {
                tft.fillRect(x + col * scale, y + row * scale, scale, scale, TFT_BLACK);
            }
        }
    }
    return true;
}

void drawSetupQR() {
    char wifiQR[96];
    snprintf(wifiQR, sizeof(wifiQR), "WIFI:T:WPA;S:%s;P:%s;;", SETUP_SSID, SETUP_PASS);
    drawQRCode(wifiQR, 12, 44, 4); // 37x37 modules * 4 = 148px
}

// ===== Setup portal: Bluetooth opt-in =====
// Ticking the checkbox and pressing Save reboots the deck straight into the BLE
// link, so a deck with no reachable WiFi is never stuck in the portal.
// The flag is only persisted here: the restart happens after the portal
// returns, so the phone still gets its "Saved" page instead of a timeout.
static WiFiManagerParameter* g_btParam = nullptr;

void nexusSaveCallback() {
    if (g_btParam && g_btParam->getValue()[0] != '\0') {
        prefPutBool("bt_mode", true);
        prefPutBool("bt_only", true);
        Serial.println("Bluetooth selected in the portal - will restart into BLE only");
        prefPutInt("boot_choice", 2);
    }
}

void openSetupPortal() {
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_YELLOW, TFT_DARK_BG);
    tft.drawString("WiFi Setup", SCREEN_WIDTH / 2, 16, 4);

    drawSetupQR();

    tft.setTextDatum(ML_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Scan to join WiFi", 172, 52, 2);
    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString(SETUP_SSID, 172, 76, 2);
    tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
    tft.drawString("password123", 172, 98, 1);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Then open:", 172, 124, 2);
    tft.setTextColor(TFT_GREEN, deckBackgroundColor);
    tft.drawString("192.168.4.1", 172, 146, 2);
    tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
    tft.drawString("Set WiFi + Server IP", 172, 172, 1);
    tft.setTextDatum(MC_DATUM);

    Serial.println("Starting config portal: NexusDeck-Setup");
    WiFiManager wm;
    wm.setConfigPortalTimeout(180);

    WiFiManagerParameter custom_server_ip("server_ip", "Server URL (e.g. http://192.168.1.5:8765)", serverIP.c_str(), 60);
    wm.addParameter(&custom_server_ip);
    WiFiManagerParameter custom_api_token("api_token", "API token (Studio > System > Security)", apiToken.c_str(), 64);
    wm.addParameter(&custom_api_token);
    WiFiManagerParameter custom_bg_color("bg_color", "Background color (pick from the list)", bgColorHex.c_str(), 8, "type=\"color\"");
    wm.addParameter(&custom_bg_color);
    WiFiManagerParameter custom_bg_follow("bg_follow", "Use custom background color (uncheck to follow profile)", "", 2, "type=\"checkbox\"");
    wm.addParameter(&custom_bg_follow);
    WiFiManagerParameter custom_bt("bt_mode", "Use Bluetooth only - WiFi off (no network needed)", "", 2, "type=\"checkbox\"");
    wm.addParameter(&custom_bt);
    g_btParam = &custom_bt;
    wm.setSaveParamsCallback(nexusSaveCallback);

    if (!wm.startConfigPortal("NexusDeck-Setup", "password123")) {
        // Nobody configured the deck: keep it reachable over BLE instead of
        // reboot-looping back into the same portal.
        Serial.println("Portal timeout - starting Bluetooth fallback");
        btFallback = true;
        btlink::setFwTag(FW_TAG);
        String btName = btDeviceName();
        btlink::begin(btName.c_str());
        Serial.printf("BLE control link: %s\n", btName.c_str());
    }

    // Bluetooth is a transport of its own: pick it here and the deck reboots
    // straight into the BLE link (no WiFi, no server IP needed).
    if (custom_bt.getValue()[0] != '\0') {
        prefPutBool("bt_mode", true);
        prefPutBool("bt_only", true);
        prefPutInt("boot_choice", 2);
        Serial.println("Bluetooth selected in the portal - restarting");
        delay(300);
        ESP.restart();
    }

    String newIP = custom_server_ip.getValue();
    newIP.trim();
    if (newIP.length() > 0) {
        if (!newIP.startsWith("http://") && !newIP.startsWith("https://")) {
            newIP = "http://" + newIP;
        }
        if (newIP.indexOf(':', 7) == -1) {
            newIP += ":8765";
        }
        saveIP(newIP);
    }

    String newToken = custom_api_token.getValue();
    if (newToken.length() > 0) {
        saveApiToken(newToken);
        Serial.println("API token saved");
    }

    String followBg = custom_bg_follow.getValue();
    String newBg = custom_bg_color.getValue();
    newBg.trim();
    // Unchecked checkbox submits nothing, so getValue() keeps its
        // default: empty means FOLLOW profile, "1" means custom color.
        if (followBg.length() == 0 || newBg.length() == 0) {
        preferences.begin("deck", false);
        preferences.putBool("bg_custom", false);
        preferences.end();
        bgColorCustom = false;
    } else {
        if (!newBg.startsWith("#")) {
            newBg = "#" + newBg;
        }
        bool valid = (newBg.length() == 7);
        for (int i = 1; valid && i < 7; i++) {
            char c = newBg.charAt(i);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) {
                valid = false;
            }
        }
        if (valid) {
            newBg.toLowerCase();
            preferences.begin("deck", false);
            preferences.putString("bg_color", newBg);
            preferences.putBool("bg_custom", true);
            preferences.end();
            bgColorHex = newBg;
            bgColorCustom = true;
            deckBackgroundColor = parseColor(bgColorHex);
        } else {
            Serial.println("Invalid background color, keeping previous");
        }
    }

    prefPutInt("boot_choice", 1);
    Serial.println("Setup saved, restarting...");
    delay(500);
    ESP.restart();
}

// ===== On-device transport chooser =====
// Shown on a blank deck at first boot, and any time the top bar is held in
// Bluetooth mode. Draws two big touch cards (Wi-Fi / Bluetooth only) plus a
// direct Wi-Fi Setup Portal button. Returns TX_CANCEL when the timeout expires
// (or timeoutMs == 0 waits forever).
static const int16_t TX_CARD_Y = 44;
static const int16_t TX_CARD_H = 122;

static int8_t transportHitTest(uint16_t x, uint16_t y) {
    if (y >= TX_CARD_Y && y <= TX_CARD_Y + TX_CARD_H) {
        if (x >= 10 && x <= 154) return TX_WIFI;
        if (x >= 166 && x <= 310) return TX_BT_ONLY;
    }
    if (x >= 54 && x <= 266 && y >= 180 && y <= 222) return TX_PORTAL;
    return -1;
}

static void drawTransportChooser() {
    uint16_t wifiCard = tft.color565(16, 34, 58);
    uint16_t btCard = tft.color565(14, 44, 28);
    tft.fillScreen(TFT_BLACK);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString("Choose connection", SCREEN_WIDTH / 2, 18, 2);

    // Wi-Fi card
    tft.fillRoundRect(10, TX_CARD_Y, 144, TX_CARD_H, 8, wifiCard);
    tft.drawRoundRect(10, TX_CARD_Y, 144, TX_CARD_H, 8, TFT_CYAN);
    tft.setTextColor(TFT_CYAN, wifiCard);
    tft.drawString("Wi-Fi", 82, TX_CARD_Y + 34, 4);
    tft.setTextColor(TFT_WHITE, wifiCard);
    tft.drawString("Use saved network", 82, TX_CARD_Y + 76, 1);
    tft.drawString("or setup portal", 82, TX_CARD_Y + 92, 1);

    // Bluetooth-only card
    tft.fillRoundRect(166, TX_CARD_Y, 144, TX_CARD_H, 8, btCard);
    tft.drawRoundRect(166, TX_CARD_Y, 144, TX_CARD_H, 8, TFT_GREEN);
    tft.setTextColor(TFT_GREEN, btCard);
    tft.drawString("Bluetooth", 238, TX_CARD_Y + 30, 4);
    tft.setTextColor(TFT_WHITE, btCard);
    tft.drawString("Only", 238, TX_CARD_Y + 58, 2);
    tft.drawString("No Wi-Fi needed", 238, TX_CARD_Y + 92, 1);

    // Direct setup portal button
    tft.fillRoundRect(54, 180, 212, 42, 8, TFT_DARKGREY);
    tft.drawRoundRect(54, 180, 212, 42, 8, TFT_LIGHTGREY);
    tft.setTextColor(TFT_WHITE, TFT_DARKGREY);
    tft.drawString("Wi-Fi Setup Portal", SCREEN_WIDTH / 2, 201, 2);

    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_DARKGREY, TFT_BLACK);
    tft.drawString("Hold top bar anytime", SCREEN_WIDTH / 2, 232, 1);
}

static void drawTransportHighlight(int8_t choice) {
    if (choice == TX_WIFI) {
        tft.drawRoundRect(9, TX_CARD_Y - 1, 146, TX_CARD_H + 2, 9, TFT_WHITE);
        tft.drawRoundRect(10, TX_CARD_Y, 144, TX_CARD_H, 8, TFT_WHITE);
    } else if (choice == TX_BT_ONLY) {
        tft.drawRoundRect(165, TX_CARD_Y - 1, 146, TX_CARD_H + 2, 9, TFT_WHITE);
        tft.drawRoundRect(166, TX_CARD_Y, 144, TX_CARD_H, 8, TFT_WHITE);
    } else if (choice == TX_PORTAL) {
        tft.drawRoundRect(53, 179, 214, 44, 9, TFT_WHITE);
        tft.drawRoundRect(54, 180, 212, 42, 8, TFT_WHITE);
    }
}

int showTransportChooser(uint32_t timeoutMs) {
    Serial.println("Transport chooser shown");
    drawTransportChooser();
    unsigned long startedAt = millis();
    unsigned long releasedAt = 0;
    bool armed = false;
    int8_t highlight = -1;

    while (true) {
        bool pressed = false;
        uint16_t tx = 0, ty = 0;
        if (touch.tirqTouched() && touch.touched()) {
            TS_Point samples[5];
            int16_t xs[5], ys[5], zs[5];
            for (uint8_t i = 0; i < 5; i++) {
                samples[i] = touch.getPoint();
                xs[i] = samples[i].x;
                ys[i] = samples[i].y;
                zs[i] = samples[i].z;
            }
            TS_Point p;
            p.x = median5(xs);
            p.y = median5(ys);
            p.z = median5(zs);
            if (p.z >= Z_MIN) {
                mapTouchRaw(p, tx, ty);
                pressed = true;
            }
        }
        if (pressed) {
            releasedAt = 0;
            if (armed) {
                int8_t hit = transportHitTest(tx, ty);
                if (hit >= 0) {
                    Serial.printf("Transport chooser pick=%d\n", (int)hit);
                    if (hit != highlight) {
                        if (highlight >= 0) drawTransportChooser();
                        drawTransportHighlight(hit);
                        highlight = hit;
                    }
                    // Wait for the finger to lift so the tap cannot leak into
                    // the deck UI behind this screen.
                    unsigned long liftDeadline = millis() + 2000;
                    while (millis() < liftDeadline) {
                        delay(15);
                        if (!(touch.tirqTouched() && touch.touched())) break;
                    }
                    delay(60);
                    return hit;
                }
            }
        } else {
            if (releasedAt == 0) releasedAt = millis();
            if (!armed && millis() - releasedAt >= 150) armed = true;
        }
        if (timeoutMs > 0 && millis() - startedAt >= timeoutMs) {
            return TX_CANCEL;
        }
        btlink::loop();
        delay(15);
    }
}

void redrawCurrentScreen() {
    if (touchCalPageActive) { drawTouchCalPage(); return; }
    if (homePageActive) { drawHomePage(); return; }
    if (musicPageActive) { drawMusicPage(); return; }
    if (calPageActive) { drawCalendarPage(); return; }
    if (spotPageActive) { drawSpotifyPage(); return; }
    if (pomoPageActive) { drawPomoPage(); return; }
    drawAllButtons();
    drawStatusBar();
}

// ===== WiFi Setup =====
// Try the credentials saved over Bluetooth (or by an earlier portal) before
// WiFiManager. Without this a deck whose network changed would sit in the
// captive portal even though good credentials were just pushed over BLE.
bool connectSavedWifi(uint32_t timeoutMs) {
    String ssid = prefGetString("wifi_ssid");
    String pass = prefGetString("wifi_pass");
    if (ssid.length() == 0) return false;
    WiFi.mode(WIFI_STA);
    // ESP-IDF aborts ("Should enable WiFi modem sleep when both WiFi and
    // Bluetooth are enabled") if modem sleep is off while the BLE controller
    // runs. NaxusKey advertises on every boot, so WiFi keeps modem sleep on.
    if (!btlink::enabled()) WiFi.setSleep(false);
    WiFi.setTxPower(WIFI_POWER_11dBm);
    WiFi.begin(ssid.c_str(), pass.c_str());
    unsigned long start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < timeoutMs) {
        delay(250);
    }
    return WiFi.status() == WL_CONNECTED;
}

void setupWiFi() {
    // Bluetooth transport: no captive portal and no blocking connect. The BLE
    // link is the pipe; WiFi (only if credentials were saved earlier) is a
    // silent fallback so the Studio can switch the deck back to LAN.
    if (btMode) {
        if (btOnly) {
            // "Bluetooth only": abandon WiFi completely. Turn the radio off so
            // it neither rejoins a saved network nor competes with BLE for the
            // shared 2.4 GHz front end.
            WiFi.disconnect(true);
            WiFi.mode(WIFI_OFF);
            wifiConnected = false;
            Serial.println("Bluetooth transport: WiFi radio off (Bluetooth only)");
            return;
        }
        // Bluetooth is the primary pipe and WiFi is only the backup. The link is
        // still warmed up here (never blocking, never a portal) so the deck can
        // answer over LAN whenever the companion is not attached - and comes
        // back to Bluetooth the moment it is.
        WiFi.mode(WIFI_STA);
        String backupSsid = prefGetString("wifi_ssid");
        if (backupSsid.length() > 0) {
            if (!btlink::enabled()) WiFi.setSleep(false);
            WiFi.setTxPower(WIFI_POWER_11dBm);
            WiFi.begin(backupSsid.c_str(), prefGetString("wifi_pass").c_str());
            Serial.printf("Bluetooth transport: WiFi backup \"%s\" warming up\n",
                          backupSsid.c_str());
        } else {
            Serial.println("Bluetooth transport: no saved WiFi (Bluetooth only)");
        }
        return;
    }

    // "Wi-Fi Setup Portal" picked from the chooser: skip the saved-network
    // fast path and open the portal directly, even when credentials exist.
    bool portalOnce = prefGetBool("portal_once", false);
    if (portalOnce) {
        prefPutBool("portal_once", false);
        WiFi.mode(WIFI_STA);
        openSetupPortal();
        return;
    }

    String savedSsid = prefGetString("wifi_ssid");
    if (savedSsid.length() > 0) {
        tft.fillScreen(deckBackgroundColor);
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_WHITE, deckBackgroundColor);
        tft.drawString("Connecting to WiFi...", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, 2);
        Serial.printf("Trying saved WiFi \"%s\"\n", savedSsid.c_str());
        if (connectSavedWifi(25000)) {
            wifiConnected = true;
            prefPutInt("boot_choice", 1);
            tft.fillScreen(deckBackgroundColor);
            tft.setTextColor(TFT_GREEN, deckBackgroundColor);
            tft.drawString("WiFi Connected!", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2 - 20, 4);
            tft.setTextColor(TFT_WHITE, deckBackgroundColor);
            tft.drawString(WiFi.localIP().toString(), SCREEN_WIDTH / 2,
                           SCREEN_HEIGHT / 2 + 16, 2);
            Serial.printf("WiFi connected: %s\n", WiFi.localIP().toString().c_str());
            delay(600);
            return;
        }
        Serial.println("Saved WiFi did not answer - opening the setup portal");
    }

    WiFiManager wm;
    // Short portal window on the normal boot path: if the saved network is
    // gone, drop into the BLE fallback quickly instead of sitting in the
    // captive portal for three minutes.
    wm.setConfigPortalTimeout(90);

    WiFiManagerParameter custom_server_ip("server_ip", "Server URL (e.g. http://192.168.1.5:8765)", serverIP.c_str(), 60);
    wm.addParameter(&custom_server_ip);
    WiFiManagerParameter custom_api_token("api_token", "API token (Studio > System > Security)", apiToken.c_str(), 64);
    wm.addParameter(&custom_api_token);
    WiFiManagerParameter custom_bg_color("bg_color", "Background color (pick from the list)", bgColorHex.c_str(), 8, "type=\"color\"");
    wm.addParameter(&custom_bg_color);
    WiFiManagerParameter custom_bg_follow("bg_follow", "Use custom background color (uncheck to follow profile)", "", 2, "type=\"checkbox\"");
    wm.addParameter(&custom_bg_follow);
    WiFiManagerParameter custom_bt("bt_mode", "Use Bluetooth only - WiFi off (no network needed)", "", 2, "type=\"checkbox\"");
    wm.addParameter(&custom_bt);
    g_btParam = &custom_bt;
    wm.setSaveParamsCallback(nexusSaveCallback);

    bool needPortal = (serverIP.length() == 0 || !serverIP.startsWith("http"));

    if (needPortal) {
        openSetupPortal();
    } else {
        tft.fillScreen(deckBackgroundColor);
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_WHITE, TFT_DARK_BG);
        tft.drawString("Connecting to WiFi...", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, 2);

        if (!wm.autoConnect("NexusDeck-Setup", "password123")) {
            // No WiFi: the SD profile keeps the buttons working standalone,
            // and the BLE link is started so the deck is never unreachable
            // (a renamed hotspot used to brick it in the portal forever).
            wifiConnected = false;
            if (sdLoadLastProfile()) {
                offlineMode = true;
                Serial.println("Offline mode: SD profile loaded");
            }
            Serial.println("No WiFi - starting Bluetooth fallback");
            btFallback = true;
            btlink::setFwTag(FW_TAG);
            String btName = btDeviceName();
            btlink::begin(btName.c_str());
            Serial.printf("BLE control link: %s\n", btName.c_str());
        }
    }

    // The portal may also have been used to pick Bluetooth instead of WiFi.
    if (custom_bt.getValue()[0] != '\0') {
        prefPutBool("bt_mode", true);
        prefPutBool("bt_only", true);
        prefPutInt("boot_choice", 2);
        Serial.println("Bluetooth selected in the portal - restarting");
        delay(300);
        ESP.restart();
    }

    String newIP = custom_server_ip.getValue();
    newIP.trim();
    if (newIP.length() > 0) {
        if (!newIP.startsWith("http://") && !newIP.startsWith("https://")) {
            newIP = "http://" + newIP;
        }
        if (newIP.indexOf(':', 7) == -1) {
            newIP += ":8765";
        }
        saveIP(newIP);
    }

    String newToken = custom_api_token.getValue();
    if (newToken.length() > 0) {
        saveApiToken(newToken);
        Serial.println("API token saved");
    }

    String followBg = custom_bg_follow.getValue();
    String newBg = custom_bg_color.getValue();
    newBg.trim();
    // Unchecked checkbox submits nothing, so getValue() keeps its
        // default: empty means FOLLOW profile, "1" means custom color.
        if (followBg.length() == 0 || newBg.length() == 0) {
        preferences.begin("deck", false);
        preferences.putBool("bg_custom", false);
        preferences.end();
        bgColorCustom = false;
    } else {
        if (!newBg.startsWith("#")) {
            newBg = "#" + newBg;
        }
        bool valid = (newBg.length() == 7);
        for (int i = 1; valid && i < 7; i++) {
            char c = newBg.charAt(i);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) {
                valid = false;
            }
        }
        if (valid) {
            newBg.toLowerCase();
            preferences.begin("deck", false);
            preferences.putString("bg_color", newBg);
            preferences.putBool("bg_custom", true);
            preferences.end();
            bgColorHex = newBg;
            bgColorCustom = true;
            deckBackgroundColor = parseColor(bgColorHex);
        } else {
            Serial.println("Invalid background color, keeping previous");
        }
    }

    wifiConnected = (WiFi.status() == WL_CONNECTED);
    if (wifiConnected) {
        prefPutInt("boot_choice", 1);
        if (!btlink::enabled()) WiFi.setSleep(false);
        WiFi.setTxPower(WIFI_POWER_11dBm);
        // Remember what the portal actually joined, so the next boot can use
        // the same fast path (and so a later Bluetooth edit replaces these).
        String liveSsid = WiFi.SSID();
        if (liveSsid.length() > 0) {
            prefPutString("wifi_ssid", liveSsid);
            prefPutString("wifi_pass", WiFi.psk());
            Serial.printf("Saved WiFi \"%s\" for the next boot\n", liveSsid.c_str());
        }
    }

    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_GREEN, deckBackgroundColor);
    tft.drawString("WiFi Connected!", SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2 - 20, 4);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Server: " + serverIP, SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2 + 20, 2);
    delay(1500);

    Serial.println("WiFi connected!");
    Serial.println("Server URL: " + serverIP);
}

// ===== Draw Single Button =====
void drawButton(uint8_t index) {
    if (index >= BUTTON_COUNT) return;
    if (cellToAnchor[index] != index) return; // covered by a merged button

    // Calculate button position and merged card size
    uint8_t col = index % GRID_COLS;
    uint8_t row = index / GRID_COLS;
    uint8_t colSpan = buttons[index].colSpan ? buttons[index].colSpan : 1;
    uint8_t rowSpan = buttons[index].rowSpan ? buttons[index].rowSpan : 1;
    if (col + colSpan > GRID_COLS) colSpan = (uint8_t)(GRID_COLS - col);
    if (row + rowSpan > GRID_ROWS) rowSpan = (uint8_t)(GRID_ROWS - row);
    if (colSpan < 1) colSpan = 1;
    if (rowSpan < 1) rowSpan = 1;

    int16_t btnW = BUTTON_WIDTH * colSpan + BUTTON_PADDING * (colSpan - 1);
    int16_t btnH = BUTTON_HEIGHT * rowSpan + BUTTON_PADDING * (rowSpan - 1);
    int16_t x = BUTTON_PADDING + col * (BUTTON_WIDTH + BUTTON_PADDING);
    int16_t y = GRID_Y_OFFSET + BUTTON_PADDING + row * (BUTTON_HEIGHT + BUTTON_PADDING);

    Button& btn = buttons[index];

    // Modern card look: dark card + subtle border; the button's own color
    // is an ACCENT (bottom bar + icon tint) instead of a full fill.
    uint16_t cardBg = UI_CARD;
    uint16_t borderCol = UI_BORDER;
    uint16_t accent = btn.color;
    bool filled = false; // pressed state: whole card lights up in the accent

    if (btn.state == 1) { // Pressed: card fills with the accent (tactile flash)
        cardBg = accent;
        borderCol = TFT_WHITE;
        filled = true;
    } else if (btn.state == 2) { // Running
        borderCol = TFT_CYAN;
        accent = TFT_CYAN;
    } else if (btn.state == 3) { // Success
        borderCol = TFT_GREEN;
        accent = TFT_GREEN;
    } else if (btn.state == 4) { // Error
        borderCol = TFT_RED;
        accent = TFT_RED;
    }

    // One reusable sprite for every 1x1 button redraw: creating/freeing a
    // 10KB sprite 12x per grid repaint was the main cost of returning from a
    // page. Merged buttons can be much larger, so they draw directly on the
    // TFT instead of allocating an oversized sprite (memory-safe on ESP32).
    static TFT_eSprite btnSprite(&tft);
    static bool btnSpriteReady = false;
    if (!btnSpriteReady) {
        btnSprite.setColorDepth(16);
        btnSpriteReady = btnSprite.createSprite(BUTTON_WIDTH, BUTTON_HEIGHT) != nullptr;
    }
    if (!btnSpriteReady || colSpan > 1 || rowSpan > 1) {
        // Direct-draw path: spans + low-memory fallback (slight flicker).
        tft.fillRoundRect(x, y, btnW, btnH, 8, cardBg);
        tft.drawRoundRect(x, y, btnW, btnH, 8, borderCol);
        if (!filled) {
            tft.fillRoundRect(x + 8, y + btnH - 9, btnW - 16, 5, 2, accent);
        }
        uint16_t iconColor = filled ? TFT_WHITE : accent;
        bool hasIcon = btn.icon.length() > 0;
        if (hasIcon) {
            tft.setTextColor(iconColor, cardBg);
            tft.setTextDatum(MC_DATUM);
            int iconY = (btn.label.length() > 0) ? (y + (btnH * 2) / 5) : (y + btnH / 2);
            int maxIcon = (btnW > BUTTON_WIDTH) ? 12 : 8;
            tft.drawString(truncateText(displayIcon(btn.icon), maxIcon),
                           x + btnW / 2, iconY, 2);
        }
        if (btn.label.length() > 0) {
            tft.setTextColor(TFT_WHITE, cardBg);
            tft.setTextDatum(MC_DATUM);
            int labelY = hasIcon ? (y + (btnH * 2) / 3) : (y + btnH / 2);
            int maxLabel = (btnW > BUTTON_WIDTH) ? 16 : 10;
            tft.drawString(truncateText(btn.label, maxLabel),
                           x + btnW / 2, labelY, 2);
        }
        return;
    }
    TFT_eSprite& sprite = btnSprite;
    sprite.fillSprite(deckBackgroundColor);
    sprite.fillRoundRect(0, 0, BUTTON_WIDTH, BUTTON_HEIGHT, 8, cardBg);
    sprite.drawRoundRect(0, 0, BUTTON_WIDTH, BUTTON_HEIGHT, 8, borderCol);
    // Accent pill at the bottom of the card (hidden while pressed: the
    // whole card is the accent then)
    if (!filled) {
        sprite.fillRoundRect(10, BUTTON_HEIGHT - 9, BUTTON_WIDTH - 20, 5, 2, accent);
    }

    // Draw icon as a real shape when known, otherwise as text (icon is
    // tinted with the accent for cohesion; white when the card is filled)
    uint16_t iconColor = filled ? TFT_WHITE : accent;
    if (btn.icon.length() > 0) {
        if (!drawIconShape(sprite, btn.icon, BUTTON_WIDTH / 2, (BUTTON_HEIGHT / 2) - 6, iconColor, cardBg)) {
            sprite.setTextColor(iconColor, cardBg);
            sprite.setTextDatum(MC_DATUM);
            sprite.drawString(truncateText(displayIcon(btn.icon), 8), BUTTON_WIDTH / 2, (BUTTON_HEIGHT / 2) - 6, 2);
        }
    }

    // Draw label
    if (btn.label.length() > 0) {
        sprite.setTextColor(TFT_WHITE, cardBg);
        sprite.setTextDatum(MC_DATUM);
        int labelY = (btn.icon.length() > 0) ? ((BUTTON_HEIGHT * 2) / 3) : (BUTTON_HEIGHT / 2);
        sprite.drawString(truncateText(btn.label, 10), BUTTON_WIDTH / 2, labelY, 2);
    }

    sprite.pushSprite(x, y);
}

// ===== Draw All Buttons =====
void drawAllButtons() {
    drawDeckBackground();
    for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
        if (cellToAnchor[i] == i) drawButton(i);
    }
}

void showGridOrPage() {
    unsigned long started = millis();
    drawAllButtons();
    Serial.printf("GRID REDRAW: %lums\n", millis() - started);
}

void drawDeckBackground() {
    tft.fillScreen(deckBackgroundColor);
    statusBarDrawn = false;
}

// ===== Handle Touch Input =====
unsigned long lastRealTouchMs = 0;
TS_Point touchPoint(0, 0, 0);
bool touchDown = false;


void touchSelfTest() {
    // Boot touch check via the proven library path. HOLD the screen when
    // told; verdict by pressure VARIANCE (a live chip swings by hundreds).
    tft.fillScreen(TFT_BLACK);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_YELLOW, TFT_BLACK);
    tft.drawString("TOUCH AND HOLD", SCREEN_WIDTH / 2, 100, 4);
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString("15 seconds", SCREEN_WIDTH / 2, 140, 2);
    Serial.println("TOUCH-TEST: TOUCH AND HOLD NOW (15s)...");
    uint16_t zmin = 65535, zmax = 0;
    uint8_t presses = 0;
    unsigned long until = millis() + 15000;
    while (millis() < until) {
        if (touch.tirqTouched() && touch.touched()) {
            TS_Point p = touch.getPoint();
            if (p.x < 8000 && p.y < 8000) {
                presses++;
                uint16_t z = (uint16_t)p.z;
                if (z < zmin) zmin = z;
                if (z > zmax) zmax = z;
            }
        }
        delay(50);
    }
    tft.fillScreen(deckBackgroundColor);
    uint16_t spread = (zmax >= zmin && presses > 0) ? (uint16_t)(zmax - zmin) : 0;
    Serial.printf("TOUCH-TEST: presses=%u zmin=%u zmax=%u spread=%u verdict=%s\n",
                  presses, zmin == 65535 ? 0 : zmin, zmax, spread,
                  (presses > 3 && spread > 50) ? "ALIVE" : "silent");
}

// ===== Touch calibration (per-unit, NVS-persisted) =====
// Opened from the home page: hold the clock circle for 2.5 seconds.
// Four crosshair targets (screen corners) are touched in order; the raw
// readings at the corners define the linear raw->screen map, replacing
// the old fixed 200..3700 / 240..3800 guess that pressed neighbour keys
// on units whose resistive panel is slightly off.

void mapTouchRaw(const TS_Point& p, uint16_t& outX, uint16_t& outY) {
    // Linear raw->screen map from measured corner endpoints. calSwap covers
    // units whose resistive panel is rotated 90° vs the display; inversion
    // is handled automatically because both ends are measured, never assumed.
    float vx = calSwap ? (float)p.y : (float)p.x;
    float vy = calSwap ? (float)p.x : (float)p.y;
    int32_t x = (int32_t)((vx - calX0) * (SCREEN_WIDTH - 1) / (calX1 - calX0));
    int32_t y = (int32_t)((vy - calY0) * (SCREEN_HEIGHT - 1) / (calY1 - calY0));
    outX = constrain(x, 0, SCREEN_WIDTH - 1);
    outY = constrain(y, 0, SCREEN_HEIGHT - 1);
}

// Bump when the calibration storage layout/validity changes: old (or
// garbage) stored values are ignored and defaults are used until the user
// recalibrates. v3 wipes the broken cal saved on units with scatter.
#define TCAL_VER 5

void loadTouchCal() {
    preferences.begin("deck", true);
    uint8_t ver = preferences.getUChar("tc_ver", 0);
    if (ver != TCAL_VER) {
        preferences.end();
        calSwap = false;
        // X/Y defaults measured on THIS unit from confirmed button presses:
        // the old 200..3700 / 240..3800 guesses were stretched vs the
        // panel's real active area, so every press landed one ROW below
        // (Y -> 1273..3208) and one COLUMN right (X -> 806..3700) of its
        // cell ("VS Code opens the app beside/beneath it").
        calX0 = 806; calX1 = 3700;
        calY0 = 1273; calY1 = 3208;
        touchCalNeeded = true;
        Serial.println("Touch cal: stored version mismatch -> defaults (recalibrate!)");
        Serial.printf("Touch cal: swap=0 x %.0f..%.0f  y %.0f..%.0f\n", calX0, calX1, calY0, calY1);
        return;
    }
    touchCalNeeded = false;
    calSwap = preferences.getBool("tc_swap", false);
    calX0 = preferences.getFloat("tc_x0", 200.0f);
    calX1 = preferences.getFloat("tc_x1", 3700.0f);
    calY0 = preferences.getFloat("tc_y0", 240.0f);
    calY1 = preferences.getFloat("tc_y1", 3800.0f);
    preferences.end();
    // Insane stored values fall back to the measured unit map
    if (fabsf(calX1 - calX0) < 800) { calX0 = 806; calX1 = 3700; }
    if (fabsf(calY1 - calY0) < 800) { calY0 = 1273; calY1 = 3208; }
    Serial.printf("Touch cal: swap=%d x %.0f..%.0f  y %.0f..%.0f\n",
                  calSwap, calX0, calX1, calY0, calY1);
}

void saveTouchCal() {
    preferences.begin("deck", false);
    preferences.putUChar("tc_ver", TCAL_VER);
    preferences.putBool("tc_swap", calSwap);
    preferences.putFloat("tc_x0", calX0);
    preferences.putFloat("tc_x1", calX1);
    preferences.putFloat("tc_y0", calY0);
    preferences.putFloat("tc_y1", calY1);
    preferences.end();
}

// Erase the stored calibration (verify screen hold-5s gesture)
void resetTouchCal() {
    preferences.begin("deck", false);
    preferences.remove("tc_ver");
    preferences.remove("tc_swap");
    preferences.remove("tc_x0");
    preferences.remove("tc_x1");
    preferences.remove("tc_y0");
    preferences.remove("tc_y1");
    preferences.end();
    Serial.println("Touch cal reset -> rebooting with defaults");
}

// Landscape corner targets: TL, TR, BR, BL (inset 24px from each edge)
const int16_t TCAL_TARGETS[4][2] = {{24, 24}, {295, 24}, {295, 215}, {24, 215}};

void drawTouchCalPage() {
    tft.fillScreen(TFT_BLACK);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString("TOUCH CALIBRATION", SCREEN_WIDTH / 2, 8, 2);
    tft.setTextColor(TFT_SILVER, TFT_BLACK);
    tft.drawString("Touch the centre of each cross", SCREEN_WIDTH / 2, 228, 2);
    int16_t tx = TCAL_TARGETS[tcalTarget][0];
    int16_t ty = TCAL_TARGETS[tcalTarget][1];
    tft.drawCircle(tx, ty, 12, TFT_CYAN);
    tft.drawLine(tx - 16, ty, tx + 16, ty, TFT_CYAN);
    tft.drawLine(tx, ty - 16, tx, ty + 16, TFT_CYAN);
    char step[8];
    snprintf(step, sizeof(step), "%u/4", tcalTarget + 1);
    tft.setTextColor(TFT_YELLOW, TFT_BLACK);
    tft.drawString(step, SCREEN_WIDTH / 2, 46, 2);
}

void openTouchCalPage() {
    // Leave every other page: the touch dispatch checks homePageActive (and
    // pomoPageActive) BEFORE touchCalPageActive, so a home page left open
    // silently swallowed all four corner taps.
    homePageActive = false;
    pomoPageActive = false;
    pomoPageIndex = -1;
    cancelStuckPress();
    touchCalPageActive = true;
    tcalVerify = false;
    tcalTarget = 0;
    tcalSumX = tcalSumY = 0;
    tcalSamples = 0;
    tcalReady = false; // opening finger is still down somewhere
    drawTouchCalPage();
    Serial.println("Touch calibration opened (home: hold clock 2.5s)");
}

// Least-squares error of fitting raw counts -> pixels for one axis over
// the 4 corner samples (used to auto-detect a 90° panel rotation).
static float tcalAxisError(const int16_t* raw, const int16_t* target) {
    float mv = 0, mt = 0;
    for (uint8_t i = 0; i < 4; i++) { mv += raw[i]; mt += target[i]; }
    mv /= 4.0f; mt /= 4.0f;
    float num = 0, den = 0;
    for (uint8_t i = 0; i < 4; i++) {
        float dv = raw[i] - mv, dt = target[i] - mt;
        num += dv * dt;
        den += dv * dv;
    }
    if (fabsf(den) < 1.0f) return 1e9f;
    float slope = num / den;
    float intercept = mt - slope * mv;
    float err = 0;
    for (uint8_t i = 0; i < 4; i++) {
        float pred = slope * raw[i] + intercept - target[i];
        err += pred * pred;
    }
    return err;
}

void drawTouchVerifyPage() {
    tft.fillScreen(TFT_BLACK);
    // Numbered 4x3 grid: press a cell and its border lights cyan — this
    // shows exactly which button index the firmware believes was touched.
    tft.setTextDatum(MC_DATUM);
    for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
        uint8_t col = i % GRID_COLS;
        uint8_t row = i / GRID_COLS;
        int16_t bx = BUTTON_PADDING + col * (BUTTON_WIDTH + BUTTON_PADDING);
        int16_t by = GRID_Y_OFFSET + BUTTON_PADDING + row * (BUTTON_HEIGHT + BUTTON_PADDING);
        tft.drawRect(bx, by, BUTTON_WIDTH, BUTTON_HEIGHT, TFT_DARKGREY);
        char num[4];
        snprintf(num, sizeof(num), "%u", i + 1);
        tft.setTextColor(0x632C, TFT_BLACK); // dim grey number
        tft.drawString(num, bx + BUTTON_WIDTH / 2, by + BUTTON_HEIGHT / 2, 2);
    }
    tft.setTextColor(TFT_WHITE, TFT_BLACK);
    tft.drawString("VERIFY: touch a cell", SCREEN_WIDTH / 2, 9, 2);
    tft.setTextColor(TFT_SILVER, TFT_BLACK);
    tft.drawString("Tap = finish   Hold 5s = reset cal", SCREEN_WIDTH / 2, 226, 2);
}

void finishTouchCal() {
    // Auto-detect the axis assignment: on some CYD units the resistive
    // panel is rotated 90° vs the display (raw X is the screen's Y axis).
    // Fit both candidates against the known corner targets, keep the best.
    int16_t tx[4], ty[4];
    for (uint8_t i = 0; i < 4; i++) {
        tx[i] = TCAL_TARGETS[i][0];
        ty[i] = TCAL_TARGETS[i][1];
    }
    float errPlain = tcalAxisError(tcalRawX, tx) + tcalAxisError(tcalRawY, ty);
    float errSwapped = tcalAxisError(tcalRawY, tx) + tcalAxisError(tcalRawX, ty);
    bool swap = errSwapped < errPlain;
    float errBest = swap ? errSwapped : errPlain;
    Serial.printf("Touch cal fit: plain=%.0f swapped=%.0f -> swap=%d\n",
                  errPlain, errSwapped, swap);

    // Fit quality replaces the old absolute raw-range gate: a real 4-corner
    // set lands within a few px of the targets (err < ~300), while a tap on
    // the wrong corner makes the linear fit miss by tens of px (err > 2000).
    if (errBest > 1500.0f) {
        Serial.printf("Touch cal: poor fit (%.0f) - restarting\n", errBest);
        tft.fillScreen(TFT_BLACK);
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_RED, TFT_BLACK);
        tft.drawString("Calibration failed", SCREEN_WIDTH / 2, 104, 2);
        tft.setTextColor(TFT_SILVER, TFT_BLACK);
        tft.drawString("Touch each cross again", SCREEN_WIDTH / 2, 126, 2);
        tcalTarget = 0;
        tcalSamples = 0;
        tcalSumX = tcalSumY = 0;
        tcalReady = false;
        delay(1200);
        drawTouchCalPage();
        return;
    }

    // Raw endpoints at the screen edges, for the chosen axis assignment
    float x0, x1, y0, y1;
    if (!swap) {
        x0 = (tcalRawX[0] + tcalRawX[3]) / 2.0f; // left corners
        x1 = (tcalRawX[1] + tcalRawX[2]) / 2.0f; // right corners
        y0 = (tcalRawY[0] + tcalRawY[1]) / 2.0f; // top corners
        y1 = (tcalRawY[2] + tcalRawY[3]) / 2.0f; // bottom corners
    } else {
        x0 = (tcalRawY[0] + tcalRawY[3]) / 2.0f;
        x1 = (tcalRawY[1] + tcalRawY[2]) / 2.0f;
        y0 = (tcalRawX[0] + tcalRawX[1]) / 2.0f;
        y1 = (tcalRawX[2] + tcalRawX[3]) / 2.0f;
    }
    if (fabsf(x1 - x0) < 800 || fabsf(y1 - y0) < 800) {
        Serial.println("Touch cal: spread too small, restarting");
        tft.fillScreen(TFT_BLACK);
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_RED, TFT_BLACK);
        tft.drawString("Calibration failed", SCREEN_WIDTH / 2, 104, 2);
        tft.setTextColor(TFT_SILVER, TFT_BLACK);
        tft.drawString("Touch again more precisely", SCREEN_WIDTH / 2, 126, 2);
        tcalTarget = 0;
        tcalSamples = 0;
        tcalSumX = tcalSumY = 0;
        tcalReady = false;
        delay(1500);
        drawTouchCalPage();
        return;
    }
    calSwap = swap;
    calX0 = x0; calX1 = x1; calY0 = y0; calY1 = y1;
    saveTouchCal();
    Serial.printf("Touch cal saved (swap=%d): x %.0f..%.0f  y %.0f..%.0f\n",
                  calSwap, calX0, calX1, calY0, calY1);

    // Verification screen: the dot must follow the finger exactly
    tcalVerify = true;
    tcalVerifyArmed = false; // arm after the corner-tap finger lifts
    tcalHoldStart = 0;
    tcalLastVX = tcalLastVY = 0xFFFF;
    drawTouchVerifyPage();
}

void handleTouchCalTouch() {
    // VERIFY mode: show where every press lands + which cell it picks
    if (tcalVerify) {
        if (touchDown) {
            if (!tcalVerifyArmed) return; // entry corner-tap still down
            uint16_t x, y;
            mapTouchRaw(touchPoint, x, y);
            if (x != tcalLastVX || y != tcalLastVY) {
                if (tcalLastVX != 0xFFFF) {
                    tft.fillCircle(tcalLastVX, tcalLastVY, 4, TFT_BLACK);
                }
                tft.fillCircle(x, y, 4, TFT_CYAN);
                tcalLastVX = x;
                tcalLastVY = y;
            }
            // Highlight the cell the firmware believes is touched
            static int8_t lastCell = -1;
            int8_t cell = getTouchedButton(x, y);
            if (cell != lastCell) {
                if (lastCell >= 0) {
                    uint8_t pc = lastCell % GRID_COLS, pr = lastCell / GRID_COLS;
                    tft.drawRect(BUTTON_PADDING + pc * (BUTTON_WIDTH + BUTTON_PADDING),
                                 GRID_Y_OFFSET + BUTTON_PADDING + pr * (BUTTON_HEIGHT + BUTTON_PADDING),
                                 BUTTON_WIDTH, BUTTON_HEIGHT, TFT_DARKGREY);
                }
                if (cell >= 0) {
                    uint8_t cc = cell % GRID_COLS, cr = cell / GRID_COLS;
                    tft.drawRect(BUTTON_PADDING + cc * (BUTTON_WIDTH + BUTTON_PADDING),
                                 GRID_Y_OFFSET + BUTTON_PADDING + cr * (BUTTON_HEIGHT + BUTTON_PADDING),
                                 BUTTON_WIDTH, BUTTON_HEIGHT, TFT_CYAN);
                }
                lastCell = cell;
            }
            static unsigned long lastVerifyLog = 0;
            if (millis() - lastVerifyLog > 400) {
                Serial.printf("Verify raw=%d,%d -> screen=%u,%u cell=%d\n",
                              touchPoint.x, touchPoint.y, x, y, cell);
                lastVerifyLog = millis();
            }
            if (tcalHoldStart == 0) tcalHoldStart = millis();
            unsigned long held = millis() - tcalHoldStart;
            if (held > 5000) {
                // Hold 5s = wipe calibration and reboot with defaults
                tft.fillScreen(TFT_BLACK);
                tft.setTextDatum(MC_DATUM);
                tft.setTextColor(TFT_RED, TFT_BLACK);
                tft.drawString("Cal reset - rebooting", SCREEN_WIDTH / 2, 120, 2);
                resetTouchCal();
                delay(1200);
                ESP.restart();
            }
        } else {
            // Released: arm the screen, and a short deliberate tap now exits
            tcalVerifyArmed = true;
            if (tcalHoldStart > 0 && millis() - tcalHoldStart < 1000) {
                tcalVerify = false;
                tcalVerifyArmed = false;
                tcalHoldStart = 0;
                touchCalPageActive = false;
                showGridOrPage();
                drawStatusBar();
                Serial.println("Touch verify done");
            }
            tcalHoldStart = 0;
        }
        return;
    }

    if (touchDown) {
        if (!tcalReady) return; // ignore the press that opened the page
        TS_Point p = touchPoint;
        if (p.x >= 8000 || p.y >= 8000 || p.z == 0) return; // invalid frame
        // Only real finger frames are sampled. The stuck phantom reads
        // z<=640, drift spikes a few hundred counts more — neither may
        // enter a corner sample (this is what made calibration impossible).
        if (p.z < Z_MIN) return;
        if (tcalSamples >= TCAL_MAX_SAMPLES) return; // keep the first frames
        tcalSampX[tcalSamples] = p.x;
        tcalSampY[tcalSamples] = p.y;
        tcalSamples++;
        return;
    }
    // Finger released
    if (!tcalReady) {
        tcalReady = true; // opening finger lifted -> arm the sampler
        return;
    }
    if (tcalSamples < 3) { // stray noise tap
        tcalSamples = 0;
        return;
    }
    // MEDIAN, not mean: a couple of outlier frames cannot move the corner.
    int16_t ax = medianN(tcalSampX, tcalSamples);
    int16_t ay = medianN(tcalSampY, tcalSamples);
    // Plausibility gate: each corner must sit in the right QUADRANT of the
    // raw space. Bounds come from this unit's measurements (left edge reads
    // ~700-1000, right ~3400-3600, top ~1200, bottom ~3300), loose enough
    // to accept a real corner tap, tight enough to reject quadrant mixes.
    // No absolute per-corner gate: panels differ wildly (this unit's raw span
    // is far narrower than the old 700..3600 assumption, so the "top-right
    // must read x > 2700" rule rejected the real corner and made calibration
    // impossible). A wrong corner is caught by the fit-quality check in
    // finishTouchCal(), and the verify screen shows the result immediately.
    tcalRawX[tcalTarget] = ax;
    tcalRawY[tcalTarget] = ay;
    Serial.printf("Touch cal target %u: raw=%d,%d\n",
                  tcalTarget, tcalRawX[tcalTarget], tcalRawY[tcalTarget]);
    tcalTarget++;
    tcalSamples = 0;
    tcalSumX = tcalSumY = 0;
    if (tcalTarget < 4) {
        drawTouchCalPage();
        return;
    }
    finishTouchCal();
}

void handleTouch() {
    if (touchDown) {
        TS_Point p = touchPoint;

        // Map calibrated raw touch coordinates to the rotated landscape screen.
        uint16_t x, y;
        mapTouchRaw(p, x, y);

        // Settle the point across consecutive frames before acting on it;
        // phantom spikes disappear by the second frame, fingers stay.
        if (!ghostSettled) {
            if (ghostLastX >= 0 && abs(x - ghostLastX) <= 10 && abs(y - ghostLastY) <= 10) {
                ghostFrames++;
            } else {
                ghostFrames = 1;
            }
            ghostLastX = x;
            ghostLastY = y;
            if (ghostFrames < GHOST_FRAMES) {
                Serial.println("Touch frame dropped (ghost filter)");
                return;
            }
            ghostSettled = true;
        }

        static unsigned long lastTouchLog = 0;
        if (millis() - lastTouchLog > 500) {
            Serial.printf("Touch raw=%d,%d z=%d screen=%u,%u\n", p.x, p.y, p.z, x, y);
            lastTouchLog = millis();
        }

        // Short tap on the status bar opens the home page
        if (y < STATUS_BAR_HEIGHT && !homePageActive && !pomoPageActive &&
            millis() >= touchDebounceUntil) {
            touchDebounceUntil = millis() + 500;
            lastPressedButton = -1;
            openHomePage();
            return;
        }

        int8_t buttonIndex = getTouchedButton(x, y);

        // Right-edge swipe in progress: start right, move left, mostly horizontal
        if (gestureStartX >= 0 && !gestureFired && lastPressedButton >= 0 &&
            gestureStartX > 250 && (gestureStartX - (int)x) > 60 &&
            abs((int)y - gestureStartY) < 50) {
            gestureFired = true;
            pendingButton = -1;
            pomoPressCandidate = -1;
            setButtonState(lastPressedButton, 0);
            drawButton(lastPressedButton);
            Serial.println("Swipe back -> home page");
            openHomePage();
            return;
        }

        if (buttonIndex >= 0 && !touchContactFired &&
            buttonIndex != lastPressedButton &&
            millis() >= touchDebounceUntil) {
            lastPressedButton = buttonIndex;
            touchContactFired = true; // drift now can only cancel, never re-fire
            touchDebounceUntil = millis() + 280;

            Serial.printf("Press idx=%d \"%s\" at screen=%u,%u raw=%d,%d z=%d t=%lu\n",
                          buttonIndex, buttons[buttonIndex].label.c_str(),
                          x, y, p.x, p.y, p.z, (unsigned long)millis());

            // Pomodoro buttons: defer action until release (tap) or hold (open page)
            if (buttons[buttonIndex].hasWidget && buttons[buttonIndex].widgetType == "pomodoro") {
                pomoPressCandidate = buttonIndex;
                pomoPressStart = millis();
            } else {
                // Defer tap execution until release so a swipe can cancel it
                pendingButton = buttonIndex;
            }
            gestureStartX = x;
            gestureStartY = y;
            gestureFired = false;

            setButtonState(buttonIndex, 1);
            drawButton(buttonIndex);
            clickSound();
        }
    } else {
        // Finger released: run the pending tap unless a swipe already fired
        ghostSettled = false;
        ghostFrames = 0;
        ghostLastX = -1;
        ghostLastY = -1;
        if (pendingButton >= 0 && !gestureFired) {
            uint8_t idx = pendingButton;
            pendingButton = -1;
            executeButtonAction(idx);
        } else {
            pendingButton = -1;
        }
        gestureStartX = -1;
        gestureFired = false;
        lastPressedButton = -1;
        touchContactFired = false; // next touch may fire a button again
    }
}

int8_t getTouchedButton(uint16_t x, uint16_t y) {
    // 4px firing margin (v16: was 6px — with the z-filter the phantom can no
    // longer fire neighbours, so the margin only needs to absorb panel
    // scatter of the SAME press; 6px made edge presses miss entirely).
    const int16_t M = 4;
    for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
        if (cellToAnchor[i] != i) continue; // covered cell -> anchor owns it
        uint8_t col = i % GRID_COLS;
        uint8_t row = i / GRID_COLS;
        uint8_t colSpan = buttons[i].colSpan ? buttons[i].colSpan : 1;
        uint8_t rowSpan = buttons[i].rowSpan ? buttons[i].rowSpan : 1;
        if (col + colSpan > GRID_COLS) colSpan = (uint8_t)(GRID_COLS - col);
        if (row + rowSpan > GRID_ROWS) rowSpan = (uint8_t)(GRID_ROWS - row);
        if (colSpan < 1) colSpan = 1;
        if (rowSpan < 1) rowSpan = 1;

        int16_t btnW = BUTTON_WIDTH * colSpan + BUTTON_PADDING * (colSpan - 1);
        int16_t btnH = BUTTON_HEIGHT * rowSpan + BUTTON_PADDING * (rowSpan - 1);
        int16_t btnX = BUTTON_PADDING + col * (BUTTON_WIDTH + BUTTON_PADDING);
        int16_t btnY = GRID_Y_OFFSET + BUTTON_PADDING + row * (BUTTON_HEIGHT + BUTTON_PADDING);

        if (x >= btnX + M && x <= btnX + btnW - 1 - M &&
            y >= btnY + M && y <= btnY + btnH - 1 - M) {
            return i;
        }
    }
    return -1;
}

// ===== Execute Button Action =====
void executeButtonAction(uint8_t index) {
    if (index >= BUTTON_COUNT) return;

    Button& btn = buttons[index];

    if (!netUp() || !serverAvailable) {
        Serial.println("Cannot execute action - server not available");
        setButtonState(index, 4);
        drawButton(index);
        scheduleButtonReset(index, 600);
        return;
    }

    if (btn.actionType.length() == 0 && !btn.hasWidget) {
        Serial.println("No action configured for this button");
        scheduleButtonReset(index, 180);
        return;
    }

    if (btn.hasWidget) {
        if (btn.widgetType == "timer") {
            btn.timerRunning = !btn.timerRunning;
            btn.timerLastTick = millis();
            if (btn.timerRemaining <= 0) {
                btn.timerRemaining = (btn.timerDuration > 0) ? btn.timerDuration : 300;
            }
            btn.icon = btn.timerRunning ? "PAUSE" : "PLAY";
            char buf[16];
            snprintf(buf, sizeof(buf), "%02d:%02d", btn.timerRemaining / 60, btn.timerRemaining % 60);
            btn.label = String(buf);
            Serial.printf("Timer button %d toggled. Running=%d Remaining=%d\n", index, btn.timerRunning, btn.timerRemaining);
            setButtonState(index, 3);
            drawButton(index);
            scheduleButtonReset(index, 250);
            return;
        } else if (btn.widgetType == "stopwatch") {
            btn.timerRunning = !btn.timerRunning;
            btn.timerLastTick = millis();
            btn.icon = btn.timerRunning ? "PAUSE" : "PLAY";
            char buf[16];
            snprintf(buf, sizeof(buf), "%02d:%02d", btn.timerRemaining / 60, btn.timerRemaining % 60);
            btn.label = String(buf);
            setButtonState(index, 3);
            drawButton(index);
            scheduleButtonReset(index, 250);
            return;
        } else if (btn.widgetType == "pomodoro") {
            // Pomodoro taps are handled on release (tap = toggle/reset, hold = open page)
            pomoTapAction(index);
            return;
        }
    }

    if (btn.actionType == "switch_profile") {
        Serial.println("Switching profile via ESP32...");
        setButtonState(index, 2);
        drawButton(index);

        String url = String(SERVER_URL) + "/api/execute-action";
        DynamicJsonDocument doc(512);
        doc["actionType"] = "switch_profile";
        doc["actionData"] = btn.actionData; // Use the specific action data
        String jsonPayload;
        serializeJson(doc, jsonPayload);

        espHttpBegin(http, url);
        http.addHeader("Content-Type", "application/json");
        int httpCode = http.POST(jsonPayload);
        http.end();

        if (httpCode == 200) {
            Serial.println("Profile switched successfully! Syncing new profile...");
            setButtonState(index, 3);
            drawButton(index);
            syncProfile(true);
        } else {
            if (httpCode == 401) {
                Serial.println("API token rejected - set it in the NexusDeck-Setup portal");
            }
            setButtonState(index, 4);
            drawButton(index);
        }
        scheduleButtonReset(index, 600);
        return;
    }

    if (btn.hasWidget || btn.actionType == "widget" || btn.actionType == "custom" ||
        btn.actionType == "navigate") {
        Serial.println("Widget/Custom action triggered on ESP32");
        setButtonState(index, 3); // Success state
        drawButton(index);
        scheduleButtonReset(index, 500);
        return;
    }

    if (btn.actionType == "calendar") {
        Serial.println("Opening Google Calendar...");
        // The page itself is the feedback: never paint the grid button
        // (or its scheduled reset) over the open page.
        openCalendarPage();
        setButtonState(index, 0);
        return;
    }

    if (btn.actionType == "spotify") {
        Serial.println("Opening Spotify...");
        openSpotifyPage();
        setButtonState(index, 0);
        return;
    }

    if (btn.actionType == "music") {
        Serial.println("Opening music player...");
        openMusicPage();
        setButtonState(index, 0);
        return;
    }

    if (btn.actionType == "ws2812") {
        Serial.println("WS2812 LED command");
        String result = ledApplyAction(btn.actionData);
        Serial.print("WS2812 result: ");
        Serial.println(result);
        if (result == "queued") {
            setButtonState(index, 3);
        } else {
            setButtonState(index, 4);
        }
        drawButton(index);
        scheduleButtonReset(index, 300);
        return;
    }

    // Send action to server
    setButtonState(index, 2); // Running state
    drawButton(index);

    // Build request. actionData is the full action JSON (including every field).
    String url = String(SERVER_URL) + "/api/execute-action";

    DynamicJsonDocument doc(1536);
    doc["actionType"] = btn.actionType;
    doc["actionData"] = btn.actionData;

    String jsonPayload;
    serializeJson(doc, jsonPayload);
    Serial.print("Action payload: ");
    Serial.println(jsonPayload);

    http.setTimeout(20000);
    espHttpBegin(http, url);
    http.addHeader("Content-Type", "application/json");

    unsigned long postStarted = millis();
    int httpCode = http.POST(jsonPayload);
    String responseBody = http.getString();
    unsigned long postMs = millis() - postStarted;
    bool succeeded = (httpCode == 200);

    if (succeeded && responseBody.length() > 0) {
        DynamicJsonDocument resultDoc(512);
        if (!deserializeJson(resultDoc, responseBody) && resultDoc.containsKey("success")) {
            succeeded = resultDoc["success"] | false;
        }
    }

    if (succeeded) {
        Serial.printf("Action executed successfully (http=%lums)\n", postMs);
        setButtonState(index, 3); // Success state
    } else {
        Serial.printf("Action failed with code: %d (http=%lums)\n", httpCode, postMs);
        if (httpCode == 401) {
            Serial.println("API token rejected - set it in the NexusDeck-Setup portal");
        }
        Serial.print("Action response: ");
        Serial.println(responseBody);
        setButtonState(index, 4); // Error state
    }

    http.end();
    drawButton(index);
    scheduleButtonReset(index, 800);
}

// ===== Sync Profile from Server =====
// Clear one grid slot completely (used for empty/covered cells).
void clearButtonSlot(uint8_t index) {
    if (index >= BUTTON_COUNT) return;
    buttons[index].label = "";
    buttons[index].icon = "";
    buttons[index].color = TFT_DARK_BG;
    buttons[index].actionType = "";
    buttons[index].actionData = "{}";
    buttons[index].hasWidget = false;
    buttons[index].widgetType = "";
    buttons[index].colSpan = 1;
    buttons[index].rowSpan = 1;
    buttons[index].state = 0;
    buttons[index].timerRunning = false;
    buttons[index].timerRemaining = 0;
    buttons[index].timerDuration = 300;
    buttons[index].pomoPhase = 0;
    buttons[index].pomoDone = 0;
    buttons[index].pomoTask = "";
    buttons[index].pomoAlert = false;
}

// ===== Apply Profile Payload (shared by WiFi sync + SD load) =====
void applyProfilePayload(const String& payload) {
    DynamicJsonDocument doc(12288);
    DeserializationError error = deserializeJson(doc, payload);

    if (error) {
        Serial.print("Profile JSON parse failed: ");
        Serial.println(error.c_str());
    } else if (doc.containsKey("buttons")) {
        if (doc.containsKey("name")) {
            currentProfileName = doc["name"].as<String>();
        }
        if (!bgColorCustom) {
            const char* backgroundHex = "#1a1a2e";
            if (doc.containsKey("backgroundColor")) {
                backgroundHex = doc["backgroundColor"] | "#1a1a2e";
            } else if (doc.containsKey("background")) {
                backgroundHex = doc["background"] | "#1a1a2e";
            }
            deckBackgroundColor = parseColor(String(backgroundHex));
        }

        JsonArray buttonsArray = doc["buttons"];
        String profileSignature;
        profileSignature += String(deckBackgroundColor) + "|";

        for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
            if (i >= buttonsArray.size()) {
                clearButtonSlot(i);
                buttons[i].label = String(i + 1);
                continue;
            }

            JsonObject btnObj = buttonsArray[i];

            buttons[i].label = btnObj["label"] | "";
            buttons[i].icon = btnObj["icon"] | "";
            buttons[i].color = parseColor(btnObj["color"] | "#1a1a2e");
            int reqColSpan = btnObj["colSpan"] | 1;
            int reqRowSpan = btnObj["rowSpan"] | 1;
            if (reqColSpan < 1) reqColSpan = 1;
            if (reqColSpan > GRID_COLS) reqColSpan = GRID_COLS;
            if (reqRowSpan < 1) reqRowSpan = 1;
            if (reqRowSpan > GRID_ROWS) reqRowSpan = GRID_ROWS;
            buttons[i].colSpan = (uint8_t)reqColSpan;
            buttons[i].rowSpan = (uint8_t)reqRowSpan;
            buttons[i].hasWidget = false;
            buttons[i].widgetType = "";
            buttons[i].pomoTask = "";

            if (btnObj.containsKey("action") && btnObj["action"].is<JsonObject>()) {
                JsonObject actionObj = btnObj["action"].as<JsonObject>();
                buttons[i].actionType = actionObj["type"] | "";
                buttons[i].actionData = "";
                serializeJson(actionObj, buttons[i].actionData);
            } else {
                buttons[i].actionType = "";
                buttons[i].actionData = "{}";
            }

            if (btnObj.containsKey("widget") && btnObj["widget"].is<JsonObject>()) {
                buttons[i].hasWidget = true;
                buttons[i].widgetType = btnObj["widget"]["type"] | "";
                if (buttons[i].widgetType == "timer") {
                    if (!buttons[i].timerRunning) {
                        int colonIdx = buttons[i].label.indexOf(':');
                        if (colonIdx > 0) {
                            int m = buttons[i].label.substring(0, colonIdx).toInt();
                            int s = buttons[i].label.substring(colonIdx + 1).toInt();
                            buttons[i].timerDuration = (m * 60) + s;
                        }
                        if (buttons[i].timerDuration <= 0) {
                            buttons[i].timerDuration = 300;
                        }
                        buttons[i].timerRemaining = buttons[i].timerDuration;
                        char buf[16];
                        snprintf(buf, sizeof(buf), "%02d:%02d", buttons[i].timerRemaining / 60, buttons[i].timerRemaining % 60);
                        buttons[i].label = String(buf);
                        if (buttons[i].icon.length() == 0) {
                            buttons[i].icon = "PLAY";
                        }
                    }
                } else if (buttons[i].widgetType == "stopwatch") {
                    if (!buttons[i].timerRunning && buttons[i].timerRemaining == 0) {
                        buttons[i].label = "00:00";
                        if (buttons[i].icon.length() == 0) {
                            buttons[i].icon = "PLAY";
                        }
                    }
                } else if (buttons[i].widgetType == "pomodoro") {
                    int workMin = 25, shortMin = 5, longMin = 15, cyc = 4;
                    buttons[i].pomoTask = "";
                    if (!btnObj["widget"]["config"].isNull()) {
                        workMin = btnObj["widget"]["config"]["workMinutes"] | 25;
                        shortMin = btnObj["widget"]["config"]["shortBreakMinutes"] | 5;
                        longMin = btnObj["widget"]["config"]["longBreakMinutes"] | 15;
                        cyc = btnObj["widget"]["config"]["sessionsBeforeLong"] | 4;
                        buttons[i].pomoTask = btnObj["widget"]["config"]["task"] | "";
                        buttons[i].pomoTask.trim();
                    }
                    buttons[i].pomoWorkSec = workMin * 60;
                    buttons[i].pomoShortSec = shortMin * 60;
                    buttons[i].pomoLongSec = longMin * 60;
                    buttons[i].pomoCycle = (cyc > 0) ? cyc : 4;
                    if (!buttons[i].timerRunning) {
                        buttons[i].pomoPhase = 0;
                        buttons[i].pomoDone = 0;
                        buttons[i].timerRemaining = buttons[i].pomoWorkSec;
                        buttons[i].pomoAlert = false;
                        char buf[16];
                        snprintf(buf, sizeof(buf), "%02d:%02d", buttons[i].timerRemaining / 60, buttons[i].timerRemaining % 60);
                        buttons[i].label = String(buf);
                        if (buttons[i].icon.length() == 0) {
                            buttons[i].icon = "PLAY";
                        }
                    }
                }
            }

            profileSignature += buttons[i].label + "|" + buttons[i].icon + "|" +
                buttons[i].actionType + "|" + buttons[i].actionData + "|" +
                String(buttons[i].color) + "|" + buttons[i].widgetType + "|" +
                String(buttons[i].colSpan) + "x" + String(buttons[i].rowSpan) + ";";
        }

        // Resolve merged spans on the fixed grid: clamp to bounds, shrink
        // overlaps in row-major order, clear covered cells and remember the
        // owner anchor for every cell so drawing and touch are always safe
        // even for a stale or hand-edited profile.
        int8_t owner[BUTTON_COUNT];
        for (uint8_t i = 0; i < BUTTON_COUNT; i++) owner[i] = -1;
        for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
            if (owner[i] != -1) {
                cellToAnchor[i] = owner[i];
                clearButtonSlot(i);
                continue;
            }
            uint8_t row = i / GRID_COLS;
            uint8_t col = i % GRID_COLS;
            uint8_t cs = buttons[i].colSpan;
            uint8_t rs = buttons[i].rowSpan;
            if (cs < 1) cs = 1;
            if (rs < 1) rs = 1;
            if (cs > GRID_COLS - col) cs = (uint8_t)(GRID_COLS - col);
            if (rs > GRID_ROWS - row) rs = (uint8_t)(GRID_ROWS - row);
            while (cs > 1 || rs > 1) {
                bool overlaps = false;
                for (uint8_t r = row; r < row + rs && !overlaps; r++) {
                    for (uint8_t c = col; c < col + cs; c++) {
                        if (owner[r * GRID_COLS + c] != -1) {
                            overlaps = true;
                            break;
                        }
                    }
                }
                if (!overlaps) break;
                if (cs > 1) cs--;
                else rs--;
            }
            buttons[i].colSpan = cs;
            buttons[i].rowSpan = rs;
            for (uint8_t r = row; r < row + rs; r++) {
                for (uint8_t c = col; c < col + cs; c++) {
                    owner[r * GRID_COLS + c] = (int8_t)i;
                    cellToAnchor[r * GRID_COLS + c] = (int8_t)i;
                }
            }
        }

        static String lastProfileSignature;
        if (profileSignature != lastProfileSignature) {
            lastProfileSignature = profileSignature;
            showGridOrPage();
            Serial.println("Profile synced successfully");
        }
    }
}

// ===== Update check state (fed by ledSyncPresets from the server payload) =====
bool updateAvailable = false;
String updateLatestVersion = "";

static void parseUpdateNotice(const String& payload) {
    // Filtered ArduinoJson parse: only the top-level "update" object is
    // materialized, so the big presets list costs nothing here.
    StaticJsonDocument<192> filter;
    filter["update"]["available"] = true;
    filter["update"]["latest"] = true;
    DynamicJsonDocument doc(192);
    DeserializationError err = deserializeJson(
        doc, payload, DeserializationOption::Filter(filter));
    if (err) return;
    JsonObjectConst upd = doc["update"].as<JsonObjectConst>();
    if (upd.isNull()) return;
    bool available = upd["available"] | false;
    String latest = String(upd["latest"] | "");
    if (available != updateAvailable || latest != updateLatestVersion) {
        updateAvailable = available;
        updateLatestVersion = latest;
        if (available) {
            Serial.printf("Update available: NexusDeck %s (flash + installer from GitHub)\n",
                          updateLatestVersion.c_str());
        }
    }
}

// ===== WLED-style LED preset sync (cheap GET, once per sync cycle) =====
void ledSyncPresets() {
    if (!netUp()) return;
    // This payload also carries the master light state (color/effect/power
    // from the Studio Light panel). A 45 s throttle made panel changes look
    // broken ("solid color not working"): the new color only arrived after a
    // long wait. Ride the normal ~3 s sync instead; the GET is tiny and the
    // server caches the GitHub update probe.
    static unsigned long lastLedSync = 0;
    if (millis() - lastLedSync < 2500) return;
    lastLedSync = millis();
    DeckHttp presetsHttp;
    presetsHttp.setTimeout(1500);
    espHttpBegin(presetsHttp, String(SERVER_URL) + "/api/led-presets");
    int code = presetsHttp.GET();
    if (code == 200) {
        String payload = presetsHttp.getString();
        ledLoadPresetsJson(payload);
        if (payload.indexOf("\"update\"") >= 0) {
            parseUpdateNotice(payload);
        }
    } else if (code == 401) {
        Serial.println("LED presets sync: token rejected");
    }
    presetsHttp.end();
}

// ===== Transport selection (published by the companion in /api/health) =====
// The Studio toggle is the single control point: it writes "transport":"bt" or
// "wifi" into the health reply, the deck stores it and restarts into that pipe.
bool transportSwitchPending = false;
bool transportSwitchToBt = false;
bool transportSwitchBtOnly = false;

bool jsonBoolField(const String& body, const char* key) {
    String needle = String("\"") + key + "\"";
    int at = body.indexOf(needle);
    if (at < 0) return false;
    int colon = body.indexOf(':', at + (int)needle.length());
    if (colon < 0) return false;
    int i = colon + 1;
    while (i < (int)body.length() &&
           (body.charAt(i) == ' ' || body.charAt(i) == '\t')) i++;
    return body.substring(i, i + 4) == "true";
}

void applyTransportFromHealth(const String& body) {
    int at = body.indexOf("\"transport\"");
    if (at < 0) return;
    int colon = body.indexOf(':', at);
    int q1 = (colon >= 0) ? body.indexOf('"', colon + 1) : -1;
    int q2 = (q1 >= 0) ? body.indexOf('"', q1 + 1) : -1;
    if (q1 < 0 || q2 <= q1) return;

    String want = body.substring(q1 + 1, q2);
    bool wantBt = (want == "bt" || want == "bluetooth");
    bool wantBtOnly = wantBt && jsonBoolField(body, "bt_only");
    bool currentBt = prefGetBool("bt_mode", false);
    bool currentBtOnly = currentBt && prefGetBool("bt_only", false);
    if (wantBt == currentBt && (!wantBt || wantBtOnly == currentBtOnly)) return;

    // Do not reboot here. /api/get-profile still has to deliver the device
    // settings (new WiFi credentials / server URL) over the CURRENT link.
    // Rebooting immediately would lose them before they are applied.
    transportSwitchPending = true;
    transportSwitchToBt = wantBt;
    transportSwitchBtOnly = wantBtOnly;
    if (!wantBt) Serial.println("Transport switch to WiFi queued");
    else if (wantBtOnly) Serial.println("Transport switch to Bluetooth only (WiFi off) queued");
    else Serial.println("Transport switch to Bluetooth queued");
}

void commitTransportSwitch() {
    if (!transportSwitchPending) return;
    transportSwitchPending = false;
    prefPutBool("bt_mode", transportSwitchToBt);
    prefPutBool("bt_only", transportSwitchToBt && transportSwitchBtOnly);
    prefPutInt("boot_choice", transportSwitchToBt ? 2 : 1);
    if (!transportSwitchToBt) Serial.println("Transport switched to WiFi - restarting");
    else if (transportSwitchBtOnly)
        Serial.println("Transport switched to Bluetooth only (WiFi off) - restarting");
    else Serial.println("Transport switched to Bluetooth - restarting");
    delay(200);
    ESP.restart();
}

// ===== Deck device settings pushed over the sync channel =====
// The deck is the BLE peripheral, so nothing on the outside can call into it.
// Instead the values the Studio saves (WiFi credentials, server URL, brightness,
// background, one-shot commands) ride on the /api/get-profile reply as headers:
// the same authenticated request the deck already makes, so this works
// identically over WiFi and Bluetooth. deck_rev is persisted so a reboot never
// replays a command.
void applyDeckSettings(DeckHttp& client) {
    String revStr = client.header("X-Deck-Rev");
    if (revStr.length() == 0) return;
    int rev = revStr.toInt();
    int previousRev = prefGetInt("deck_rev", -1);

    String ssid = client.header("X-Deck-Wifi-SSID");
    String pass = client.header("X-Deck-Wifi-Pass");
    ssid.trim();
    if (ssid.length() > 0 &&
        (ssid != prefGetString("wifi_ssid") || pass != prefGetString("wifi_pass"))) {
        prefPutString("wifi_ssid", ssid);
        prefPutString("wifi_pass", pass);
        Serial.printf("Deck settings: WiFi \"%s\" saved\n", ssid.c_str());
        // On WiFi the new credentials only matter after a reconnect.
        if (wifiConnected && !btActive()) deckSettingsRestart = true;
    }

    String url = client.header("X-Deck-Server-URL");
    url.trim();
    if (url.startsWith("http") && url != serverIP) {
        saveIP(url);
        Serial.printf("Deck settings: server %s saved\n", url.c_str());
        if (!btActive()) deckSettingsRestart = true;
    }

    String token = client.header("X-Deck-API-Token");
    token.trim();
    if (token.length() > 0 && token != apiToken) {
        saveApiToken(token);
        Serial.println("Deck settings: API token updated");
    }

    if (client.header("X-Deck-Wifi-Reset") == "1") {
        prefPutString("wifi_ssid", "");
        prefPutString("wifi_pass", "");
        Serial.println("Deck settings: WiFi credentials forgotten");
    }

    String bright = client.header("X-Deck-Brightness");
    if (bright.length() > 0) {
        int pct = bright.toInt();
        if (pct < 10) pct = 10;
        if (pct > 100) pct = 100;
        uint8_t level = (uint8_t)(pct * 255 / 100);
        if (level != screenBrightness) {
            screenBrightness = level;
            prefPutInt("bright", pct);
            if (!backlightAlert) applyBacklight(true);
            Serial.printf("Deck settings: brightness %d%%\n", pct);
        }
    }

    String bg = client.header("X-Deck-BG-Color");
    bg.trim();
    bg.toLowerCase();
    bool bgValid = (bg.length() == 7 && bg.startsWith("#"));
    for (int i = 1; bgValid && i < 7; i++) {
        if (!isxdigit((unsigned char)bg.charAt(i))) bgValid = false;
    }
    String bgCustom = client.header("X-Deck-BG-Custom");
    if (bgCustom.length() > 0) {
        bool wantCustom = (bgCustom != "0");
        if (wantCustom != bgColorCustom) {
            bgColorCustom = wantCustom;
            prefPutBool("bg_custom", wantCustom);
            Serial.printf("Deck settings: background %s\n",
                          wantCustom ? "pinned" : "follows profile");
        }
    }
    if (bgValid && bg != bgColorHex) {
        prefPutString("bg_color", bg);
        bgColorHex = bg;
        deckBackgroundColor = parseColor(bgColorHex);
        Serial.printf("Deck settings: background %s\n", bg.c_str());
        if (!anyOverlayActive()) {
            drawDeckBackground();
            drawAllButtons();
            drawStatusBar();
        }
    }

    String command = client.header("X-Deck-Command");
    command.trim();
    bool freshRevision = (rev != previousRev);

    appliedDeckRev = rev;
    prefPutInt("deck_rev", rev);

    if (freshRevision && command == "reboot") {
        Serial.println("Deck settings: reboot requested - restarting");
        delay(300);
        ESP.restart();
    }
    if (freshRevision && command == "calibrate_touch") {
        Serial.println("Deck settings: touch calibration requested");
        openTouchCalPage();
    }
}

// ===== Companion rescue: WiFi selected but the saved server address is dead =====
// A deck that moved to another network still has the old server IP in NVS. Its
// WiFi is up, nothing answers at that address, and the old behaviour was to
// open the blocking setup portal - which also stops the main loop, so the
// Studio could not fix anything. NaxusKey advertises on every boot, so ask the
// companion over Bluetooth instead: it publishes the address it is reachable
// at, and only an address on the deck's own subnet is adopted (a VPN / WSL
// adapter guess must never replace a working URL).
static String jsonStringField(const String& body, const char* key) {
    String needle = String("\"") + key + "\"";
    int at = body.indexOf(needle);
    if (at < 0) return String("");
    int colon = body.indexOf(':', at + needle.length());
    if (colon < 0) return String("");
    int q1 = body.indexOf('"', colon + 1);
    if (q1 < 0) return String("");
    int q2 = body.indexOf('"', q1 + 1);
    if (q2 <= q1) return String("");
    return body.substring(q1 + 1, q2);
}

static bool sameSubnetAsDeck(const String& url) {
    if (!wifiConnected || WiFi.status() != WL_CONNECTED) return false;
    if (!url.startsWith("http://")) return false;
    int start = 7;
    int end = url.indexOf(':', start);
    if (end < 0) end = url.indexOf('/', start);
    if (end < 0) end = (int)url.length();
    String host = url.substring(start, end);
    IPAddress ip;
    if (host.length() == 0 || !ip.fromString(host)) return false;
    IPAddress local = WiFi.localIP();
    return ip[0] == local[0] && ip[1] == local[1] && ip[2] == local[2];
}

// Returns true when the companion answered over Bluetooth (the BLE peer speaks
// the deck API, so it is the companion and not a stray scanner).
bool btlinkRecover() {
    DeckHttp probe;
    probe.useBluetoothOnly();
    espHttpBegin(probe, String(SERVER_URL) + "/api/health");
    probe.setTimeout(2500);
    int code = probe.GET();
    if (code != 200) {
        probe.end();
        return false;
    }
    String body = probe.getString();
    probe.end();

    String url = jsonStringField(body, "server_url");
    if (url.length() > 0 && url != SERVER_URL && sameSubnetAsDeck(url)) {
        saveIP(url);
        Serial.printf("Server address adopted from the companion: %s\n", url.c_str());
        syncFailCount = 0;
        return true;
    }
    if (!btFallback) {
        btFallback = true;
        Serial.println("WiFi server unreachable - staying on the Bluetooth link");
    }
    return true;
}

// Ask the companion (over Bluetooth) which LAN address the deck should use and
// adopt it when it is on the deck's own subnet. The address saved on the deck
// can point at an old network - or at a VPN adapter the deck can never reach -
// and the companion is the only side that knows the real LAN address.
bool adoptLanServerUrl() {
    if (!btlink::connected()) return false;
    DeckHttp probe;
    probe.useBluetoothOnly();
    espHttpBegin(probe, String(SERVER_URL) + "/api/health");
    probe.setTimeout(4000);
    if (probe.GET() != 200) {
        probe.end();
        return false;
    }
    String body = probe.getString();
    probe.end();
    String url = jsonStringField(body, "server_url");
    url.trim();
    if (url.length() == 0 || url == SERVER_URL) return false;
    if (!sameSubnetAsDeck(url)) {
        Serial.printf("Companion URL %s is on another subnet - ignored\n", url.c_str());
        return false;
    }
    saveIP(url);
    Serial.printf("LAN server adopted from the companion: %s\n", url.c_str());
    return true;
}

// Bluetooth is the selected transport, so WiFi is only a backup: keep its link
// state fresh and rejoin the saved network when the AP comes back. Without this
// a deck in Bluetooth mode looks offline during the seconds the companion is
// away, even though the LAN server is reachable.
void serviceBackupWifi() {
    static unsigned long lastCheck = 0;
    static unsigned long lastRetry = 0;
    if (!btActive() || btOnly) return;
    unsigned long now = millis();
    if (now - lastCheck < 2000UL) return;
    lastCheck = now;

    bool up = (WiFi.status() == WL_CONNECTED);
    // Status changes are the only way to see why a backup link stays down
    // (wrong password, 5 GHz-only AP, SSID typo) without a laptop attached.
    static int lastStatus = -1;
    int st = (int)WiFi.status();
    if (st != lastStatus) {
        lastStatus = st;
        Serial.printf("WiFi backup status=%d%s\n", st,
                      up ? "" : " (not connected)");
    }
    if (up != wifiConnected) {
        wifiConnected = up;
        if (up) {
            Serial.printf("WiFi backup up: %s\n", WiFi.localIP().toString().c_str());
            adoptLanServerUrl();
        } else {
            Serial.println("WiFi backup down (Bluetooth keeps the deck online)");
        }
        if (!anyOverlayActive()) drawStatusBar();
    }
    if (up || now - lastRetry < 60000UL) return;
    String ssid = prefGetString("wifi_ssid");
    if (ssid.length() == 0) return;
    lastRetry = now;
    WiFi.mode(WIFI_STA);
    WiFi.begin(ssid.c_str(), prefGetString("wifi_pass").c_str());
    Serial.printf("WiFi backup: rejoining \"%s\"\n", ssid.c_str());
}

void syncProfile(bool forceProfile) {
    if (!netUp()) return;

    // A deck that fell back to Bluetooth keeps checking whether its WiFi link
    // works again, and returns to WiFi as soon as the server answers there.
    static unsigned long lastWifiProbe = 0;
    if (btFallback && !btMode && wifiConnected &&
        millis() - lastWifiProbe > 60000UL) {
        lastWifiProbe = millis();
        DeckHttp wifiProbe;
        wifiProbe.useWifiOnly();
        espHttpBegin(wifiProbe, String(SERVER_URL) + "/api/health");
        wifiProbe.setTimeout(1500);
        if (wifiProbe.GET() == 200) {
            btFallback = false;
            Serial.println("WiFi link recovered - leaving Bluetooth fallback");
        }
        wifiProbe.end();
    }

    unsigned long syncStarted = millis();
    String url = String(SERVER_URL) + "/api/health";

    http.setTimeout(1500);
    espHttpBegin(http, url);
    // Tell the server which device-settings revision is already running, so
    // the Studio can show "applied" instead of "pending".
    http.addHeader("X-Deck-Settings-Rev", String(appliedDeckRev));
    // And whether the LAN fallback link is usable right now (Bluetooth is the
    // primary pipe), so the Studio can show it next to the transport.
    http.addHeader("X-Deck-Wifi-Backup", wifiConnected ? WiFi.localIP().toString() : String("0"));
    int httpCode = http.GET();

    if (httpCode == 401) {
        Serial.println("API token rejected - set it in the NexusDeck-Setup portal");
        serverAvailable = false;
        http.end();
        return;
    }

    if (httpCode == 200) {
        serverAvailable = true;
        syncFailCount = 0;

        String healthBody = http.getString();

        // The companion publishes the selected transport here, so the user can
        // switch WiFi <-> Bluetooth from the Studio without touching the deck.
        applyTransportFromHealth(healthBody);

        // Extract the profile hash published by /api/health. When it matches
        // what we already applied, skip the ~1.7 KB get-profile transfer: on
        // Bluetooth that transfer blocks the touch loop for several hundred
        // milliseconds, and the profile has not changed anyway.
        String healthHash = "";
        int hashAt = healthBody.indexOf("\"profile_hash\"");
        if (hashAt >= 0) {
            int colon = healthBody.indexOf(':', hashAt);
            int q1 = (colon >= 0) ? healthBody.indexOf('"', colon + 1) : -1;
            int q2 = (q1 >= 0) ? healthBody.indexOf('"', q1 + 1) : -1;
            if (q1 >= 0 && q2 > q1) healthHash = healthBody.substring(q1 + 1, q2);
        }

        // Get profile data (skipped on periodic sync when unchanged)
        http.end();
        bool profileUnchanged = !forceProfile && !transportSwitchPending &&
                                healthHash.length() > 0 &&
                                healthHash == appliedProfileHash;
        bool restartForNetwork = false;
        if (profileUnchanged) {
            Serial.println("Profile unchanged - skipped get-profile");
        } else {
            espHttpBegin(http, String(SERVER_URL) + "/api/get-profile");
            http.setTimeout(3000);
            httpCode = http.GET();

            if (httpCode == 200) {
                String newServerIP = http.header("X-Server-IP");
                // Only the WiFi transport uses that address; on Bluetooth the
                // companion answers the request itself and a restart would just
                // drop the link.
                if (!btActive() && newServerIP.length() > 0 && newServerIP != serverIP) {
                    Serial.println("Server IP changed! Updating...");
                    saveIP("http://" + newServerIP + ":8765");
                    restartForNetwork = true;
                }
                String payload = http.getString();

                applyProfilePayload(payload);
                sdSaveProfile(currentProfileName, payload);
                // Device-only setup (WiFi credentials, server URL, brightness,
                // background, reboot/calibration command) rides on this reply.
                applyDeckSettings(http);
                String respHash = http.header("X-Profile-Hash");
                appliedProfileHash = (respHash.length() > 0) ? respHash : healthHash;
            }
            http.end();
        }
        if (!transportSwitchPending && (restartForNetwork || deckSettingsRestart)) {
            Serial.println("Restarting to apply the new network settings");
            delay(250);
            ESP.restart();
        }
    } else {
        serverAvailable = false;
        if (++syncFailCount >= 5) {
            syncFailCount = 0;
            if (btActive()) {
                // Bluetooth is the selected transport: no captive portal, the
                // companion will reconnect (WiFi is still the fallback link).
                Serial.println("Companion unreachable over Bluetooth");
            } else if (btlink::connected()) {
                // Somebody is attached to NaxusKey, most likely the companion:
                // let it answer instead of blocking on the setup portal. A
                // silent peer is ignored and WiFi keeps being retried.
                if (!btlinkRecover()) {
                    Serial.println("Bluetooth peer did not answer - retrying WiFi");
                }
            } else {
                Serial.println("Server unreachable, opening setup portal...");
                openSetupPortal();
            }
        }
        http.end();
    }

    // Refresh the WLED-style preset list so ws2812 preset buttons work.
    // Over Bluetooth the list is pulled far less often: it only changes when
    // the user edits presets, and every pull blocks touch input.
    static unsigned long lastPresetSync = 0;
    if (serverAvailable && !transportSwitchPending &&
        (!btActive() || millis() - lastPresetSync > (unsigned long)PRESET_SYNC_INTERVAL_BT)) {
        lastPresetSync = millis();
        ledSyncPresets();
    }
    // How long the loop was blocked: over Bluetooth this is the window where
    // touch input is blind, so keep it small.
    if (btActive()) {
        Serial.printf("sync blocked loop for %lums (heap %u)\n",
                      millis() - syncStarted, (unsigned)ESP.getFreeHeap());
    }
    if (!anyOverlayActive()) {
        drawStatusBar();
    }
    // Apply a WiFi <-> Bluetooth switch only after the device settings above
    // had a chance to arrive over the current link.
    commitTransportSwitch();
}

// ===== Update Live Widgets =====
void updateWidgets() {
    bool needsRedraw = false;

    // CPU/RAM in the status bar does not need 5 s freshness, and every extra
    // request is a window where touch input is blind. Poll far less often over
    // Bluetooth, and never while a finger is on the panel or just lifted.
    const unsigned long statsEvery = btActive() ? 30000UL : 5000UL;
    if (netUp() && !btSettling() && !touchDown && millis() - lastTouchActivity > 800 &&
        millis() - lastStatsFetch >= statsEvery) {
        updateSystemStats();
        lastStatsFetch = millis();
    }
    updateDHT();

    for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
        if (buttons[i].hasWidget) {
            if (buttons[i].widgetType == "timer") {
                if (buttons[i].timerRunning) {
                    if (millis() - buttons[i].timerLastTick >= 1000) {
                        buttons[i].timerLastTick = millis();
                        if (buttons[i].timerRemaining > 0) {
                            buttons[i].timerRemaining--;
                        } else {
                            buttons[i].timerRunning = false;
                            buttons[i].icon = "PLAY";
                        }
                        char buf[16];
                        snprintf(buf, sizeof(buf), "%02d:%02d", buttons[i].timerRemaining / 60, buttons[i].timerRemaining % 60);
                        buttons[i].label = String(buf);
                        needsRedraw = true;
                    }
                }
            } else if (buttons[i].widgetType == "stopwatch") {
                if (buttons[i].timerRunning) {
                    if (millis() - buttons[i].timerLastTick >= 1000) {
                        buttons[i].timerLastTick = millis();
                        buttons[i].timerRemaining++;
                        char buf[16];
                        snprintf(buf, sizeof(buf), "%02d:%02d", buttons[i].timerRemaining / 60, buttons[i].timerRemaining % 60);
                        buttons[i].label = String(buf);
                        needsRedraw = true;
                    }
                }
            } else if (buttons[i].widgetType == "pomodoro") {
                tickPomo(buttons[i], true, i, needsRedraw);
            } else if (buttons[i].widgetType == "clock") {
                unsigned long secs = (millis() / 1000) % 86400;
                int h = (secs / 3600) % 24;
                int m = (secs % 3600) / 60;
                int s = secs % 60;
                char buf[16];
                snprintf(buf, sizeof(buf), "%02d:%02d:%02d", h, m, s);
                buttons[i].label = String(buf);
                needsRedraw = true;
            } else if (buttons[i].widgetType == "uptime") {
                // Update uptime
                unsigned long uptime = millis() / 1000;
                buttons[i].label = String(uptime / 3600) + "h " + String((uptime % 3600) / 60) + "m";
                needsRedraw = true;
            } else if (buttons[i].widgetType == "cpu") {
                buttons[i].label = "CPU " + String(cpuPercent) + "%";
                needsRedraw = true;
            } else if (buttons[i].widgetType == "ram") {
                buttons[i].label = "RAM " + String(ramPercent) + "%";
                needsRedraw = true;
            }
        }
    }

    if (homePomo.timerRunning || homePomo.pomoAlert) {
        tickPomo(homePomo, false, 0, needsRedraw);
    }

    if (needsRedraw && !anyOverlayActive()) {
        for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
            if (buttons[i].hasWidget) drawButton(i);
        }
        drawStatusBar();
    }
}

void updateSystemStats() {
    DeckHttp statsHttp;
    espHttpBegin(statsHttp, String(SERVER_URL) + "/api/system-stats");
    int httpCode = statsHttp.GET();

    if (httpCode == 200) {
        StaticJsonDocument<512> statsDoc;
        DeserializationError error = deserializeJson(statsDoc, statsHttp.getString());
        if (!error) {
            cpuPercent = statsDoc["cpu"] | cpuPercent;
            ramPercent = statsDoc["ram"] | ramPercent;
        }
    }

    statsHttp.end();
}

// ===== Backlight Alert (phase-end notification) =====
// ===== Buzzer (non-blocking tone sequences over LEDC PWM) =====
struct ToneStep {
    int freq; // 0 = silence
    int ms;
};
static const ToneStep SEQ_CLICK[] = {{2500, 30}, {0, 0}};
static const ToneStep SEQ_ALARM_PHASE[] = {{880, 150}, {0, 100}, {880, 150}, {0, 100}, {880, 300}, {0, 0}};
static const ToneStep SEQ_ALARM_TIMER[] = {{1200, 120}, {0, 80}, {1200, 120}, {0, 80}, {1200, 120}, {0, 80}, {1200, 400}, {0, 0}};
static const ToneStep SEQ_ERROR[] = {{300, 200}, {0, 0}};

struct TonePlayer {
    const ToneStep* seq = nullptr;
    uint8_t pos = 0;
    unsigned long until = 0;
    bool sounding = false;
};
TonePlayer tonePlayer;

void toneOn(int freq) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcAttach(SPEAKER_PIN, freq, 8);
    ledcWriteTone(SPEAKER_PIN, freq);
#else
    ledcSetup(SPEAKER_CHANNEL, freq, 8);
    ledcAttachPin(SPEAKER_PIN, SPEAKER_CHANNEL);
    ledcWriteTone(SPEAKER_CHANNEL, freq);
#endif
}

void toneOff() {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcWriteTone(SPEAKER_PIN, 0);
    ledcDetach(SPEAKER_PIN);
#else
    ledcWriteTone(SPEAKER_CHANNEL, 0);
    ledcDetachPin(SPEAKER_PIN);
#endif
}

void playSeq(const ToneStep* seq) {
    tonePlayer.seq = seq;
    tonePlayer.pos = 0;
    tonePlayer.until = 0;
    tonePlayer.sounding = false;
}

void pumpBuzzer() {
    if (!tonePlayer.seq) return;
    unsigned long now = millis();
    if (tonePlayer.until != 0 && (long)(now - tonePlayer.until) < 0) return;
    if (tonePlayer.sounding) {
        toneOff();
        tonePlayer.sounding = false;
    }
    ToneStep step = tonePlayer.seq[tonePlayer.pos];
    if (step.ms <= 0) {
        tonePlayer.seq = nullptr;
        tonePlayer.until = 0;
        return;
    }
    if (step.freq > 0) {
        toneOn(step.freq);
        tonePlayer.sounding = true;
    }
    tonePlayer.until = now + step.ms;
    tonePlayer.pos++;
}

void clickSound() {
    if (ENABLE_CLICK) playSeq(SEQ_CLICK);
}

// ===== DHT22 comfort sensor: real room temp/humidity =====
void updateDHT() {
#if ENABLE_DHT
    if (millis() - lastDhtRead < 30000) return;
    lastDhtRead = millis();
    float temp = dht.readTemperature();
    float hum = dht.readHumidity();
    if (!isnan(temp) && !isnan(hum)) {
        dhtTempC = temp;
        dhtHumidity = hum;
        dhtOk = true;
        homeTemp = String((int)(temp >= 0 ? temp + 0.5f : temp - 0.5f)) + "C";
        Serial.printf("Room: %.1fC %.0f%%\n", temp, hum);
    } else if (!dhtOk) {
        Serial.println("DHT not detected (optional)");
    }
#endif
}

// ===== PIR presence: wake on motion, sleep the screen when idle =====
bool pirSeenMotion = false;

void updatePresence() {
    if (digitalRead(PIR_PIN) == HIGH) pirSeenMotion = true;
    bool motion = (digitalRead(PIR_PIN) == HIGH) || touchDown;
    if (motion) {
        lastMotionAt = millis();
        if (!screenAwake) {
            screenAwake = true;
            applyBacklight(true);
            Serial.println("Presence: wake");
        }
    } else if (screenAwake && !backlightAlert && pirSeenMotion &&
               millis() - lastMotionAt > (unsigned long)PIR_IDLE_SEC * 1000UL) {
        screenAwake = false;
        applyBacklight(false);
        Serial.println("Presence: sleep");
    }
}

// ===== SD card (profiles backup/offline + MP3 library) =====
bool sdReady = false;

String sdSafeName(const String& name) {
    String safe;
    for (unsigned int i = 0; i < name.length() && safe.length() < 48; i++) {
        char c = name.charAt(i);
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_') {
            safe += c;
        }
    }
    if (safe.length() == 0) safe = "profile";
    return safe;
}

bool setupSD() {
    // SD slot shares the touch SPI bus on this unit and cannot coexist
    // with it: music now streams from the companion over WiFi instead.
    // (Kept as a stub so callers stay untouched.)
    sdReady = false;
    Serial.println("SD: disabled (music streams from server)");
    return false;
}

void sdSaveProfile(const String& name, const String& payload) {
    (void)name;
    (void)payload;
    // Disabled: SD shares the touch bus on this unit (see setupSD).
}

bool sdLoadProfile(const String& name) {
    (void)name;
    return false;
}

bool sdLoadLastProfile() {
    return false;
}

void alarmSound(uint8_t kind) {
    if (kind == 1) playSeq(SEQ_ALARM_TIMER);
    else playSeq(SEQ_ALARM_PHASE);
}

void applyBacklight(bool on) {
    analogWrite(TFT_BACKLIGHT, on ? screenBrightness : 0);
}

void triggerBacklightAlert(unsigned long durationMs) {
    backlightAlert = true;
    backlightAlertUntil = millis() + durationMs;
    backlightLastToggle = 0;
    backlightLevel = true;
    applyBacklight(true);
}

void updateBacklight() {
    if (!backlightAlert) return;
    if ((long)(millis() - backlightAlertUntil) >= 0) {
        backlightAlert = false;
        applyBacklight(true);
        backlightLevel = true;
        return;
    }
    if (millis() - backlightLastToggle >= 250) {
        backlightLastToggle = millis();
        backlightLevel = !backlightLevel;
        applyBacklight(backlightLevel);
    }
}

// ===== Pomodoro Helpers =====
int pomoPhaseDuration(Button& btn) {
    int dur = (btn.pomoPhase == 0) ? btn.pomoWorkSec : (btn.pomoPhase == 1 ? btn.pomoShortSec : btn.pomoLongSec);
    return (dur > 0) ? dur : 300;
}

const char* pomoPhaseName(Button& btn) {
    return (btn.pomoPhase == 0) ? "FOCUS" : (btn.pomoPhase == 1 ? "SHORT BREAK" : "LONG BREAK");
}

uint16_t pomoPhaseColor(Button& btn) {
    return (btn.pomoPhase == 0) ? TFT_ORANGE : (btn.pomoPhase == 1 ? TFT_GREEN : TFT_CYAN);
}

void tickPomo(Button& btn, bool gridFeedback, uint8_t idx, bool& needsRedraw) {
    if (btn.pomoAlert && (long)(millis() - btn.pomoAlertUntil) >= 0) {
        btn.pomoAlert = false;
        btn.icon = btn.timerRunning ? "PAUSE" : "PLAY";
        needsRedraw = true;
        pomoPageDirty = true;
    }
    if (btn.timerRunning && millis() - btn.timerLastTick >= 1000) {
        btn.timerLastTick = millis();
        if (btn.timerRemaining > 0) {
            btn.timerRemaining--;
        }
        if (btn.timerRemaining <= 0) {
            if (btn.pomoPhase == 0) {
                btn.pomoDone++;
                uint8_t cycle = btn.pomoCycle > 0 ? btn.pomoCycle : 4;
                btn.pomoPhase = (btn.pomoDone % cycle == 0) ? 2 : 1;
                Serial.printf("Pomodoro session %d finished!\n", btn.pomoDone);
            } else {
                btn.pomoPhase = 0;
                Serial.println("Pomodoro break finished!");
            }
            int dur = btn.pomoPhase == 0 ? btn.pomoWorkSec : (btn.pomoPhase == 1 ? btn.pomoShortSec : btn.pomoLongSec);
            if (dur <= 0) dur = 300;
            btn.timerRemaining = dur;
            btn.pomoAlert = true;
            btn.pomoAlertUntil = millis() + 6000;
            triggerBacklightAlert(6000);
            alarmSound(btn.widgetType == "timer" ? 1 : 0);
            pomoPageDirty = true;
            if (gridFeedback) {
                setButtonState(idx, 3);
                scheduleButtonReset(idx, 800);
            }
        }
        char buf[16];
        snprintf(buf, sizeof(buf), "%02d:%02d", btn.timerRemaining / 60, btn.timerRemaining % 60);
        btn.label = String(buf);
        needsRedraw = true;
    }
    if (btn.pomoAlert) {
        btn.icon = ((millis() / 500) % 2 == 0) ? "DONE" : "PLAY";
        needsRedraw = true;
    }
}

Button& pomoButtonByIndex(int index) {
    if (index == 255) return homePomo;
    return buttons[index];
}

Button& pomoViewButton() {
    return pomoButtonByIndex(pomoPageIndex);
}

void pomoToggleRunBtn(Button& btn) {
    btn.timerRunning = !btn.timerRunning;
    btn.timerLastTick = millis();
    if (btn.timerRemaining <= 0) {
        btn.timerRemaining = pomoPhaseDuration(btn);
    }
    btn.icon = btn.timerRunning ? "PAUSE" : "PLAY";
    pomoPageDirty = true;
    homePageDirty = true;
}

void pomoResetBtn(Button& btn) {
    btn.timerRunning = false;
    btn.pomoPhase = 0;
    btn.pomoDone = 0;
    btn.timerRemaining = (btn.pomoWorkSec > 0) ? btn.pomoWorkSec : 1500;
    btn.pomoAlert = false;
    btn.icon = "PLAY";
    pomoPageDirty = true;
    homePageDirty = true;
}

void pomoToggleRun(uint8_t index) {
    if (index != 255 && index >= BUTTON_COUNT) return;
    pomoToggleRunBtn(pomoButtonByIndex(index));
}

void pomoResetSession(uint8_t index) {
    if (index != 255 && index >= BUTTON_COUNT) return;
    pomoResetBtn(pomoButtonByIndex(index));
}

void pomoTapAction(uint8_t index) {
    if (index >= BUTTON_COUNT) return;
    Button& btn = buttons[index];
    // Double tap (release within 600ms) = reset session, single tap = start/pause
    unsigned long now = millis();
    if (now - btn.pomoLastTap < 600) {
        btn.pomoLastTap = 0;
        pomoResetSession(index);
        Serial.printf("Pomodoro button %d reset\n", index);
    } else {
        btn.pomoLastTap = now;
        pomoToggleRun(index);
        Serial.printf("Pomodoro button %d toggled. Running=%d Phase=%d Remaining=%d\n", index, btn.timerRunning, btn.pomoPhase, btn.timerRemaining);
    }
    char buf[16];
    snprintf(buf, sizeof(buf), "%02d:%02d", btn.timerRemaining / 60, btn.timerRemaining % 60);
    btn.label = String(buf);
    setButtonState(index, 3);
    if (!anyOverlayActive()) {
        drawButton(index);
    }
    scheduleButtonReset(index, 250);
}

// ===== Pomodoro Dedicated Page =====
bool anyOverlayActive() {
    return pomoPageActive || homePageActive || calPageActive || musicPageActive || spotPageActive || touchCalPageActive;
}

void openPomoPage(uint8_t index) {
    if (index != 255 && index >= BUTTON_COUNT) return;
    pomoPageIndex = index;
    pomoPageActive = true;
    pomoPageLastSecond = -1;
    pomoPageDirty = true;
    ignoreTouchUntil = millis() + 250;
    Serial.printf("Pomodoro page opened for button %d\n", index);
    drawPomoPage();
}

void closePomoPage() {
    pomoPageActive = false;
    pomoPageIndex = -1;
    if (pomoReturnHome) {
        pomoReturnHome = false;
        drawHomePage();
    } else {
        showGridOrPage();
        drawStatusBar();
    }
    Serial.println("Pomodoro page closed");
}

// ===== Google Calendar events page =====
void drawCalDetail(uint8_t index) {
    CalEvent& ev = calEvents[index];
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("EVENT", SCREEN_WIDTH / 2, 12, 2);
    tft.drawFastHLine(10, 28, SCREEN_WIDTH - 20, TFT_DARKGREY);

    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString(truncateText(ev.summary, 24), SCREEN_WIDTH / 2, 42, 2);
    String range = ev.when;
    if (ev.end.length() > 0) range += " - " + ev.end;
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString(truncateText(range, 26), SCREEN_WIDTH / 2, 62, 2);
    int y = 82;
    if (ev.location.length() > 0) {
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString(truncateText(String("LOC: ") + ev.location, 34), SCREEN_WIDTH / 2, y, 1);
        y += 16;
    }
    // Greedy word-wrap of the description into at most 6 lines
    String rest = ev.desc;
    rest.replace("\n", " ");
    rest.replace("\r", " ");
    for (uint8_t line = 0; line < 6 && rest.length() > 0; line++) {
        String chunk = rest;
        if (chunk.length() > 34) {
            int cut = 34;
            while (cut > 20 && chunk.charAt(cut) != ' ') cut--;
            if (chunk.charAt(cut) != ' ') cut = 34;
            chunk = rest.substring(0, cut);
            rest = rest.substring(cut);
            rest.trim();
        } else {
            rest = "";
        }
        tft.setTextColor(TFT_WHITE, deckBackgroundColor);
        tft.drawString(chunk, SCREEN_WIDTH / 2, y, 1);
        y += 15;
    }
    tft.setTextColor(TFT_DARKGREY, deckBackgroundColor);
    tft.drawString("tap: back", SCREEN_WIDTH / 2, 228, 1);
}

void drawCalendarPage() {
    if (calDetail >= 0 && calDetail < calCount) {
        drawCalDetail((uint8_t)calDetail);
        return;
    }
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("CALENDAR", SCREEN_WIDTH / 2, 12, 2);
    tft.drawFastHLine(10, 28, SCREEN_WIDTH - 20, TFT_DARKGREY);

    if (calError.length() > 0) {
        tft.setTextColor(TFT_YELLOW, deckBackgroundColor);
        tft.drawString(truncateText(calError, 26), SCREEN_WIDTH / 2, 60, 2);
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString("Connect in Studio > System", SCREEN_WIDTH / 2, 84, 1);
        tft.drawString("tap to close", SCREEN_WIDTH / 2, 220, 1);
        return;
    }
    if (calCount == 0) {
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString("No upcoming events", SCREEN_WIDTH / 2, 60, 2);
        tft.drawString("tap to close", SCREEN_WIDTH / 2, 220, 1);
        return;
    }
    uint8_t shown = calCount > 7 ? 7 : calCount;
    for (uint8_t i = 0; i < shown; i++) {
        int y = 44 + i * 24;
        tft.setTextDatum(ML_DATUM);
        tft.setTextColor(TFT_CYAN, deckBackgroundColor);
        tft.drawString(truncateText(calEvents[i].when, 12), 12, y, 2);
        tft.setTextColor(TFT_WHITE, deckBackgroundColor);
        tft.drawString(truncateText(calEvents[i].summary, 20), 100, y, 2);
    }
    if (calCount > shown) {
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString(String("+") + String(calCount - shown) + " more", SCREEN_WIDTH / 2, 44 + shown * 24, 1);
    }
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_DARKGREY, deckBackgroundColor);
    tft.drawString("tap to close", SCREEN_WIDTH / 2, 228, 1);
}

void openCalendarPage() {
    calPageActive = true;
    calOpenedAt = millis();
    calCount = 0;
    calError = "";
    calDetail = -1;
    ignoreTouchUntil = millis() + 250;
    if (!netUp()) {
        calError = "No link";
        drawCalendarPage();
        Serial.println("Calendar: no WiFi");
        return;
    }
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Loading events...", SCREEN_WIDTH / 2, 60, 2);

    DeckHttp h;
    h.setTimeout(10000);
    espHttpBegin(h, String(SERVER_URL) + "/api/google/events?limit=8");
    if (h.GET() != 200) {
        calError = "Server error";
        h.end();
        drawCalendarPage();
        return;
    }
    DynamicJsonDocument doc(8192);
    if (deserializeJson(doc, h.getString())) {
        calError = "Bad response";
        h.end();
        drawCalendarPage();
        return;
    }
    h.end();
    if (!doc["success"]) {
        calError = doc["error"] | "Not connected";
        drawCalendarPage();
        Serial.print("Calendar error: ");
        Serial.println(calError);
        return;
    }
    JsonArray items = doc["events"];
    for (uint8_t i = 0; i < 8 && i < items.size(); i++) {
        calEvents[i].when = items[i]["when"] | "";
        calEvents[i].end = items[i]["end"] | "";
        calEvents[i].summary = items[i]["summary"] | "";
        calEvents[i].location = items[i]["location"] | "";
        calEvents[i].desc = items[i]["description"] | "";
        calCount++;
    }
    drawCalendarPage();
    Serial.printf("Calendar opened with %d events\n", calCount);
}

void closeCalendarPage() {
    calPageActive = false;
    showGridOrPage();
    drawStatusBar();
    Serial.println("Calendar page closed");
}

// ===== Spotify now-playing page (control + display) =====
bool spotFetchNow() {
    if (!netUp()) {
        spotError = "No link";
        return false;
    }
    DeckHttp h;
    h.setTimeout(10000);
    espHttpBegin(h, String(SERVER_URL) + "/api/spotify/now");
    if (h.GET() != 200) {
        spotError = "Server error";
        h.end();
        return false;
    }
    DynamicJsonDocument doc(2048);
    if (deserializeJson(doc, h.getString())) {
        h.end();
        spotError = "Bad response";
        return false;
    }
    h.end();
    if (!doc["success"]) {
        spotError = doc["error"] | "Not connected";
        return false;
    }
    JsonObject now = doc["now"];
    spotTrack = now["track"] | "";
    spotArtist = now["artist"] | "";
    spotPlaying = now["playing"] | false;
    spotProgressMs = now["progress_ms"] | 0;
    spotDurationMs = now["duration_ms"] | 0;
    spotError = "";
    return true;
}

bool spotSendOperation(const String& operation) {
    if (!netUp()) return false;
    DeckHttp h;
    h.setTimeout(10000);
    espHttpBegin(h, String(SERVER_URL) + "/api/execute-action");
    h.addHeader("Content-Type", "application/json");
    DynamicJsonDocument doc(256);
    doc["actionType"] = "spotify";
    doc["actionData"] = String("{\"operation\":\"") + operation + "\"}";
    String payload;
    serializeJson(doc, payload);
    int code = h.POST(payload);
    h.end();
    return code == 200;
}

void drawSpotifyPage() {
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("SPOTIFY", SCREEN_WIDTH / 2, 12, 2);
    tft.drawFastHLine(10, 28, SCREEN_WIDTH - 20, TFT_DARKGREY);
    if (spotError.length() > 0) {
        tft.setTextColor(TFT_YELLOW, deckBackgroundColor);
        tft.drawString(truncateText(spotError, 26), SCREEN_WIDTH / 2, 60, 2);
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString("Connect in Studio > System", SCREEN_WIDTH / 2, 84, 1);
        tft.drawString("tap to close", SCREEN_WIDTH / 2, 220, 1);
        return;
    }
    tft.setTextColor(spotPlaying ? TFT_GREEN : TFT_LIGHTGREY, deckBackgroundColor);
    tft.drawString(spotPlaying ? "PLAYING" : "PAUSED", SCREEN_WIDTH / 2, 42, 2);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString(truncateText(spotTrack.length() ? spotTrack : "Nothing playing", 24),
                   SCREEN_WIDTH / 2, 68, 2);
    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString(truncateText(spotArtist, 26), SCREEN_WIDTH / 2, 88, 2);
    if (spotDurationMs > 0) {
        float frac = (float)spotProgressMs / (float)spotDurationMs;
        if (frac < 0) frac = 0;
        if (frac > 1) frac = 1;
        int barX = 40, barW = SCREEN_WIDTH - 80, barY = 108, barH = 8;
        tft.drawRect(barX, barY, barW, barH, TFT_DARKGREY);
        tft.fillRect(barX + 1, barY + 1, (int)((barW - 2) * frac), barH - 2, TFT_GREEN);
    }
    // Transport: PREV | PLAY/PAUSE | NEXT | BACK
    const char* keys[4] = {"|<", spotPlaying ? "PAUSE" : "PLAY", ">|", "BACK"};
    const int xs[4] = {8, 72, 170, 234};
    const int ws[4] = {60, 94, 60, 78};
    for (uint8_t b = 0; b < 4; b++) {
        tft.fillRoundRect(xs[b], 150, ws[b], 44, 6, tft.color565(40, 40, 60));
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_WHITE, tft.color565(40, 40, 60));
        tft.drawString(keys[b], xs[b] + ws[b] / 2, 172, 2);
    }
    tft.setTextColor(TFT_DARKGREY, deckBackgroundColor);
    tft.drawString("tap outside = close", SCREEN_WIDTH / 2, 228, 1);
}

void openSpotifyPage() {
    spotPageActive = true;
    spotOpenedAt = millis();
    spotLastRefresh = 0;
    ignoreTouchUntil = millis() + 250;
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("Loading Spotify...", SCREEN_WIDTH / 2, 60, 2);
    spotFetchNow();
    drawSpotifyPage();
    Serial.println("Spotify page opened");
}

void closeSpotifyPage() {
    spotPageActive = false;
    showGridOrPage();
    drawStatusBar();
    Serial.println("Spotify page closed");
}

void handleSpotTouch() {
    // Filtered data only: raw getPoint()/touched() bypasses the z floor and
    // ghost filter, so the stuck phantom could hit the transport controls.
    if (!touchDown) return;
    if (millis() < ignoreTouchUntil) return;
    static unsigned long spotTouchDebounce = 0;
    if (millis() < spotTouchDebounce) return;
    TS_Point p = touchPoint;
    uint16_t x, y;
    mapTouchRaw(p, x, y);
    spotTouchDebounce = millis() + 150;
    ignoreTouchUntil = millis() + 250;
    if (y >= 150 && y <= 194) {
        String op = "";
        if (x < 72) op = "previous";
        else if (x < 170) op = "toggle";
        else if (x < 234) op = "next";
        else {
            closeSpotifyPage();
            return;
        }
        if (spotSendOperation(op)) {
            delay(400);
            spotFetchNow();
        }
        drawSpotifyPage();
        return;
    }
    closeSpotifyPage();
}

// ===== MP3 player (SD /mp3, independent of the PC) =====
void musicEnsureOutput() {
    if (!mp3Out) {
        mp3Out = new AudioOutputI2S(0, 1); // internal DAC (pins 25+26)
        mp3Out->SetOutputModeMono(true);
        mp3Out->SetGain(mp3Gain);
    }
}

String urlEncodeName(const String& name) {
    const char* hex = "0123456789ABCDEF";
    String out;
    for (unsigned int i = 0; i < name.length(); i++) {
        char c = name.charAt(i);
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '~') {
            out += c;
        } else {
            out += '%';
            out += hex[(c >> 4) & 0xF];
            out += hex[c & 0xF];
        }
    }
    return out;
}

void musicScanSD() {
    // Track list comes from the companion (Documents/NexusDeck/music).
    mp3Count = 0;
    mp3Index = -1;
    if (!netUp()) return;
    DeckHttp h;
    h.setTimeout(8000);
    espHttpBegin(h, String(SERVER_URL) + "/api/music/tracks");
    if (h.GET() != 200) {
        h.end();
        return;
    }
    DynamicJsonDocument doc(8192);
    if (deserializeJson(doc, h.getString())) {
        h.end();
        return;
    }
    h.end();
    if (!doc["success"]) return;
    JsonArray arr = doc["tracks"];
    for (uint8_t i = 0; i < 12 && i < arr.size(); i++) {
        mp3Tracks[mp3Count++] = arr[i].as<String>();
    }
}

void musicStop() {
    if (mp3Decoder) {
        mp3Decoder->stop();
        delete mp3Decoder;
        mp3Decoder = nullptr;
    }
    if (mp3Buff) {
        mp3Buff->close();
        delete mp3Buff;
        mp3Buff = nullptr;
    }
    if (mp3Source) {
        mp3Source->close();
        delete mp3Source;
        mp3Source = nullptr;
    }
    musicPlaying = false;
}

void musicPlay(int8_t index) {
    musicStop();
    if (!wifiConnected || mp3Count == 0) return;
    if (index < 0 || index >= mp3Count) index = 0;
    musicEnsureOutput();
    mp3Out->SetGain(mp3Gain);
    String url = String(SERVER_URL) + "/music/" + urlEncodeName(mp3Tracks[index]);
    // The file endpoint requires the pairing token; the stream reader
    // cannot set headers, so it travels as a query parameter instead.
    if (apiToken.length() > 0) {
        url += "?token=" + apiToken;
    }
    mp3Source = new AudioFileSourceHTTPStream();
    if (!mp3Source->open(url.c_str())) {
        Serial.printf("Cannot open stream: %s\n", mp3Tracks[index].c_str());
        musicStop();
        return;
    }
    mp3Buff = new AudioFileSourceBuffer(mp3Source, 8192);
    mp3Decoder = new AudioGeneratorMP3();
    if (mp3Decoder->begin(mp3Buff, mp3Out)) {
        mp3Index = index;
        musicPlaying = true;
        Serial.printf("Playing: %s\n", mp3Tracks[index].c_str());
    } else {
        Serial.printf("Cannot play: %s\n", mp3Tracks[index].c_str());
        musicStop();
    }
}

void musicPump() {
    if (musicPlaying && mp3Decoder) {
        bool chunkOk = false;
        if (mp3Decoder->isRunning()) {
            chunkOk = mp3Decoder->loop();
            if (!chunkOk) {
                Serial.println("Track finished");
                musicStop();
            }
        } else {
            musicStop();
        }
        if (musicPageActive && !chunkOk) drawMusicPage();
    }
}

void drawMusicPage() {
    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString("MUSIC", SCREEN_WIDTH / 2, 12, 2);
    tft.drawFastHLine(10, 28, SCREEN_WIDTH - 20, TFT_DARKGREY);
    if (!wifiConnected) {
        tft.setTextColor(TFT_YELLOW, deckBackgroundColor);
        tft.drawString(btActive() ? "Audio needs WiFi" : "No WiFi", SCREEN_WIDTH / 2, 60, 2);
    } else if (mp3Count == 0) {
        tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
        tft.drawString("Put .mp3 in music folder", SCREEN_WIDTH / 2, 60, 2);
    } else {
        uint8_t shown = mp3Count > 5 ? 5 : mp3Count;
        uint8_t start = 0;
        if (mp3Index >= 0 && mp3Index >= shown) {
            start = mp3Index - shown + 1;
            if (start + shown > mp3Count) start = mp3Count - shown;
        }
        for (uint8_t r = 0; r < shown; r++) {
            uint8_t i = start + r;
            int y = 44 + r * 24;
            bool current = (i == mp3Index);
            if (current) {
                tft.fillRoundRect(8, y - 11, SCREEN_WIDTH - 16, 22, 4, tft.color565(30, 60, 30));
            }
            tft.setTextDatum(ML_DATUM);
            tft.setTextColor(current ? TFT_GREEN : TFT_WHITE, current ? tft.color565(30, 60, 30) : deckBackgroundColor);
            String label = mp3Tracks[i];
            if (label.startsWith("/")) label = label.substring(1);
            if (label.endsWith(".mp3") || label.endsWith(".MP3")) label = label.substring(0, label.length() - 4);
            tft.drawString(truncateText(label, 24), 14, y, 2);
        }
    }
    // Transport row: |< PLAY STOP >| VOL- BACK
    const char* keys[6] = {"|<", "PLAY", "STOP", ">|", "VOL-", "BACK"};
    const int xs[6] = {8, 59, 121, 183, 227, 271};
    for (uint8_t b = 0; b < 6; b++) {
        int w = (b == 1 || b == 2) ? 62 : 44;
        int x = xs[b];
        if (x + w > SCREEN_WIDTH - 8) w = SCREEN_WIDTH - 8 - x;
        tft.fillRoundRect(x, 196, w, 36, 6, tft.color565(40, 40, 60));
        tft.setTextDatum(MC_DATUM);
        tft.setTextColor(TFT_WHITE, tft.color565(40, 40, 60));
        tft.drawString(keys[b], x + w / 2, 214, 2);
    }
}

void openMusicPage() {
    musicPageActive = true;
    musicOpenedAt = millis();
    ignoreTouchUntil = millis() + 250;
    musicScanSD();
    drawMusicPage();
    Serial.println("Music page opened");
}

void closeMusicPage() {
    musicPageActive = false;
    musicStop();
    showGridOrPage();
    drawStatusBar();
    Serial.println("Music page closed");
}

void handleMusicTouch() {
    if (!touchDown) return;
    if (millis() < ignoreTouchUntil) return;
    static unsigned long musicTouchDebounce = 0;
    if (millis() < musicTouchDebounce) return;
    TS_Point p = touchPoint;
    uint16_t x, y;
    mapTouchRaw(p, x, y);
    musicTouchDebounce = millis() + 150;
    ignoreTouchUntil = millis() + 250;
    if (y >= 196) {
        if (x < 59) {
            if (mp3Count > 0) musicPlay((mp3Index <= 0) ? mp3Count - 1 : mp3Index - 1);
        } else if (x < 121) {
            if (musicPlaying) musicStop();
            else if (mp3Index >= 0) musicPlay(mp3Index);
            else musicPlay(0);
        } else if (x < 183) {
            musicStop();
        } else if (x < 227) {
            if (mp3Count > 0) musicPlay((mp3Index >= (int8_t)mp3Count - 1) ? 0 : mp3Index + 1);
        } else if (x < 271) {
            mp3Gain -= 0.1f;
            if (mp3Gain < 0.1f) mp3Gain = 0.1f;
            if (mp3Out) mp3Out->SetGain(mp3Gain);
            preferences.begin("deck", false);
            preferences.putFloat("mp3_gain", mp3Gain);
            preferences.end();
        } else {
            closeMusicPage();
            return;
        }
        drawMusicPage();
        return;
    }
    uint8_t shown = mp3Count > 5 ? 5 : mp3Count;
    uint8_t start = 0;
    if (mp3Index >= 0 && mp3Index >= shown) {
        start = mp3Index - shown + 1;
        if (start + shown > mp3Count) start = mp3Count - shown;
    }
    for (uint8_t r = 0; r < shown; r++) {
        int rowY = 44 + r * 24;
        if (y >= rowY - 12 && y <= rowY + 12) {
            musicPlay(start + r);
            drawMusicPage();
            return;
        }
    }
}

void handleCalTouch() {
    if (!touchDown) return;
    if (millis() < ignoreTouchUntil) return;
    static unsigned long calTouchDebounce = 0;
    if (millis() < calTouchDebounce) return;
    TS_Point p = touchPoint;
    uint16_t x, y;
    mapTouchRaw(p, x, y);
    calTouchDebounce = millis() + 150;
    ignoreTouchUntil = millis() + 250;
    if (calDetail >= 0) {
        calDetail = -1; // detail -> back to list
        drawCalendarPage();
        return;
    }
    // Tap a row to open its details, tap elsewhere to close
    uint8_t shown = calCount > 7 ? 7 : calCount;
    for (uint8_t i = 0; i < shown; i++) {
        int rowY = 44 + i * 24;
        if (y >= rowY - 12 && y <= rowY + 12) {
            calDetail = i;
            drawCalendarPage();
            return;
        }
    }
    closeCalendarPage();
}

void drawPomoPage() {
    if (pomoPageIndex != 255 && (pomoPageIndex < 0 || pomoPageIndex >= BUTTON_COUNT)) return;
    Button& btn = pomoViewButton();

    tft.fillScreen(deckBackgroundColor);
    tft.setTextDatum(TC_DATUM);

    // Title (task name when set)
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    if (btn.pomoTask.length() > 0) {
        tft.drawString(truncateText(btn.pomoTask, 18), SCREEN_WIDTH / 2, 2, 2);
    } else {
        tft.drawString("POMODORO", SCREEN_WIDTH / 2, 2, 2);
    }

    // Phase name
    uint16_t phaseColor = pomoPhaseColor(btn);
    tft.setTextColor(phaseColor, deckBackgroundColor);
    tft.drawString(pomoPhaseName(btn), SCREEN_WIDTH / 2, 22, 4);

    // Big countdown (alert shows DONE!)
    tft.setTextColor(btn.pomoAlert ? TFT_YELLOW : TFT_WHITE, deckBackgroundColor);
    if (btn.pomoAlert) {
        tft.drawString("DONE!", SCREEN_WIDTH / 2, 52, 4);
    }
    char buf[16];
    snprintf(buf, sizeof(buf), "%02d:%02d", btn.timerRemaining / 60, btn.timerRemaining % 60);
    tft.drawString(String(buf), SCREEN_WIDTH / 2, 76, 7);

    // Session dots
    uint8_t cycle = btn.pomoCycle > 0 ? btn.pomoCycle : 4;
    if (cycle > 8) cycle = 8;
    uint8_t doneInCycle = btn.pomoDone % (btn.pomoCycle > 0 ? btn.pomoCycle : 4);
    int dotsWidth = (cycle - 1) * 24;
    int dotsX = SCREEN_WIDTH / 2 - dotsWidth / 2;
    for (uint8_t d = 0; d < cycle; d++) {
        if (d < doneInCycle) {
            tft.fillCircle(dotsX + d * 24, 152, 6, phaseColor);
        } else {
            tft.drawCircle(dotsX + d * 24, 152, 6, TFT_DARKGREY);
        }
    }

    // Progress bar
    int total = pomoPhaseDuration(btn);
    float frac = (total > 0) ? (1.0f - (float)btn.timerRemaining / (float)total) : 0.0f;
    if (frac < 0) frac = 0;
    if (frac > 1) frac = 1;
    int barX = 40, barW = SCREEN_WIDTH - 80, barY = 166, barH = 8;
    tft.drawRect(barX, barY, barW, barH, TFT_DARKGREY);
    tft.fillRect(barX + 1, barY + 1, (int)((barW - 2) * frac), barH - 2, phaseColor);

    // Bottom buttons: toggle / reset / back
    struct PageBtn { int x; int w; const char* label; };
    PageBtn pageBtns[3] = {
        { 8, 98, btn.timerRunning ? "PAUSE" : "START" },
        { 111, 96, "RESET" },
        { 212, 100, "BACK" }
    };
    tft.setTextDatum(MC_DATUM);
    for (uint8_t b = 0; b < 3; b++) {
        uint16_t bg = (b == 0 && btn.timerRunning) ? tft.color565(30, 90, 180) : tft.color565(40, 40, 60);
        if (b == 2) bg = tft.color565(60, 40, 40);
        tft.fillRoundRect(pageBtns[b].x, 186, pageBtns[b].w, 40, 6, bg);
        tft.drawRoundRect(pageBtns[b].x, 186, pageBtns[b].w, 40, 6, TFT_WHITE);
        tft.setTextColor(TFT_WHITE, bg);
        tft.drawString(pageBtns[b].label, pageBtns[b].x + pageBtns[b].w / 2, 206, 2);
    }
}

void handlePomoPageTouch() {
    if (!touchDown) return;
    TS_Point p = touchPoint;
    uint16_t x, y;
    mapTouchRaw(p, x, y);

    static unsigned long pomoTouchDebounce = 0;
    if (millis() < pomoTouchDebounce) return;
    if (millis() < ignoreTouchUntil) return;
    pomoTouchDebounce = millis() + 150;

    if (y < 180 || pomoPageIndex < 0) return;
    if (x < 106) {
        pomoToggleRun(pomoPageIndex);
        drawPomoPage();
    } else if (x < 208) {
        pomoResetSession(pomoPageIndex);
        drawPomoPage();
    } else {
        closePomoPage();
    }
}

// ===== Home Page =====
String homeClockHM() {
    if (homeTime.length() >= 5 && millis() - homeTimeFreshAt < 300000) {
        return homeTime.substring(0, 5);
    }
    unsigned long secs = (millis() / 1000) % 86400;
    char buf[8];
    snprintf(buf, sizeof(buf), "%02d:%02d", (secs / 3600) % 24, (secs % 3600) / 60);
    return String(buf);
}

void fetchProfileNames() {
    if (!netUp()) return;
    // Throttle: re-entering home rapidly must not stall the loop with HTTP
    static unsigned long lastNamesFetch = 0;
    if (lastNamesFetch != 0 && millis() - lastNamesFetch < 10000) return;
    lastNamesFetch = millis();
    DeckHttp h;
    h.setTimeout(2500);
    espHttpBegin(h, String(SERVER_URL) + "/api/profiles");
    if (h.GET() == 200) {
        DynamicJsonDocument doc(2048);
        if (!deserializeJson(doc, h.getString())) {
            // Prefer user-configured slots, fall back to first 4 profiles
            if (doc.containsKey("slots")) {
                JsonArray arr = doc["slots"];
                for (uint8_t s = 0; s < 4; s++) {
                    homeNames[s] = (s < arr.size()) ? arr[s].as<String>() : "";
                }
            } else if (doc.containsKey("profiles")) {
                JsonArray arr = doc["profiles"];
                for (uint8_t s = 0; s < 4; s++) {
                    homeNames[s] = (s < arr.size()) ? arr[s].as<String>() : "";
                }
            }
            Serial.println("Profile names synced for home page");
            homePageDirty = true; // redraw so fresh names appear
        }
    }
    h.end();
}

void fetchHomeInfo(bool force) {
    if (!netUp()) return;
    if (!force && millis() - lastHomeInfoFetch < 60000) return;
    lastHomeInfoFetch = millis();
    DeckHttp h;
    h.setTimeout(3000);
    espHttpBegin(h, String(SERVER_URL) + "/api/home-info");
    if (h.GET() != 200) {
        h.end();
        return;
    }
    DynamicJsonDocument doc(1024);
    if (deserializeJson(doc, h.getString())) {
        h.end();
        return;
    }
    h.end();
    String t = doc["time"] | "";
    if (t.length() >= 5) {
        homeTime = t;
        homeTimeFreshAt = millis();
    }
    String d = doc["date"] | "";
    if (d.length() > 0) homeDate = d;
    if (!doc["temp_c"].isNull()) {
        float tc = doc["temp_c"];
        homeTemp = String((int)(tc >= 0 ? tc + 0.5f : tc - 0.5f)) + "C";
    } else {
        homeTemp = "--";
    }
    String pn = doc["next_prayer"] | "";
    String pt = doc["next_prayer_time"] | "";
    if (pn.length() > 0) {
        homePrayerName = pn;
        homePrayerTime = (pt.length() >= 5) ? pt.substring(0, 5) : "--:--";
    } else {
        homePrayerName = "--";
        homePrayerTime = "--:--";
    }
    clockAnalog = doc["clock_analog"] | true;
    showTemp = doc["show_temp"] | true;
    showPrayer = doc["show_prayer"] | true;
    showDate = doc["show_date"] | true;
    int br = doc["brightness"] | 100;
    if (br < 10) br = 10;
    if (br > 100) br = 100;
    uint8_t level = (uint8_t)(br * 255 / 100);
    if (level != screenBrightness) {
        screenBrightness = level;
        if (!backlightAlert) applyBacklight(true);
    }
    homePageDirty = true;
}

void openHomePage() {
    homePageActive = true;
    homeOpenedAt = millis();
    homePageDirty = true;
    homeLastClock = "";
    ignoreTouchUntil = millis() + 250;
    // Fast open: draw immediately with cached data, fetch in loop afterwards
    // (fetchProfileNames/fetchHomeInfo used to block here for up to 5+8s)
    homeFetchPending = true;
    drawHomePage();
    Serial.println("Home page opened");
}

void closeHomeToGrid() {
    homePageActive = false;
    showGridOrPage();
    drawStatusBar();
}

String homeShortName(uint8_t slot) {
    if (slot < 4 && homeNames[slot].length() > 0) {
        String name = homeNames[slot];
        int sp = name.indexOf(' ');
        if (sp > 0) name = name.substring(0, sp);
        if (name.length() > 7) name = name.substring(0, 7);
        return name;
    }
    char fb[3];
    snprintf(fb, sizeof(fb), "P%d", (slot % 4) + 1);
    return String(fb);
}

void drawHomeProfileButton(int x, int y, int w, int h, const String& label) {
    tft.fillRoundRect(x, y, w, h, 8, UI_CARD);
    tft.drawRoundRect(x, y, w, h, 8, UI_BORDER);
    // Cyan accent pill — matches the grid card language
    tft.fillRoundRect(x + 8, y + h - 9, w - 16, 5, 2, TFT_CYAN);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, UI_CARD);
    tft.drawString(label, x + w / 2, y + h / 2 - 3, 2);
}

void updateHomeClock() {
    // Partial update: overwrite only the clock text area (same fixed-width
    // "HH:MM" string, text background fills the old glyphs — no flicker)
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString(homeClockHM(), 160, 74, 4);
}

void drawHomePage() {
    tft.fillScreen(deckBackgroundColor);
    drawStatusBar();
    tft.setTextDatum(TC_DATUM);

    // Info values only (no labels): date | prayer + time | temp
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString(homeDate, 62, 20, 2);
    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString(homePrayerName + " " + homePrayerTime, 160, 20, 2);
    tft.setTextColor(TFT_YELLOW, deckBackgroundColor);
    tft.drawString(homeTemp, 262, 20, 2);

    // Middle row: profile 3 | clock circle | profile 1
    drawHomeProfileButton(8, 40, 64, 76, homeShortName(2));
    drawHomeProfileButton(248, 40, 64, 76, homeShortName(0));
    tft.drawCircle(160, 78, 42, TFT_WHITE);
    tft.drawCircle(160, 78, 39, UI_BORDER);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.drawString(homeClockHM(), 160, 74, 4);
    tft.setTextColor(TFT_LIGHTGREY, deckBackgroundColor);
    tft.drawString("PROGRAMS", 160, 98, 1);

    // Bottom row: profile 4 | pomodoro (wide, live countdown) | profile 2
    drawHomeProfileButton(8, 128, 64, 76, homeShortName(3));
    drawHomeProfileButton(248, 128, 64, 76, homeShortName(1));
    updateHomePomoButton();
}

void pomoAdjustMinutes(int deltaMin) {
    // Adjust home pomodoro time from the screen (± minutes, 1..180).
    // Applies to the remaining time and sticks as the current phase duration.
    int nv = homePomo.timerRemaining + deltaMin * 60;
    if (nv < 60) nv = 60;
    if (nv > 180 * 60) nv = 180 * 60;
    homePomo.timerRemaining = nv;
    if (homePomo.pomoPhase == 0) homePomo.pomoWorkSec = nv;
    else if (homePomo.pomoPhase == 1) homePomo.pomoShortSec = nv;
    else homePomo.pomoLongSec = nv;
    homePomo.timerLastTick = millis();
    Serial.printf("Home pomodoro duration: %d sec\n", nv);
}

void updateHomePomoButton() {
    // Partial redraw of the home pomodoro button only, no icon:
    // [-] zone | live MM:SS countdown + phase line | [+] zone
    const uint16_t bg = UI_CARD;
    tft.fillRoundRect(HOME_POMO_X, HOME_POMO_Y, HOME_POMO_W, HOME_POMO_H, 8, bg);
    uint16_t ring = homePomo.timerRunning ? TFT_GREEN
                  : (homePomo.pomoAlert ? TFT_YELLOW : UI_BORDER);
    tft.drawRoundRect(HOME_POMO_X, HOME_POMO_Y, HOME_POMO_W, HOME_POMO_H, 8, ring);
    int cx = HOME_POMO_X + HOME_POMO_W / 2, cy = HOME_POMO_Y + HOME_POMO_H / 2;
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_LIGHTGREY, bg);
    tft.drawString("-", HOME_POMO_X + 16, cy, 4);
    tft.drawString("+", HOME_POMO_X + HOME_POMO_W - 16, cy, 4);
    char buf[8];
    snprintf(buf, sizeof(buf), "%02d:%02d",
             homePomo.timerRemaining / 60, homePomo.timerRemaining % 60);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(TFT_WHITE, bg);
    tft.drawString(String(buf), HOME_POMO_X + 76, cy - 9, 4);
    const char* phase = homePomo.pomoPhase == 0 ? "FOCUS"
        : (homePomo.pomoPhase == 1 ? "SHORT BREAK" : "LONG BREAK");
    tft.setTextColor(homePomo.pomoAlert ? TFT_YELLOW
        : (homePomo.timerRunning ? TFT_GREEN : TFT_LIGHTGREY), bg);
    tft.drawString(homePomo.pomoAlert ? "DONE!" : phase, HOME_POMO_X + 76, cy + 19, 1);
}

void switchToHomeProfile(uint8_t slot) {
    if (slot >= 4 || homeNames[slot].length() == 0) {
        Serial.println("Home profile slot empty");
        return;
    }
    String url = String(SERVER_URL) + "/api/execute-action";
    DynamicJsonDocument doc(512);
    doc["actionType"] = "switch_profile";
    doc["actionData"] = String("{\"name\":\"") + homeNames[slot] + "\"}";
    String payload;
    serializeJson(doc, payload);
    http.setTimeout(10000);
    espHttpBegin(http, url);
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(payload);
    http.end();
    if (code == 200) {
        Serial.printf("Switched to home profile: %s\n", homeNames[slot].c_str());
        syncProfile(true);
        closeHomeToGrid();
    } else {
        Serial.printf("Home profile switch failed: %d\n", code);
    }
}

void handleHomeTouch() {
    if (!touchDown) return;
    TS_Point p = touchPoint;
    uint16_t x, y;
    mapTouchRaw(p, x, y);

    // Ghost/stability filter (the same gate the grid path uses): require
    // the mapped point to hold still across GHOST_FRAMES consecutive
    // frames before the home page arms ANYTHING. Phantom drift spikes
    // (z can cross 600 for a frame mid-transition) jump hundreds of px
    // between frames and never settle — they can no longer arm profile
    // switches, the clock circle, or the pomodoro button.
    if (!ghostSettled) {
        if (ghostLastX >= 0 && abs((int)x - ghostLastX) <= 10 &&
            abs((int)y - ghostLastY) <= 10) {
            ghostFrames++;
        } else {
            ghostFrames = 1;
        }
        ghostLastX = x;
        ghostLastY = y;
        if (ghostFrames < GHOST_FRAMES) return;
        ghostSettled = true;
    }

    static unsigned long lastHomeTouchLog = 0;
    if (millis() - lastHomeTouchLog > 500) {
        Serial.printf("Home touch raw=%d,%d z=%d screen=%u,%u\n",
                      p.x, p.y, p.z, x, y);
        lastHomeTouchLog = millis();
    }

    static unsigned long homeTouchDebounce = 0;
    if (millis() < homeTouchDebounce) return;
    if (millis() < ignoreTouchUntil) return;
    homeTouchDebounce = millis() + 150;

    if (y < 40) {
        // Info strip (date / prayer / temp). It used to be a dead zone, which
        // made the home page feel unresponsive — a tap here opens the grid.
        if (!pendingHomeGrid) {
            pendingHomeGrid = true;
            homeGridPressStart = millis();
        }
        return;
    }

    // Middle row: profile 3 (left) | clock circle (center) | profile 1
    if (y < 122) {
        if (x < 84) {
            pendingHomeProfile = 2; // executed on release (phantom never releases)
        } else if (x > 236) {
            pendingHomeProfile = 0;
        } else {
            // 50px radius (drawn circle is 42): absorbs the small residual
            // mapping error so the clock's lower half still counts as clock
            // instead of falling into the pomodoro pill beneath it.
            int dx = (int)x - 160, dy = (int)y - 78;
            if (dx * dx + dy * dy <= 50 * 50) {
                // Tap-vs-hold resolved in loop(): tap opens the grid,
                // holding 2.5s opens touch calibration
                if (!homeClockPressActive) {
                    homeClockPressActive = true;
                    homeClockPressStart = millis();
                }
            }
        }
        return;
    }

    // Bottom row: profile 4 (left) | pomodoro pill | profile 2 (right).
    // The pomodoro hit box is the DRAWN pill only (84..236 x 128..204).
    // It used to be the whole mid-bottom band, so every press anywhere
    // below the clock counted as a pomodoro press — with the panel's
    // ~25px upward mapping error that meant "any press opens pomodoro".
    if (x < 84) {
        pendingHomeProfile = 3;
    } else if (x > 236) {
        pendingHomeProfile = 1;
    } else if (y >= HOME_POMO_Y && y <= HOME_POMO_Y + HOME_POMO_H) {
        if (!homePomoPressActive) {
            homePomoPressActive = true;
            homePomoPressStart = millis();
            homePomoPressX = x;
            homePomoPressY = y;
        }
    }
}

String displayIcon(const String& icon) {
    if (icon == "PLAY" || icon == "▶" || icon == "▶️") return ">";
    if (icon == "PAUSE" || icon == "⏸" || icon == "⏸️") return "||";
    if (icon == "STOP" || icon == "⏹" || icon == "⏹️") return "[]";
    if (icon == "TMR" || icon == "⏲" || icon == "⏲️") return "TMR";
    if (icon == "TIME" || icon == "🕐" || icon == "🕒") return "TIME";
    if (icon == "SW" || icon == "⏱" || icon == "⏱️") return "SW";
    if (icon == "🍅") return "POMO";
    if (icon == "💻") return "PC";
    if (icon == "⚡") return "CMD";
    if (icon == "🐳") return "DOCKER";
    if (icon == "🐙") return "GH";
    if (icon == "🌐") return "WEB";
    if (icon == "📡") return "PING";
    if (icon == "📊") return "STAT";
    if (icon == "🔄") return "RESTART";
    if (icon == "📋") return "LIST";
    if (icon == "🗑️") return "CLEAR";
    if (icon == "🔥") return "CPU";
    if (icon == "💾") return "RAM";
    if (icon == "🎥") return "OBS";
    if (icon == "🎮") return "GAME";
    if (icon == "💬") return "CHAT";
    if (icon == "🖥️") return "DESK";
    if (icon == "📷") return "CAM";
    if (icon == "🚫") return "OFF";
    if (icon == "⏺️") return "REC";
    if (icon == "⏯️") return "TOG";
    if (icon == "📧") return "MAIL";
    if (icon == "📅") return "CAL";
    if (icon == "📄") return "DOC";
    if (icon == "👥") return "TEAM";
    if (icon == "📸") return "SNAP";
    if (icon == "🔢") return "NUM";
    if (icon == "⚙️") return "SET";
    if (icon == "🎵") return "MUSIC";
    if (icon == "📺") return "TV";
    if (icon == "📝") return "NOTE";
    if (icon == "🎬") return "SCENE";
    if (icon == "🎞") return "FILM";
    if (icon == "🎧") return "AUDIO";
    if (icon == "🎤") return "MIC";
    if (icon == "🔊") return "VOL";
    if (icon == "🔇") return "MUTE";
    if (icon == "⏩") return "FWD";
    if (icon == "⏪") return "REW";
    if (icon == "🔀") return "SHUF";
    if (icon == "🔁") return "LOOP";
    if (icon == "📻") return "RADIO";
    if (icon == "⏭") return "NEXT";
    if (icon == "⏮") return "PREV";
    if (icon == "⏏") return "EJECT";
    if (icon == "📂") return "APP";
    if (icon == "📁") return "DIR";
    if (icon == "🔍") return "FIND";
    if (icon == "✂") return "CUT";
    if (icon == "📌") return "PIN";
    if (icon == "🖨") return "PRINT";
    if (icon == "🎯") return "TARGET";
    if (icon == "❤") return "FAV";
    if (icon == "⭐") return "STAR";
    if (icon == "✅") return "DONE";
    if (icon == "❌") return "NO";
    if (icon == "➕") return "ADD";
    if (icon == "➖") return "SUB";
    if (icon == "✏") return "EDIT";
    if (icon == "❓") return "HELP";
    if (icon == "❗") return "ALERT";
    if (icon == "🔔") return "BELL";
    if (icon == "🔕") return "QUIET";
    if (icon == "📞") return "CALL";
    if (icon == "📹") return "MEET";
    if (icon == "🤖") return "BOT";
    if (icon == "🦊") return "FOX";
    if (icon == "✈") return "SEND";
    if (icon == "📩") return "INBOX";
    if (icon == "🏠") return "HOME";
    if (icon == "💡") return "LIGHT";
    if (icon == "🔌") return "PLUG";
    if (icon == "🌡") return "TEMP";
    if (icon == "🚪") return "DOOR";
    if (icon == "🔒") return "LOCK";
    if (icon == "🔓") return "OPEN";
    if (icon == "🌀") return "FAN";
    if (icon == "☀") return "SUN";
    if (icon == "🌙") return "NIGHT";
    if (icon == "⏰") return "ALARM";
    if (icon == "🛋") return "SOFA";
    if (icon == "🔋") return "BATT";
    if (icon == "📶") return "WIFI";
    if (icon == "🌤") return "WTHR";
    if (icon == "🌧") return "RAIN";
    if (icon == "❄") return "SNOW";
    if (icon == "💤") return "SLEEP";
    if (icon == "☕") return "COFFEE";
    if (icon == "🐛") return "BUG";
    if (icon == "🔧") return "TOOL";
    if (icon == "📦") return "BOX";
    if (icon == "🚀") return "DEPLOY";
    if (icon == "⌨") return "KEYS";
    if (icon == "🎹") return "PIANO";
    if (icon == "🧠") return "BRAIN";
    if (icon == "🧪") return "TEST";
    if (icon == "🏷") return "TAG";
    if (icon == "🔗") return "LINK";
    if (icon == "📎") return "ATT";
    if (icon == "🧹") return "CLEAN";
    if (icon == "📈") return "TREND";
    if (icon == "📉") return "DROP";
    if (icon == "🔐") return "SEC";
    if (icon == "📖") return "READ";
    if (icon == "🚗") return "CAR";
    if (icon == "🛒") return "CART";
    if (icon == "💰") return "CASH";
    if (icon == "🕹") return "JOY";
    if (icon == "🎲") return "DICE";
    if (icon == "🔴") return "LIVE";
    if (icon == "🟢") return "ON";
    if (icon == "⏸") return "||";
    if (icon == "⌨️") return "KEYS";
    if (icon == "✈️") return "SEND";
    if (icon.length() > 6) return icon.substring(0, 6);
    return icon;
}

// ===== Vector Icon Shapes (drawn on screen, not text) =====
bool drawIconShape(TFT_eSprite& sprite, const String& icon, int cx, int cy, uint16_t fg, uint16_t bg) {
    // Transport controls
    if (icon == "PLAY" || icon == "▶" || icon == "▶️") {
        sprite.fillTriangle(cx - 6, cy - 8, cx - 6, cy + 8, cx + 8, cy, fg);
        return true;
    }
    if (icon == "PAUSE" || icon == "⏸" || icon == "⏸️") {
        sprite.fillRect(cx - 7, cy - 8, 5, 16, fg);
        sprite.fillRect(cx + 2, cy - 8, 5, 16, fg);
        return true;
    }
    if (icon == "STOP" || icon == "⏹" || icon == "⏹️") {
        sprite.fillRect(cx - 7, cy - 7, 14, 14, fg);
        return true;
    }
    if (icon == "⏺️") {
        sprite.fillCircle(cx, cy, 8, TFT_RED);
        sprite.drawCircle(cx, cy, 8, fg);
        return true;
    }
    if (icon == "⏯️" || icon == "TOG") {
        sprite.fillTriangle(cx - 9, cy - 7, cx - 9, cy + 7, cx - 1, cy, fg);
        sprite.fillRect(cx + 3, cy - 7, 4, 14, fg);
        return true;
    }
    if (icon == "DONE") {
        for (int o = -1; o <= 1; o++) {
            sprite.drawLine(cx - 8, cy + o, cx - 2, cy + 6 + o, fg);
            sprite.drawLine(cx - 2, cy + 6 + o, cx + 8, cy - 6 + o, fg);
        }
        return true;
    }
    // Clock / timer / stopwatch
    if (icon == "TIME" || icon == "🕐" || icon == "🕒" || icon == "TMR" || icon == "⏲" || icon == "⏲️") {
        sprite.drawCircle(cx, cy, 9, fg);
        sprite.drawLine(cx, cy, cx, cy - 6, fg);
        sprite.drawLine(cx, cy, cx + 4, cy + 2, fg);
        sprite.fillCircle(cx, cy, 1, fg);
        return true;
    }
    if (icon == "SW" || icon == "⏱" || icon == "⏱️") {
        sprite.drawCircle(cx, cy + 1, 8, fg);
        sprite.fillRect(cx - 2, cy - 12, 4, 3, fg);
        sprite.drawLine(cx + 5, cy - 6, cx + 8, cy - 9, fg);
        sprite.drawLine(cx, cy + 1, cx, cy - 4, fg);
        sprite.drawLine(cx, cy + 1, cx + 3, cy + 3, fg);
        return true;
    }
    // Pomodoro tomato
    if (icon == "🍅" || icon == "POMO") {
        sprite.fillCircle(cx, cy + 1, 8, TFT_RED);
        sprite.fillTriangle(cx - 1, cy - 7, cx + 8, cy - 9, cx + 4, cy - 3, TFT_GREEN);
        sprite.drawLine(cx + 1, cy - 7, cx + 1, cy - 10, TFT_GREEN);
        return true;
    }
    // Monitor / PC
    if (icon == "💻" || icon == "🖥️" || icon == "DESK" || icon == "PC") {
        sprite.drawRect(cx - 10, cy - 8, 20, 12, fg);
        sprite.fillRect(cx - 1, cy + 4, 2, 4, fg);
        sprite.drawLine(cx - 6, cy + 8, cx + 6, cy + 8, fg);
        return true;
    }
    // Terminal
    if (icon == "⚡" || icon == "CMD" || icon == "WSL") {
        sprite.drawRect(cx - 10, cy - 8, 20, 14, fg);
        sprite.drawLine(cx - 7, cy - 4, cx - 3, cy + 0, fg);
        sprite.drawLine(cx - 3, cy + 0, cx - 7, cy + 4, fg);
        sprite.drawLine(cx - 1, cy + 4, cx + 6, cy + 4, fg);
        return true;
    }
    // Code brackets (VS Code)
    if (icon == "Code") {
        sprite.drawLine(cx - 2, cy - 7, cx - 9, cy, fg);
        sprite.drawLine(cx - 9, cy, cx - 2, cy + 7, fg);
        sprite.drawLine(cx + 2, cy - 7, cx + 9, cy, fg);
        sprite.drawLine(cx + 9, cy, cx + 2, cy + 7, fg);
        sprite.drawLine(cx + 2, cy - 8, cx - 2, cy + 8, fg);
        return true;
    }
    // Docker containers stack
    if (icon == "🐳" || icon == "DOCKER") {
        sprite.drawRect(cx - 9, cy - 9, 18, 5, fg);
        sprite.drawRect(cx - 9, cy - 2, 18, 5, fg);
        sprite.drawRect(cx - 9, cy + 5, 18, 5, fg);
        return true;
    }
    // Git branch (GitHub)
    if (icon == "🐙" || icon == "GH") {
        sprite.drawLine(cx - 5, cy - 6, cx - 5, cy + 6, fg);
        sprite.fillCircle(cx - 5, cy - 6, 3, fg);
        sprite.fillCircle(cx - 5, cy + 6, 3, fg);
        sprite.drawLine(cx - 5, cy + 1, cx + 5, cy - 6, fg);
        sprite.fillCircle(cx + 5, cy - 6, 3, fg);
        return true;
    }
    // Globe (web)
    if (icon == "🌐" || icon == "WEB") {
        sprite.drawCircle(cx, cy, 9, fg);
        sprite.drawEllipse(cx, cy, 4, 9, fg);
        sprite.drawLine(cx - 9, cy, cx + 9, cy, fg);
        return true;
    }
    // Ping signal rings
    if (icon == "📡" || icon == "PING") {
        sprite.fillCircle(cx, cy + 6, 2, fg);
        sprite.drawCircle(cx, cy + 6, 5, fg);
        sprite.drawCircle(cx, cy + 6, 8, fg);
        return true;
    }
    // Bar chart stats
    if (icon == "📊" || icon == "STAT") {
        sprite.drawLine(cx - 9, cy + 8, cx + 9, cy + 8, fg);
        sprite.fillRect(cx - 8, cy + 1, 4, 7, fg);
        sprite.fillRect(cx - 2, cy - 3, 4, 11, fg);
        sprite.fillRect(cx + 4, cy - 7, 4, 15, fg);
        return true;
    }
    // List
    if (icon == "📋" || icon == "LIST") {
        for (int i = 0; i < 3; i++) {
            int yy = cy - 6 + i * 6;
            sprite.fillCircle(cx - 7, yy, 1, fg);
            sprite.drawLine(cx - 4, yy, cx + 8, yy, fg);
        }
        return true;
    }
    // Document
    if (icon == "📄" || icon == "DOC") {
        sprite.drawRect(cx - 6, cy - 9, 12, 18, fg);
        sprite.fillTriangle(cx + 6, cy - 9, cx + 6, cy - 4, cx + 1, cy - 9, fg);
        sprite.drawLine(cx - 3, cy - 2, cx + 3, cy - 2, fg);
        sprite.drawLine(cx - 3, cy + 2, cx + 3, cy + 2, fg);
        sprite.drawLine(cx - 3, cy + 6, cx + 1, cy + 6, fg);
        return true;
    }
    // Note pencil
    if (icon == "📝" || icon == "NOTE") {
        sprite.drawLine(cx - 6, cy + 6, cx + 3, cy - 3, fg);
        sprite.drawLine(cx - 5, cy + 7, cx + 4, cy - 2, fg);
        sprite.fillTriangle(cx + 3, cy - 3, cx + 7, cy - 7, cx + 5, cy - 1, fg);
        return true;
    }
    // Trash
    if (icon == "🗑️" || icon == "CLEAR") {
        sprite.fillRect(cx - 8, cy - 7, 16, 3, fg);
        sprite.fillRect(cx - 2, cy - 10, 4, 3, fg);
        sprite.fillRect(cx - 6, cy - 4, 12, 13, fg);
        sprite.drawLine(cx - 2, cy - 1, cx - 2, cy + 6, bg);
        sprite.drawLine(cx + 2, cy - 1, cx + 2, cy + 6, bg);
        return true;
    }
    // Mail envelope
    if (icon == "📧" || icon == "MAIL") {
        sprite.drawRect(cx - 10, cy - 7, 20, 14, fg);
        sprite.drawLine(cx - 10, cy - 7, cx, cy + 1, fg);
        sprite.drawLine(cx, cy + 1, cx + 10, cy - 7, fg);
        return true;
    }
    // Calendar
    if (icon == "📅" || icon == "CAL") {
        sprite.drawRect(cx - 9, cy - 6, 18, 14, fg);
        sprite.fillRect(cx - 9, cy - 6, 18, 5, fg);
        sprite.fillRect(cx - 5, cy - 10, 3, 5, fg);
        sprite.fillRect(cx + 2, cy - 10, 3, 5, fg);
        return true;
    }
    // Team (two people)
    if (icon == "👥" || icon == "TEAM") {
        sprite.fillCircle(cx - 5, cy - 4, 4, fg);
        sprite.fillCircle(cx + 5, cy - 4, 4, fg);
        sprite.fillRect(cx - 11, cy + 2, 22, 6, fg);
        return true;
    }
    // Camera
    if (icon == "📷" || icon == "📸" || icon == "CAM" || icon == "SNAP") {
        sprite.fillRect(cx - 10, cy - 4, 20, 11, fg);
        sprite.fillRect(cx - 4, cy - 8, 8, 4, fg);
        sprite.drawCircle(cx, cy + 1, 4, bg);
        sprite.fillCircle(cx, cy + 1, 1, bg);
        return true;
    }
    // Video camera (OBS)
    if (icon == "🎥" || icon == "OBS") {
        sprite.fillRect(cx - 10, cy - 6, 14, 12, fg);
        sprite.fillTriangle(cx + 4, cy - 6, cx + 4, cy + 6, cx + 10, cy, fg);
        return true;
    }
    // Gamepad
    if (icon == "🎮" || icon == "GAME") {
        sprite.fillRoundRect(cx - 10, cy - 6, 20, 12, 4, fg);
        sprite.drawLine(cx - 6, cy - 2, cx - 6, cy + 2, bg);
        sprite.drawLine(cx - 8, cy, cx - 4, cy, bg);
        sprite.fillCircle(cx + 4, cy - 1, 1, bg);
        sprite.fillCircle(cx + 7, cy + 2, 1, bg);
        return true;
    }
    // Chat bubble
    if (icon == "💬" || icon == "CHAT") {
        sprite.fillRoundRect(cx - 10, cy - 8, 20, 12, 3, fg);
        sprite.fillTriangle(cx - 4, cy + 4, cx + 2, cy + 4, cx - 4, cy + 9, fg);
        sprite.drawLine(cx - 6, cy - 4, cx + 6, cy - 4, bg);
        sprite.drawLine(cx - 6, cy - 1, cx + 3, cy - 1, bg);
        return true;
    }
    // Music note
    if (icon == "🎵" || icon == "MUSIC") {
        sprite.fillCircle(cx - 5, cy + 5, 3, fg);
        sprite.fillCircle(cx + 5, cy + 6, 3, fg);
        sprite.drawLine(cx - 2, cy + 5, cx - 2, cy - 7, fg);
        sprite.drawLine(cx + 8, cy + 6, cx + 8, cy - 6, fg);
        sprite.drawLine(cx - 2, cy - 7, cx + 8, cy - 6, fg);
        return true;
    }
    // TV
    if (icon == "📺" || icon == "TV") {
        sprite.drawRect(cx - 10, cy - 4, 20, 12, fg);
        sprite.drawLine(cx - 3, cy - 4, cx - 7, cy - 10, fg);
        sprite.drawLine(cx + 3, cy - 4, cx + 7, cy - 10, fg);
        sprite.drawLine(cx - 4, cy + 8, cx + 4, cy + 8, fg);
        return true;
    }
    // Numbers hash
    if (icon == "🔢" || icon == "NUM") {
        sprite.drawLine(cx - 3, cy - 8, cx - 5, cy + 8, fg);
        sprite.drawLine(cx + 4, cy - 8, cx + 2, cy + 8, fg);
        sprite.drawLine(cx - 8, cy - 2, cx + 8, cy - 3, fg);
        sprite.drawLine(cx - 8, cy + 4, cx + 8, cy + 3, fg);
        return true;
    }
    // Gear (settings)
    if (icon == "⚙️" || icon == "SET") {
        for (int a = 0; a < 8; a++) {
            float t = a * 3.14159f / 4.0f;
            int x0 = cx + (int)(cos(t) * 6.0f);
            int y0 = cy + (int)(sin(t) * 6.0f);
            int x1 = cx + (int)(cos(t) * 9.0f);
            int y1 = cy + (int)(sin(t) * 9.0f);
            sprite.drawLine(x0, y0, x1, y1, fg);
        }
        sprite.drawCircle(cx, cy, 5, fg);
        sprite.fillCircle(cx, cy, 2, bg);
        return true;
    }
    // CPU chip
    if (icon == "🔥" || icon == "CPU") {
        sprite.drawRect(cx - 6, cy - 6, 12, 12, fg);
        sprite.fillRect(cx - 3, cy - 3, 6, 6, fg);
        for (int i = -1; i <= 1; i++) {
            sprite.drawLine(cx + i * 4, cy - 9, cx + i * 4, cy - 6, fg);
            sprite.drawLine(cx + i * 4, cy + 6, cx + i * 4, cy + 9, fg);
            sprite.drawLine(cx - 9, cy + i * 4, cx - 6, cy + i * 4, fg);
            sprite.drawLine(cx + 6, cy + i * 4, cx + 9, cy + i * 4, fg);
        }
        return true;
    }
    // RAM stick
    if (icon == "💾" || icon == "RAM") {
        sprite.fillRect(cx - 10, cy - 4, 20, 8, fg);
        sprite.fillRect(cx - 2, cy - 4, 4, 3, bg);
        for (int i = 0; i < 5; i++) {
            sprite.drawLine(cx - 8 + i * 4, cy + 4, cx - 8 + i * 4, cy + 7, fg);
        }
        return true;
    }
    // Restart circular arrow
    if (icon == "🔄" || icon == "RESTART") {
        sprite.drawCircle(cx, cy, 8, fg);
        sprite.fillTriangle(cx + 2, cy - 12, cx + 9, cy - 8, cx + 2, cy - 5, fg);
        return true;
    }
    // Power off
    if (icon == "🚫" || icon == "OFF") {
        sprite.drawCircle(cx, cy, 8, fg);
        sprite.drawLine(cx - 6, cy + 6, cx + 6, cy - 6, fg);
        return true;
    }
    // Key (SSH)
    if (icon == "SSH") {
        sprite.drawCircle(cx - 5, cy - 3, 4, fg);
        sprite.drawLine(cx - 1, cy - 3, cx + 9, cy - 3, fg);
        sprite.drawLine(cx + 5, cy - 3, cx + 5, cy, fg);
        sprite.drawLine(cx + 8, cy - 3, cx + 8, cy + 1, fg);
        return true;
    }
    return false;
}

// ===== Set Button State =====
void setButtonState(uint8_t index, uint8_t state) {
    if (index < BUTTON_COUNT) {
        buttons[index].state = state;
    }
}

// ===== Parse Color from Hex String =====
uint16_t parseColor(String colorHex) {
    if (colorHex.length() < 7 || colorHex[0] != '#') {
        return TFT_DARK_BG;
    }

    colorHex = colorHex.substring(1); // Remove #

    long color = strtol(colorHex.c_str(), NULL, 16);
    uint8_t r = (color >> 16) & 0xFF;
    uint8_t g = (color >> 8) & 0xFF;
    uint8_t b = color & 0xFF;

    return tft.color565(r, g, b);
}

String truncateText(const String& text, uint8_t maxLen) {
    if (text.length() <= maxLen) {
        return text;
    }
    if (maxLen <= 1) {
        return text.substring(0, maxLen);
    }
    return text.substring(0, maxLen - 1) + "~";
}

void scheduleButtonReset(uint8_t index, unsigned long delayMs) {
    buttonReset.index = index;
    buttonReset.resetAt = millis() + delayMs;
    buttonReset.active = true;
}

void processButtonResets() {
    if (!buttonReset.active) {
        return;
    }

    if ((long)(millis() - buttonReset.resetAt) >= 0) {
        if (buttonReset.index < BUTTON_COUNT) {
            setButtonState(buttonReset.index, 0);
            if (!anyOverlayActive()) {
                drawButton(buttonReset.index);
            }
        }
        buttonReset.active = false;
    }
}

void updateRunningIndicators() {
    // Keep running state static. Blinking redraws can look like display flicker on CYD panels.
}

// ===== Draw Status Bar =====
void drawStatusBar() {
    static bool lastWifiConnected = false;
    static bool lastServerAvailable = false;
    static bool lastBtActive = false;
    static bool lastBtLinked = false;
    static int lastCpuPercent = -1;
    static int lastRamPercent = -1;
    static String lastProfileName = "";
    static bool lastUpdateAvailable = false;

    if (statusBarDrawn &&
        lastWifiConnected == wifiConnected &&
        lastServerAvailable == serverAvailable &&
        lastBtActive == btActive() &&
        lastBtLinked == btLinked &&
        lastCpuPercent == cpuPercent &&
        lastRamPercent == ramPercent &&
        lastProfileName == currentProfileName &&
        lastUpdateAvailable == updateAvailable) {
        return;
    }

    lastWifiConnected = wifiConnected;
    lastServerAvailable = serverAvailable;
    lastBtActive = btActive();
    lastBtLinked = btLinked;
    lastCpuPercent = cpuPercent;
    lastRamPercent = ramPercent;
    lastProfileName = currentProfileName;
    lastUpdateAvailable = updateAvailable;
    statusBarDrawn = true;

    tft.fillRect(0, 0, SCREEN_WIDTH, STATUS_BAR_HEIGHT, deckBackgroundColor);
    // Hairline separator under the status strip
    tft.drawFastHLine(0, STATUS_BAR_HEIGHT - 1, SCREEN_WIDTH, UI_BORDER);

    uint16_t wifiColor = wifiConnected ? TFT_GREEN : TFT_RED;
    uint16_t serverColor = serverAvailable ? TFT_GREEN : (netUp() ? TFT_YELLOW : deckBackgroundColor);

    // Bluetooth transport: the first dot becomes the BLE link light (cyan when
    // a companion is connected, orange while the deck is advertising).
    if (btActive()) wifiColor = btLinked ? TFT_CYAN : TFT_ORANGE;

    tft.fillCircle(7, STATUS_BAR_HEIGHT / 2, 3, wifiColor);
    tft.fillCircle(18, STATUS_BAR_HEIGHT / 2, 3, serverColor);

    int nameX = 28;
    if (btActive()) {
        tft.setTextDatum(ML_DATUM);
        tft.setTextColor(btLinked ? TFT_CYAN : TFT_ORANGE, deckBackgroundColor);
        tft.drawString("BT", 25, STATUS_BAR_HEIGHT / 2 + 1, 1);
        nameX = 45;
    }

    tft.setTextColor(TFT_WHITE, deckBackgroundColor);
    tft.setTextDatum(ML_DATUM);
    tft.drawString(truncateText(currentProfileName, 14), nameX, STATUS_BAR_HEIGHT / 2 + 1, 1);

    // Visible HOME back button (tap anywhere on the status bar = home page)
    const int homeBtnW = 46;
    const int homeBtnX = SCREEN_WIDTH - 4 - homeBtnW;
    tft.fillRoundRect(homeBtnX, 1, homeBtnW, STATUS_BAR_HEIGHT - 3, 7, UI_CARD);
    tft.drawRoundRect(homeBtnX, 1, homeBtnW, STATUS_BAR_HEIGHT - 3, 7, TFT_CYAN);
    tft.setTextDatum(MR_DATUM);
    tft.setTextColor(TFT_CYAN, deckBackgroundColor);
    tft.drawString("< HOME", SCREEN_WIDTH - 6, STATUS_BAR_HEIGHT / 2 + 1, 1);

    if (netUp()) {
        String stats = String(cpuPercent) + "% " + String(ramPercent) + "%";
        tft.setTextDatum(MR_DATUM);
        tft.setTextColor(TFT_WHITE, deckBackgroundColor);
        tft.drawString(stats, homeBtnX - 6, STATUS_BAR_HEIGHT / 2 + 1, 1);

        // Orange up-arrow = newer firmware/app release available (see Studio)
        const int cy = STATUS_BAR_HEIGHT / 2;
        const int ax = homeBtnX - 46;
        if (updateAvailable) {
            tft.fillTriangle(ax, cy + 3, ax + 8, cy + 3, ax + 4, cy - 3, TFT_ORANGE);
        }
    }
}

