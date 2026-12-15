"""Bluetooth LE bridge for NexusDeck.

The deck speaks HTTP over two GATT characteristics (Nordic UART Service):

    frame     : 0xA5 | len_lo len_hi | crc_lo crc_hi | payload[len]
    request   : "GET /api/health HTTP/1.0\\r\\n<headers>\\r\\n\\r\\n<body>"
    response  : "HTTP/1.0 200 OK\\r\\n<headers>\\r\\n\\r\\n<body>"
    resync    : payload "RESYNC" -> resend the previous response

So instead of writing every endpoint twice we run the request against the
local Flask app (Werkzeug test client, loopback = trusted by the API token
guard) and stream the answer back. Every Studio feature that works over WiFi
therefore works over Bluetooth with zero protocol drift.

The bridge runs in its own daemon thread with its own asyncio loop (bleak is
async). One request is handled at a time, exactly like the deck sends them.
"""

from __future__ import annotations

import asyncio
import threading
import time

SERVICE_UUID = '6E400001-B5A3-F393-E0A9-E50E24DCCA9E'
RX_UUID = '6E400002-B5A3-F393-E0A9-E50E24DCCA9E'   # central -> deck
TX_UUID = '6E400003-B5A3-F393-E0A9-E50E24DCCA9E'   # deck -> central

FRAME_START = 0xA5
FRAME_MAX = 16384
MAX_RESPONSE = 15000        # keep a frame inside the firmware's 16 KB buffer
CHUNK_PAUSE = 0.004         # pacing between BLE writes (back-pressure)


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE; must match btlink.h on the deck."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode_frame(payload: bytes) -> tuple[bytes, int]:
    length = len(payload)
    crc = crc16(payload)
    header = bytes((FRAME_START, length & 0xFF, (length >> 8) & 0xFF,
                    crc & 0xFF, (crc >> 8) & 0xFF))
    return header, length


def _reason(code: int) -> str:
    return {200: 'OK', 201: 'Created', 204: 'No Content', 400: 'Bad Request',
            401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found',
            409: 'Conflict', 429: 'Too Many Requests',
            500: 'Internal Server Error', 503: 'Service Unavailable'}.get(code, 'OK')


DECK_NAME = 'NaxusKey'


