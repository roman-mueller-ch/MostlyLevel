"""Turn-by-turn directions: the phone's messages and the NAV page."""

import fakehw
import pytest
from support.golden import assert_matches_golden
from test_app_flow import go_live, step, tap

HANDLE = 40
ICON_BYTES = 1152


def frame(kind, payload=b""):
    return bytes((0xA5, ord(kind))) + len(payload).to_bytes(2, "little") + payload


def text_frame(distance, instruction, arrival):
    return frame("T", "\n".join((distance, instruction, arrival)).encode())


def arrow():
    """An upward arrow, 96 px square, 1 bit per pixel."""
    data = bytearray(ICON_BYTES)
    for y in range(96):
        half = (y - 8) if 8 <= y < 44 else 6 if 44 <= y < 90 else -1
        for x in range(48 - half, 48 + half):
            data[y * 12 + x // 8] |= 0x80 >> (x % 8)
    return bytes(data)


class Phone:
    def __init__(self):
        self.ble = fakehw.ble

    def connect(self):
        self.ble.handler(1, (7, 0, b"\x00" * 6))

    def disconnect(self):
        self.ble.handler(2, (7, 0, b"\x00" * 6))

    def send(self, data, chunk=244):
        for start in range(0, len(data), chunk):
            self.ble.written[HANDLE] = data[start:start + chunk]
            self.ble.handler(3, (7, HANDLE))


def start_route(app, clock, distance="200 M", instruction="TURN RIGHT ONTO BAHNHOFSTRASSE"):
    phone = Phone()
    phone.connect()
    phone.send(frame("I", arrow()) + text_frame(distance, instruction, "ARRIVE 18:27"))
    step(app, clock)
    return phone


def test_offers_the_service_and_advertises_again_after_the_phone_leaves(app, fake_clock):
    def advertisements():
        return [call for call in fakehw.ble.calls if call[0] == "advertise"]

    assert len(advertisements()) == 1
    assert len(advertisements()[0][2]) <= 31
    step(app, fake_clock)
    Phone().disconnect()
    assert len(advertisements()) == 2


@pytest.mark.parametrize("chunk", (1, 20, 244, 2000))
def test_messages_may_be_split_anywhere(app, chunk):
    Phone().send(frame("I", arrow()) + text_frame("80 M", "KEEP LEFT", "18:27"), chunk)
    assert app.navigation.text == ("80 M", "KEEP LEFT", "18:27")
    assert app.navigation.icon == arrow()


def test_frame_as_the_phone_builds_it(app):
    """The same bytes as in the app's NavFormatTest.kt."""
    Phone().send(bytes.fromhex("a5540d00 323030204d 0a c39c42 0a 31383a".replace(" ", "")))
    assert app.navigation.text == ("200 M", "ÜB", "18:")


JUNK = (b"\x00\x01\x02\x03\x04", b"\xa5T\xff\xff", frame("T", b"\xff\n\n"))


@pytest.mark.parametrize("junk", JUNK)
def test_bad_input_is_dropped_and_the_next_message_works(app, junk):
    phone = Phone()
    phone.send(junk)
    assert not app.navigation.active
    phone.send(text_frame("", "HEAD NORTH", ""))
    assert app.navigation.active


def test_route_takes_over_the_screen_and_gives_it_back(app, fake_clock, panel, request):
    go_live(app, fake_clock)
    app.active_screen = 1
    app.draw_dashboard(app.sensor.latest, "LIVE")
    before = list(panel.pixels)

    phone = start_route(app, fake_clock)
    assert app.active_screen == app.NAV_SCREEN
    assert_matches_golden(request, "nav_turn", panel.pixels)

    phone.send(frame("E"))
    step(app, fake_clock)
    assert app.active_screen == 1
    assert list(panel.pixels) == before


def test_without_distance_and_sensor(app, fake_clock, panel, request):
    step(app, fake_clock)
    start_route(app, fake_clock, "", "HEAD TOWARD BAHNHOFSTRASSE")
    assert_matches_golden(request, "nav_no_distance", panel.pixels)


def test_menu_switches_away_and_back_while_navigating(app_with_touch, fake_clock, touch):
    app = app_with_touch
    start_route(app, fake_clock)
    y = app.NAV_Y + 5
    tap(app, fake_clock, touch, (20, y))
    assert app.active_screen == 0
    Phone().send(text_frame("100 M", "TURN RIGHT", "18:27"))
    step(app, fake_clock)
    assert app.active_screen == 0  # An update does not take the screen back.
    tap(app, fake_clock, touch, (200, y))
    assert app.active_screen == app.NAV_SCREEN


def test_lost_phone_is_shown_then_the_route_ends(app, fake_clock, panel, request):
    from config import NAV_LOST_TIMEOUT_MS

    step(app, fake_clock)
    phone = start_route(app, fake_clock)
    phone.disconnect()
    step(app, fake_clock)
    assert_matches_golden(request, "nav_phone_lost", panel.pixels)
    fake_clock.advance(NAV_LOST_TIMEOUT_MS)
    step(app, fake_clock)
    assert not app.navigation.active
    assert app.active_screen == 0


def test_no_board_restart_while_navigating(app, fake_clock, monkeypatch):
    restarts = []
    monkeypatch.setattr(app.machine, "reset", lambda: restarts.append(True))
    phone = start_route(app, fake_clock)
    app.sensor.failed_recoveries = 99
    step(app, fake_clock)
    assert not restarts
    phone.send(frame("E"))
    step(app, fake_clock, 2)
    assert restarts


def test_long_instruction_gets_four_lines(app, fake_clock, panel, request):
    step(app, fake_clock)
    instruction = "USE THE RIGHT LANE TO TURN RIGHT ONTO BAHNHOFPASSAGE/BAHNHOFPLATZ"
    assert len(app.wrap_words(instruction, app.ROUTE_LINE_CHARS, app.ROUTE_LINES)) == 4
    start_route(app, fake_clock, "1.6 KM", instruction)
    assert_matches_golden(request, "nav_long", panel.pixels)
