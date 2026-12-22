"""Turn-by-turn directions sent by the phone app over BLE.

The board offers one writable characteristic; the app connects to it while
Google Maps is navigating. Messages form a byte stream that may be split
across writes: 0xA5, a type byte, the payload length (two bytes, little
endian), then the payload.

    T  UTF-8 text: "distance\\ninstruction\\narrival\\nprogress", progress in
       thousandths of the route, or empty
    I  the turn arrow, NAV_ICON_SIZE square, 4 bits per pixel (GS4_HMSB);
       it is shown together with the next T
    E  navigation ended (empty)

The BLE callback only stores what arrived; the main loop draws it and
notices changes through `revision`. No pairing: anything in radio range can
connect and put text on the screen.
"""

import bluetooth
import time
from config import (
    NAV_ADVERTISE_INTERVAL_US,
    NAV_DEVICE_NAME,
    NAV_ICON_SIZE,
    NAV_LOST_TIMEOUT_MS,
    NAV_MTU,
    NAV_SERVICE_UUID,
    NAV_WRITE_UUID,
)

_IRQ_CENTRAL_CONNECT = 1
_IRQ_CENTRAL_DISCONNECT = 2
_IRQ_GATTS_WRITE = 3
_FLAG_WRITE = 0x0008

_MARKER = 0xA5
_HEADER = 4
ICON_BYTES = (NAV_ICON_SIZE + 1) // 2 * NAV_ICON_SIZE
# Writes wait here until the callback runs, which drains it.
_BUFFER_BYTES = 1024


def advertising_field(kind, value):
    return bytes((len(value) + 1, kind)) + value


class NavServer:
    def __init__(self, ble):
        self.ble = ble
        self.handle = None
        self.active = False
        # (distance, instruction, arrival, progress); distance may be empty,
        # progress is 0-1000 or None.
        self.text = ("", "", "", None)
        # The shown arrow (None before the first) and the one waiting for its
        # text live in two buffers that swap; icon_version counts changes.
        self.icon = None
        self.icon_version = 0
        self._icons = (bytearray(ICON_BYTES), bytearray(ICON_BYTES))
        self._next_icon = None
        # True while the phone is gone but the last directions still show.
        self.lost = False
        self.lost_ms = 0
        self.revision = 0
        # Where a message is put together, and how much of it has arrived.
        self._message_bytes = bytearray(_HEADER + ICON_BYTES)
        self._view = memoryview(self._message_bytes)
        self._filled = 0

    def start(self):
        """Register the service and advertise. Call before the sensor scan."""
        service = bluetooth.UUID(NAV_SERVICE_UUID)
        ((self.handle,),) = self.ble.gatts_register_services(
            ((service, ((bluetooth.UUID(NAV_WRITE_UUID), _FLAG_WRITE),)),)
        )
        # Append mode: writes that arrive before the callback runs are kept.
        self.ble.gatts_set_buffer(self.handle, _BUFFER_BYTES, True)
        self.ble.config(mtu=NAV_MTU)
        self._advertise()

    def _advertise(self):
        uuid = bytes.fromhex(NAV_SERVICE_UUID.replace("-", ""))
        try:
            self.ble.gap_advertise(
                NAV_ADVERTISE_INTERVAL_US,
                adv_data=advertising_field(0x01, b"\x06")
                + advertising_field(0x07, bytes(reversed(uuid))),
                resp_data=advertising_field(0x09, NAV_DEVICE_NAME.encode()),
            )
        except OSError as exc:
            print("Navigation advertising failed:", exc)

    def maintain(self):
        """Drop the directions if the phone stays away; call from the main loop."""
        if self.lost and time.ticks_diff(time.ticks_ms(), self.lost_ms) >= NAV_LOST_TIMEOUT_MS:
            self._end()

    def irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            self._filled = 0
            print("Phone connected.")
        elif event == _IRQ_CENTRAL_DISCONNECT:
            print("Phone disconnected.")
            if self.active:
                self.lost = True
                self.lost_ms = time.ticks_ms()
                self.revision += 1
            self._advertise()
        elif event == _IRQ_GATTS_WRITE:
            _, handle = data
            if handle == self.handle:
                self.receive(self.ble.gatts_read(handle))

    def receive(self, data):
        buffer = self._message_bytes
        view = self._view
        data = memoryview(data)
        position = 0
        while position < len(data):
            wanted = _HEADER
            if self._filled >= _HEADER:
                wanted += buffer[2] | (buffer[3] << 8)
            count = min(wanted - self._filled, len(data) - position)
            view[self._filled:self._filled + count] = data[position:position + count]
            self._filled += count
            position += count
            if self._filled < _HEADER:
                continue
            length = buffer[2] | (buffer[3] << 8)
            if buffer[0] != _MARKER or length > ICON_BYTES:
                self._filled = 0  # Out of step; wait for the next update.
                return
            if self._filled == _HEADER + length:
                self._filled = 0
                self._message(chr(buffer[1]), view[_HEADER:_HEADER + length])

    def _message(self, kind, payload):
        if kind == "T":
            try:
                parts = str(bytes(payload), "utf-8").split("\n")
            except UnicodeError:
                return
            if len(parts) != 4:
                return
            progress = None
            if parts[3].isdigit():
                progress = min(int(parts[3]), 1000)
            text = (parts[0], parts[1], parts[2], progress)
            new_icon = self._next_icon is not None and (
                self.icon is None or self._next_icon != self.icon
            )
            if self.active and not self.lost and text == self.text and not new_icon:
                return
            if new_icon:
                self.icon = self._next_icon
                self.icon_version += 1
            self._next_icon = None
            self.text = text
            self.active = True
            self.lost = False
            self.revision += 1
        elif kind == "I":
            if len(payload) == ICON_BYTES:
                # Into whichever buffer is not on screen.
                spare = self._icons[1] if self.icon is self._icons[0] else self._icons[0]
                spare[:] = payload
                self._next_icon = spare
        elif kind == "E":
            self._end()

    def _end(self):
        self._next_icon = None
        if not self.active and self.icon is None:
            return
        self.active = False
        self.lost = False
        self.icon = None
        self._next_icon = None
        self.text = ("", "", "", None)
        self.revision += 1