class BleBridge:
    """Connects to the deck as a BLE central and answers its HTTP requests."""

    def __init__(self, app, device_prefix: str = DECK_NAME, logger=print):
        self.app = app
        self.device_prefix = device_prefix
        self.log = logger

        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._running = False
        self._stop_event: asyncio.Event | None = None
        self._queue: asyncio.Queue | None = None
        self._last_response: bytes = b''

        self._lock = threading.Lock()
        self._rx = bytearray()
        self._need = 0
        self._state = {
            'enabled': False,
            'connected': False,
            'phase': 'idle',
            'device': '',
            'address': '',
            'fw_tag': '',
            'last_rtt_ms': 0.0,
            'last_send_ms': 0.0,
            'mtu': 0,
            'chunk_size': 20,
            'requests': 0,
            'errors': 0,
            'last_error': '',
            'connected_since': 0.0,
        }

    # ------------------------------------------------------------------ state
    def _set(self, **kwargs):
        with self._lock:
            self._state.update(kwargs)

    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
        state['enabled'] = self._running
        return state

    # ------------------------------------------------------------------ public
    def start(self) -> bool:
        if self._running:
            return True
        try:
            import bleak  # noqa: F401  (fail fast if the dependency is missing)
        except Exception as error:                       # pragma: no cover
            self._set(last_error=f'bleak missing: {error}', phase='unavailable')
            return False
        self._running = True
        self._set(phase='starting', last_error='', connected=False)
        self._thread = threading.Thread(target=self._thread_main,
                                        name='nexusdeck-ble', daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        loop = self._loop
        event = self._stop_event
        if loop and event and loop.is_running():
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:
                pass
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=8)
        self._thread = None
        self._loop = None
        self._set(enabled=False, connected=False, phase='stopped', device='')
        self.log('[BT] bridge stopped')

    # ------------------------------------------------------------------ thread
    def _thread_main(self):
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._serve())
        except Exception as error:                       # pragma: no cover
            self._set(last_error=f'{type(error).__name__}: {error}', phase='error')
            self.log(f'[BT] bridge crashed: {error}')
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self._set(connected=False, phase='stopped', enabled=False)

    async def _serve(self):
        from bleak import BleakClient, BleakScanner

        self._stop_event = asyncio.Event()
        self._queue = asyncio.Queue()
        self._set(phase='scanning', enabled=True)
        self.log('[BT] scanning for the deck...')

        while self._running:
            try:
                device = await BleakScanner.find_device_by_filter(
                    self._match, timeout=6.0)
                if device is None:
                    self._set(phase='scanning')
                    await asyncio.sleep(1.5)
                    continue

                self._set(phase='connecting', device=device.name or DECK_NAME,
                          address=device.address)
                self.log(f'[BT] connecting to {device.name or device.address}')
                async with BleakClient(device, timeout=20) as client:
                    self._rx.clear()
                    self._need = 0
                    await client.start_notify(TX_UUID, self._on_notify)
                    self._set(connected=True, phase='connected',
                              connected_since=time.time(), last_error='')
                    self.log('[BT] deck connected')
                    pump = asyncio.ensure_future(self._pump(client))
                    while self._running and client.is_connected:
                        await asyncio.sleep(0.2)
                    pump.cancel()
                    try:
                        await pump
                    except (asyncio.CancelledError, Exception):
                        pass
                    self._set(connected=False, phase='disconnected')
                    self.log('[BT] deck disconnected')
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self._set(connected=False, phase='error',
                          last_error=f'{type(error).__name__}: {error}',
                          errors=self.status().get('errors', 0) + 1)
                self.log(f'[BT] link error: {error}')
                await asyncio.sleep(3)
            if not self._running:
                break
            await asyncio.sleep(1)

    @staticmethod
    def _match(device, adv) -> bool:
        name = (adv.local_name or device.name or '')
        # NaxusKey is the current name; NexusDeck-xxxx keeps older firmware
        # (and already-flashed units) connectable.
        if name.startswith(DECK_NAME) or name.startswith('NexusDeck'):
            return True
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        return SERVICE_UUID.lower() in uuids

    # ------------------------------------------------------------------ frames
    def _on_notify(self, _char, data: bytearray):
        """Reassemble length-prefixed frames coming from the deck."""
        for byte in bytes(data):
            if not self._rx and byte != FRAME_START:
                continue
            self._rx.append(byte)
            if len(self._rx) == 5:
                self._need = self._rx[1] | (self._rx[2] << 8)
                if self._need > FRAME_MAX:
                    self._rx.clear()
                    self._need = 0
                    continue
                if self._need == 0:
                    self._rx.clear()
                    continue
            if len(self._rx) >= 5 and self._need and len(self._rx) == 5 + self._need:
                payload = bytes(self._rx[5:])
                expected = self._rx[3] | (self._rx[4] << 8)
                self._rx.clear()
                self._need = 0
                if crc16(payload) != expected:
                    self.log('[BT] checksum mismatch, dropping frame')
                    continue
                if self._queue is not None:
                    self._queue.put_nowait(payload)

    async def _pump(self, client):
        while self._running and client.is_connected and self._queue is not None:
            payload = await self._queue.get()
            try:
                await self._process(client, payload)
            except Exception as error:
                self._set(last_error=f'{type(error).__name__}: {error}',
                          errors=self.status().get('errors', 0) + 1)
                self.log(f'[BT] request failed: {error}')

    async def _process(self, client, payload: bytes):
        if payload == b'RESYNC':
            if self._last_response:
                await self._send(client, self._last_response)
            return

        started = time.perf_counter()
        response = await asyncio.to_thread(self._dispatch, payload)
        elapsed = (time.perf_counter() - started) * 1000.0
        self._last_response = response
        send_started = time.perf_counter()
        await self._send(client, response)
        send_ms = (time.perf_counter() - send_started) * 1000.0
        self._set(last_rtt_ms=round(elapsed, 1),
                  last_send_ms=round(send_ms, 1),
                  requests=self.status().get('requests', 0) + 1)
        try:
            first = payload.split(b'\r\n', 1)[0].decode('utf-8', 'replace')
        except Exception:
            first = '?'
        self.log(f'[BT] {first} resp={len(response)}B dispatch={elapsed:.0f}ms send={send_ms:.0f}ms')

    async def _send(self, client, text: bytes):
        header, length = encode_frame(text)
        try:
            mtu = int(getattr(client, 'mtu_size', 23) or 23)
        except Exception:
            mtu = 23
        chunk = max(20, min(240, mtu - 3))
        # Ask the characteristic for the real "write without response" limit.
        # On Windows client.mtu_size can still report the 23-byte default while
        # the connection actually negotiated a much larger ATT MTU; sending
        # 20-byte slices in that case multiplies the number of WinRT GATT
        # round-trips and turns a 1.5 KB profile reply into a multi-second
        # stall that freezes the deck's touch loop.
        try:
            rx_char = client.services.get_characteristic(RX_UUID)
            char_limit = int(getattr(rx_char, 'max_write_without_response_size', 0) or 0)
            if char_limit >= 20:
                chunk = max(20, min(240, char_limit))
        except Exception:
            pass
        chunk = int(chunk)
        started = time.perf_counter()
        try:
            await client.write_gatt_char(RX_UUID, header, response=False)
            offset = 0
            while offset < length:
                piece = text[offset:offset + chunk]
                await client.write_gatt_char(RX_UUID, piece, response=False)
                offset += len(piece)
                await asyncio.sleep(CHUNK_PAUSE)
        except Exception as error:
            self._set(connected=False, last_error=f'write: {error}')
            raise
        finally:
            elapsed = (time.perf_counter() - started) * 1000.0
            self._set(mtu=mtu, chunk_size=chunk, last_send_ms=round(elapsed, 1))

    # ------------------------------------------------------------------ request
    def _dispatch(self, payload: bytes) -> bytes:
        """Run the tunneled HTTP request against the local Flask app."""
        text = payload.decode('utf-8', 'replace')
        head, _, body = text.partition('\r\n\r\n')
        lines = head.split('\r\n')
        try:
            method, path, _proto = (lines[0].split(' ', 2) + ['', '', ''])[:3]
        except ValueError:
            return self._error_response(400, 'Bad request line')

        headers = {}
        for line in lines[1:]:
            if ':' in line:
                key, value = line.split(':', 1)
                # Framing headers are the transport's business; Werkzeug builds
                # its own from the actual body length.
                if key.strip().lower() in ('content-length', 'host', 'connection'):
                    continue
                headers[key.strip()] = value.strip()
        fw = headers.get('X-Deck-FW', '')
        if fw and fw != self.status().get('fw_tag'):
            self._set(fw_tag=fw)

        try:
            client = self.app.test_client()
            result = client.open(path=path, method=method or 'GET',
                                 headers=headers, data=body)
            status = result.status_code
            payload_out = result.get_data()
            out_headers = []
            for key, value in result.headers.items():
                if key.lower() in ('content-length', 'transfer-encoding', 'connection'):
                    continue
                # The tunnel's "remote" address is loopback, so the LAN hint
                # would make the deck rewrite its WiFi server IP to 127.0.0.1.
                if key.lower() == 'x-server-ip':
                    continue
                out_headers.append(f'{key}: {value}')
        except Exception as error:
            self._set(errors=self.status().get('errors', 0) + 1)
            return self._error_response(500, f'bridge: {error}')

        if len(payload_out) > MAX_RESPONSE:
            payload_out = payload_out[:MAX_RESPONSE]

        # Echo the deck's request id so it can tell this reply apart from one
        # belonging to a request it already gave up on (a slow endpoint used to
        # shift every following reply by one).
        req_id = ''
        for key, value in headers.items():
            if key.lower() == 'x-deck-req':
                req_id = value
                break
        if req_id:
            out_headers.insert(0, f'X-Deck-Req: {req_id}')

        head_text = f'HTTP/1.0 {status} {_reason(status)}\r\n'
        head_text += '\r\n'.join(out_headers)
        head_text += '\r\n\r\n'
        return head_text.encode('utf-8') + payload_out

    @staticmethod
    def _error_response(code: int, message: str) -> bytes:
        body = ('{"success": false, "error": "%s"}' % message.replace('"', "'")).encode()
        head = (f'HTTP/1.0 {code} {_reason(code)}\r\n'
                'Content-Type: application/json\r\n\r\n').encode()
        return head + body
