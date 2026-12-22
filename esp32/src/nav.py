"""Turn-by-turn directions sent by the phone app over BLE.

The board offers one writable characteristic; the app connects to it while
Google Maps is navigating. Messages form a byte stream that may be split
across writes: 0xA5, a type byte, the payload length (two bytes, little
endian), then the payload.

    T  UTF-8 text: "distance\\ninstruction\\narrival", already in screen capitals
    I  the turn arrow, NAV_ICON_SIZE square, 1 bit per pixel (MONO_HLSB)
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
ICON_BYTES = (NAV_ICON_SIZE + 7) // 8 * NAV_ICON_SIZE
_BUFFER_BYTES = 2048


def advertising_field(kind, value):
    return bytes((len(value) + 1, kind)) + value


class NavServer:
    def __init__(self, ble):
        self.ble = ble
        self.handle = None
        self.active = False
        # (distance, instruction, arrival); distance may be empty.
        self.text = ("", "", "")
        self.icon = None
        # True while the phone is gone but the last directions still show.
        self.lost = False
        self.lost_ms = 0
        self.revision = 0
        self._buffer = bytearray()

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
            self._buffer = bytearray()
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
        buffer = self._buffer + data
        while len(buffer) >= _HEADER:
            length = buffer[2] | (buffer[3] << 8)
            if buffer[0] != _MARKER or length > ICON_BYTES:
                buffer = bytearray()  # Out of step; wait for the next update.
                break
            if len(buffer) < _HEADER + length:
                break
            self._message(chr(buffer[1]), bytes(buffer[_HEADER:_HEADER + length]))
            buffer = buffer[_HEADER + length:]
        self._buffer = buffer

    def _message(self, kind, payload):
        if kind == "T":
            try:
                parts = payload.decode().split("\n")
            except UnicodeError:
                return
            if len(parts) != 3:
                return
            text = tuple(parts)
            if self.active and not self.lost and text == self.text:
                return
            self.text = text
            self.active = True
            self.lost = False
            self.revision += 1
        elif kind == "I":
            if len(payload) == ICON_BYTES and payload != self.icon:
                self.icon = payload
                self.revision += 1
        elif kind == "E":
            self._end()

    def _end(self):
        if not self.active and self.icon is None:
            return
        self.active = False
        self.lost = False
        self.icon = None
        self.text = ("", "", "")
        self.revision += 1
