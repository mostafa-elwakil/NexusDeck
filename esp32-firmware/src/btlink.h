// btlink.h - Bluetooth LE control link for NexusDeck
//
// The deck is the BLE peripheral; the companion app (Python / bleak) is the
// central. Instead of inventing a second protocol, both directions carry the
// SAME HTTP request/response text the WiFi transport uses, so every existing
// endpoint keeps working unchanged.
//
//   frame     : 0xA5 | len_lo len_hi | crc_lo crc_hi | payload[len]
//   request   : "GET /api/health HTTP/1.0\r\n<hdrs>\r\n<body>"
//   response  : "HTTP/1.0 200 OK\r\n<hdrs>\r\n<body>"
//   resync    : payload "RESYNC" (the deck saw a torn frame, resend the bytes)
//
// Characteristics use the Nordic UART Service UUIDs so any BLE tool
// (nRF Connect, bleak, Web Bluetooth) can talk to the deck for diagnostics.
//
// Memory: one static 16 KB receive buffer is allocated while Bluetooth
// transport is enabled (nothing is allocated when the user picked WiFi).

#pragma once

#include <Arduino.h>
#include <NimBLEDevice.h>

namespace btlink {

static const char* kServiceUuid = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E";
static const char* kRxUuid      = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E";  // central -> deck
static const char* kTxUuid      = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E";  // deck -> central

static const uint8_t  kFrameStart = 0xA5;
static const uint16_t kFrameMax   = 16384;   // payload bytes
static const uint16_t kRxCapacity = kFrameMax + 8;

static bool                   s_started = false;
static NimBLEServer*          s_server = nullptr;
static NimBLECharacteristic*  s_tx = nullptr;
static NimBLECharacteristic*  s_rx = nullptr;

static uint8_t                s_buf[kRxCapacity];
static volatile uint16_t      s_have = 0;      // bytes held in s_buf
static volatile uint16_t      s_need = 0;      // payload bytes expected (0 = header pending)
static volatile uint16_t      s_frameLen = 0;  // payload bytes of the frame in s_buf
static volatile bool          s_respReady = false;
static volatile uint32_t      s_lastWriteMs = 0;
static String                 s_fwTag = "nexusdeck";
static uint32_t               s_reconnects = 0;

inline void setFwTag(const char* tag) { s_fwTag = tag ? tag : ""; }

// CRC-16/CCITT-FALSE over the payload. A plain additive checksum lets two
// bytes swapped in transit go unnoticed, which is easy to hit with BLE.
inline uint16_t crc16(const uint8_t* data, uint16_t len) {
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t bit = 0; bit < 8; bit++) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

inline void resetInbox() {
    s_have = 0;
    s_need = 0;
    s_frameLen = 0;
    s_respReady = false;
}

// Replies are tagged with the request id (X-Deck-Req) they answer. A reply for
// a request the deck already gave up on must not be handed to the next caller:
// one slow endpoint (/api/home-info) used to shift every following reply by one
// - the health body ended up parsed as the profile and the deck fought a
// garbage state until the link resynced. Untagged replies (older companion) are
// still accepted.
inline bool frameMatchesSeq(uint32_t seq) {
    if (!s_respReady || s_frameLen < 12) return true;
    const uint8_t* p = s_buf + 5;
    uint16_t len = s_frameLen;
    char want[12];
    int wlen = snprintf(want, sizeof(want), "%lu", (unsigned long)seq);
    bool tagged = false;
    for (uint16_t i = 0; (uint16_t)(i + 11) < len; i++) {
        if (memcmp(p + i, "X-Deck-Req:", 11) != 0) continue;
        tagged = true;
        uint16_t j = (uint16_t)(i + 11);
        while (j < len && p[j] == ' ') j++;
        if ((uint16_t)(j + wlen) <= len && memcmp(p + j, want, (size_t)wlen) == 0) {
            return true;
        }
    }
    return !tagged;
}

// Called from the BLE task for every write on the RX characteristic.
// The completed frame is left in s_buf and owned by the app task until the
// next resetInbox(), so nothing is copied across task boundaries.
inline void feed(const uint8_t* data, uint16_t len) {
    s_lastWriteMs = millis();
    for (uint16_t i = 0; i < len; i++) {
        uint8_t b = data[i];
        if (s_respReady) continue;                            // consumer has not read it yet
        uint16_t have = s_have;
        if (have == 0 && b != kFrameStart) continue;          // resync on noise
        if (have >= kRxCapacity) { resetInbox(); continue; }

        s_buf[have++] = b;
        s_have = have;

        if (have == 5) {
            uint16_t need = (uint16_t)s_buf[1] | ((uint16_t)s_buf[2] << 8);
            if (need > kFrameMax) { resetInbox(); continue; }
            s_need = need;
            if (need == 0) {
                // Zero-length payload: a valid (empty) response.
                s_frameLen = 0;
                s_respReady = true;
            }
        } else if (have >= 5 && have == (uint16_t)(5 + s_need)) {
            uint16_t want = (uint16_t)s_buf[3] | ((uint16_t)s_buf[4] << 8);
            uint16_t got  = crc16(s_buf + 5, s_need);
            if (want == got) {
                s_frameLen = s_need;
                s_respReady = true;
            } else {
                s_have = 0;
                s_need = 0;
            }
        }
    }
}

class RxCallbacks : public NimBLECharacteristicCallbacks {
    void onWrite(NimBLECharacteristic* chr) override {
        if (!chr) return;
        // No logging here: this runs in the BLE host callback context and a
        // Serial.printf per chunk directly slows down the notification stream.
        NimBLEAttValue value = chr->getValue();
        feed(value.data(), (uint16_t)value.length());
    }
};

static RxCallbacks s_rxCallbacks;

// Ask the central for a short connection interval + large LL packets as soon
// as it connects. Without this the link can sit on a slow interval where each
// 240-byte reply chunk takes hundreds of ms to arrive: a 1.5 KB profile then
// needs several seconds, blowing the request timeout and freezing the deck.
class ServerCallbacks : public NimBLEServerCallbacks {
    void onConnect(NimBLEServer* pServer, ble_gap_conn_desc* desc) override {
        if (!pServer || !desc) return;
        Serial.printf("BTDBG connected handle=%u itvl=%u mtu=%u\n",
                      (unsigned)desc->conn_handle, (unsigned)desc->conn_itvl,
                      (unsigned)ble_att_mtu(desc->conn_handle));
        pServer->updateConnParams(desc->conn_handle, 6, 12, 0, 400);
        pServer->setDataLen(desc->conn_handle, 251);
    }
    void onDisconnect(NimBLEServer* pServer, ble_gap_conn_desc* desc) override {
        (void)pServer; (void)desc;
        Serial.println("BTDBG disconnected");
    }
};

static ServerCallbacks s_serverCallbacks;

inline bool connected() {
    return s_started && s_server && s_server->getConnectedCount() > 0;
}

inline bool enabled() { return s_started; }

// Send one framed payload over notifications. The slice size follows the MTU
// the phone/PC actually negotiated (falls back to 20 bytes = the BLE minimum),
// because a notification longer than MTU-3 is silently dropped by the stack.
//
// Pacing matters: this NimBLE build's notify() returns void, so a chunk the
// controller cannot queue is dropped without any error. At the old 2 ms pace
// (~90 KB/s) a profile-sized reply always lost its tail, the deck then waited
// out its whole request timeout and the UI froze for seconds on every sync.
// 8 ms per 180-byte slice is ~22 KB/s, comfortably inside what a Windows
// central sustains (measured: full sync dropped from 3-6 s to ~0.3 s).
inline bool sendFrame(const char* payload, uint16_t len) {
    if (!connected() || !s_tx) return false;

    uint16_t chunk = 20;
    uint16_t peerMtu = 0;
    if (s_server->getConnectedCount() > 0) {
        NimBLEConnInfo peer = s_server->getPeerInfo(0);
        peerMtu = s_server->getPeerMTU(peer.getConnHandle());
        if (peerMtu > 23) chunk = (uint16_t)(peerMtu - 3);
    }
    if (chunk < 20) chunk = 20;
    // NimBLE can notify up to ATT_MTU-3 (244 with the 247 MTU we request).
    // Bigger chunks mean fewer notifications/connection events per reply.
    if (chunk > 244) chunk = 244;
    static uint16_t lastLoggedMtu = 0;
    static uint16_t lastLoggedItvl = 0;
    uint16_t peerItvl = 0;
    if (s_server->getConnectedCount() > 0) {
        NimBLEConnInfo peer = s_server->getPeerInfo(0);
        peerItvl = peer.getConnInterval();
    }
    if (peerMtu != lastLoggedMtu || peerItvl != lastLoggedItvl) {
        lastLoggedMtu = peerMtu;
        lastLoggedItvl = peerItvl;
        Serial.printf("BTDBG peerMtu=%u chunk=%u itvl=%u\n", peerMtu, chunk, peerItvl);
    }

    uint16_t crc = crc16((const uint8_t*)payload, len);
    uint16_t sent = 0;
    uint8_t head[5] = {kFrameStart, (uint8_t)(len & 0xFF), (uint8_t)(len >> 8),
                       (uint8_t)(crc & 0xFF), (uint8_t)(crc >> 8)};

    s_tx->notify(head, 5);
    delay(8);
    while (sent < len) {
        uint16_t slice = (uint16_t)(len - sent);
        if (slice > chunk) slice = chunk;
        s_tx->notify((uint8_t*)(payload + sent), slice);
        sent += slice;
        delay(8);
        if (!connected()) return false;
    }
    return true;
}

inline void begin(const char* name) {
    if (s_started) return;
    NimBLEDevice::init(name);
    NimBLEDevice::setMTU(247);
    s_server = NimBLEDevice::createServer();
    s_server->setCallbacks(&s_serverCallbacks);
    NimBLEService* svc = s_server->createService(kServiceUuid);
    s_rx = svc->createCharacteristic(kRxUuid, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
    s_rx->setCallbacks(&s_rxCallbacks);
    s_tx = svc->createCharacteristic(kTxUuid, NIMBLE_PROPERTY::NOTIFY);
    svc->start();

    NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
    // The advertised name is what Windows / phones list during pairing, and
    // some scanners only look at the primary packet (no scan request). Keep
    // the primary packet small - flags + complete name, 13 bytes - and put the
    // 128-bit service UUID + the name again in the scan response (28 bytes),
    // so active scanners (bleak, nRF Connect) still match either one.
    // NimBLE's high-level builder pushed the name into the scan response once
    // the preferred-interval field took 6 extra bytes; keeping custom packets
    // avoids that. NimBLEDevice::init() has already waited for host sync here,
    // so the HCI set-adv-data calls are accepted.
    NimBLEDevice::setDeviceName(name);
    NimBLEAdvertisementData advData;
    advData.setFlags(BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP);
    advData.setName(name);
    adv->setAdvertisementData(advData);
    NimBLEAdvertisementData scanData;
    scanData.setCompleteServices(NimBLEUUID(kServiceUuid));
    scanData.setName(name);
    adv->setScanResponseData(scanData);
    adv->setScanResponse(true);
    NimBLEDevice::startAdvertising();
    s_started = true;
    resetInbox();
}

inline bool advertising() {
    if (!s_started) return false;
    NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
    return adv && adv->isAdvertising();
}

inline void end() {
    if (!s_started) return;
    NimBLEDevice::deinit(true);
    s_started = false;
    s_server = nullptr;
    s_tx = nullptr;
    s_rx = nullptr;
    resetInbox();
}

// Keep advertising alive: NimBLE stops advertising after a peer disconnects.
inline void loop() {
    if (!s_started) return;
    static uint32_t lastCheck = 0;
    if (millis() - lastCheck < 500) return;
    lastCheck = millis();
    if (s_server->getConnectedCount() == 0) {
        if (!NimBLEDevice::getAdvertising()->isAdvertising()) {
            NimBLEDevice::startAdvertising();
            s_reconnects++;
        }
    }
}

inline uint32_t reconnectCount() { return s_reconnects; }

// Perform one HTTP request over the link. Returns the status code, -1 on
// timeout, -2 when the link is down.
inline int httpRequest(const String& method, const String& path,
                       const String& headers, const String& body,
                       String& outHeaders, String& outBody, uint16_t timeoutMs) {
    if (!connected()) return -2;

    static uint32_t s_reqSeq = 0;
    const uint32_t seq = ++s_reqSeq;

    String req;
    req.reserve(160 + headers.length() + body.length());
    req += method;
    req += ' ';
    req += path;
    req += " HTTP/1.0\r\n";
    req += headers;
    req += "X-Deck-FW: ";
    req += s_fwTag;
    req += "\r\nX-Deck-Req: ";
    req += String(seq);
    req += "\r\nContent-Length: ";
    req += String(body.length());
    req += "\r\n\r\n";
    req += body;

    uint32_t deadline = millis() + timeoutMs;
    uint8_t attempt = 0;
    uint32_t reqStart = millis();
    uint32_t sendDone = reqStart;

    Serial.printf("BTDBG req %s %s len=%u\n", method.c_str(), path.c_str(),
                  (unsigned)req.length());

    while ((int32_t)(deadline - millis()) > 0 && attempt < 3) {
        resetInbox();

        if (!sendFrame(req.c_str(), (uint16_t)req.length())) {
            delay(20);
            if (!connected()) return -2;
            attempt++;
            continue;
        }
        sendDone = millis();

        bool matched = false;
        for (;;) {
            while (!s_respReady) {
                if (!connected()) return -2;
                if ((int32_t)(deadline - millis()) <= 0) break;
                delay(2);
            }
            if (!s_respReady) break;
            if (frameMatchesSeq(seq)) {
                matched = true;
                break;
            }
            // Reply to a request we already abandoned: drop it and keep
            // waiting for the answer that belongs to this one.
            Serial.printf("BTDBG dropped stale reply for %s\n", path.c_str());
            resetInbox();
        }
        if (matched) break;

        // Ask the peer to resend the last response, then wait again.
        const char* resync = "RESYNC";
        Serial.printf("BTDBG timeout %s attempt=%u after %lums\n",
                      path.c_str(), (unsigned)attempt,
                      (unsigned long)(millis() - reqStart));
        sendFrame(resync, 6);
        attempt++;
        continue;
    }
    if (!s_respReady) return -1;
    Serial.printf("BTDBG ok %s send=%lums wait=%lums frameLen=%u attempts=%u\n",
                  path.c_str(), (unsigned long)(sendDone - reqStart),
                  (unsigned long)(millis() - sendDone), (unsigned)s_frameLen,
                  (unsigned)attempt);

    // Copy the frame out of the shared buffer while the BLE task is parked.
    uint16_t frameLen = s_frameLen;
    String raw;
    raw.reserve(frameLen + 1);
    for (uint16_t i = 0; i < frameLen; i++) raw += (char)s_buf[5 + i];
    resetInbox();

    // Split "HTTP/1.0 <code> <reason>\r\n<headers>\r\n\r\n<body>".
    int lineEnd = raw.indexOf("\r\n");
    if (lineEnd < 0) return -1;
    String statusLine = raw.substring(0, lineEnd);
    int sp1 = statusLine.indexOf(' ');
    int status = -1;
    if (sp1 > 0) status = statusLine.substring(sp1 + 1).toInt();

    int bodyStart = raw.indexOf("\r\n\r\n");
    if (bodyStart >= 0) {
        outHeaders = raw.substring(lineEnd + 2, bodyStart);
        outBody = raw.substring(bodyStart + 4);
    } else {
        outHeaders = raw.substring(lineEnd + 2);
        outBody = "";
    }
    return status;
}

}  // namespace btlink
