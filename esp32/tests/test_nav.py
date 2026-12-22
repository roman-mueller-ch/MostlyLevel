"""Turn-by-turn directions: the phone's messages and the NAV page."""

import fakehw
import pytest
from support.golden import assert_matches_golden
from test_app_flow import go_live, step, tap

HANDLE = 40
ICON_BYTES = 112 * 56


def frame(kind, payload=b""):
    return bytes((0xA5, ord(kind))) + len(payload).to_bytes(2, "little") + payload


def text_frame(distance, instruction, arrival, progress=""):
    return frame("T", "\n".join((distance, instruction, arrival, progress)).encode())


def arrow():
    """A turn-right arrow, 112 px square, 4 bits per pixel."""
    data = bytearray(ICON_BYTES)

    def fill(x0, x1, y):
        for x in range(x0, x1):
            data[y * 56 + x // 2] |= 0xF0 if x % 2 == 0 else 0x0F

    for y in range(34, 104):  # The stem, joined to the arm.
        fill(24, 38, y)
    for y in range(34, 48):
        fill(38, 66, y)
    for y in range(12, 70):  # The head, pointing right.
        fill(66, 66 + 29 - abs(y - 41), y)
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


def start_route(app, clock, distance="300 m", instruction="Turn right onto Bahnhofstrasse"):
    phone = Phone()
    phone.connect()
    phone.send(frame("I", arrow()) + text_frame(distance, instruction, "Arrive 18:27", "420"))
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
    Phone().send(frame("I", arrow()) + text_frame("80 m", "Keep left", "18:27", "5"), chunk)
    assert app.navigation.text == ("80 m", "Keep left", "18:27", 5)
    assert app.navigation.icon == arrow()


def test_frame_as_the_phone_builds_it(app):
    """The same bytes as in the app's NavFormatTest.kt."""
    Phone().send(bytes.fromhex("a5541100 323030206d 0a c3bc62 0a 31383a 0a 343230"))
    assert app.navigation.text == ("200 m", "üb", "18:", 420)


JUNK = (b"\x00\x01\x02\x03\x04", b"\xa5T\xff\xff", frame("T", b"\xff\n\n\n"))


@pytest.mark.parametrize("junk", JUNK)
def test_bad_input_is_dropped_and_the_next_message_works(app, junk):
    phone = Phone()
    phone.send(junk)
    assert not app.navigation.active
    phone.send(text_frame("", "Head north", ""))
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
    start_route(app, fake_clock, "", "Head toward Bahnhofstrasse")
    assert_matches_golden(request, "nav_no_distance", panel.pixels)


def test_menu_switches_away_and_back_while_navigating(app_with_touch, fake_clock, touch):
    app = app_with_touch
    start_route(app, fake_clock)
    y = app.NAV_Y + 5
    tap(app, fake_clock, touch, (120, 160))
    assert app.active_screen == 0
    Phone().send(text_frame("100 m", "Turn right", "18:27"))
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


def test_long_instruction_is_wrapped_and_cut(app, fake_clock, panel, request):
    step(app, fake_clock)
    instruction = "Use the right lane to turn right onto Bahnhofpassage/Bahnhofplatz"
    start_route(app, fake_clock, "1.6 km", instruction)
    assert_matches_golden(request, "nav_long", panel.pixels)
    lines = app.route_view.wrap(instruction * 3, 3)
    assert len(lines) == 3 and lines[-1].endswith("...")
    assert all(app.route_view.text_width("TEXT", line) <= 228 for line in lines)


def test_arrow_waits_for_its_text(app):
    phone = Phone()
    phone.send(frame("I", arrow()) + text_frame("80 m", "Keep left", ""))
    other = bytes(ICON_BYTES)
    revision = app.navigation.revision
    phone.send(frame("I", other))
    assert app.navigation.icon == arrow() and app.navigation.revision == revision
    assert app.navigation.icon_version == 1
    phone.send(text_frame("80 m", "Keep left", ""))
    assert app.navigation.icon == other and app.navigation.revision == revision + 1


def test_every_character_the_phone_sends_has_a_glyph(app):
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2]
    source = (root / "mobile/modules/nav-link/android/src/main/java/expo/modules/navlink"
              / "NavFormat.kt").read_text(encoding="utf-8")
    sent = re.search(r'FONT = "(.*)"\n', source).group(1)
    assert not set(sent) - set(app.route_view.nav_fonts.TEXT_CHARS)


@pytest.mark.parametrize("code", ("en", "de", "fr", "es"))
def test_phone_lost_text_fits(app, code):
    app.i18n.load(code)
    assert app.route_view.text_width("TEXT", app.t("warning_phone_lost")) <= 232


def test_arrival_without_a_time_is_left_out(app, fake_clock, panel):
    step(app, fake_clock)
    phone = start_route(app, fake_clock)
    phone.send(text_frame("", "Rerouting...", ""))
    step(app, fake_clock)
    without = list(panel.pixels)
    phone.send(text_frame("", "Rerouting...", "Arrive "))
    step(app, fake_clock)
    assert list(panel.pixels) == without
