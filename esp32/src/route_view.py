"""The NAV page: turn arrow, distance, instruction, route progress, arrival.

It fills the whole screen. Text uses the smooth fonts in nav_fonts; all of it
sits on black, so each glyph's 15 shades are blends of its colour with black.
"""

import struct

import nav_fonts
from compositor import Bitmap
from config import NAV_ICON_SIZE

WIDTH = 240
HEIGHT = 320

BLACK = 0x0000
WHITE = 0xFFFF
GREY = 0x9CF3
TRACK = 0x2945
ACCENT = 0x3E9E
YELLOW = 0xFFE0

ICON_Y = 12
ICON_GAP = 6
BIG_Y = 126  # Top of the big digits' line box.
TEXT_Y = 198  # First instruction line below a distance.
TEXT_Y_ALONE = 146  # And without one.
LINE_HEIGHT = 25
LINE_WIDTH = 228
LINES = 3
LINES_ALONE = 4
BAR = (20, 281, 200, 6)
ARRIVAL_Y = 290


def shades(colour):
    """A 16-entry palette from transparent up to the full colour."""
    red, green, blue = colour >> 11, (colour >> 5) & 63, colour & 31
    return [None] + [
        ((red * i // 15) << 11) | ((green * i // 15) << 5) | (blue * i // 15)
        for i in range(1, 16)
    ]


# The board keeps nav_fonts.bin next to main.py. Tests point this at src/.
FONT_DIR = "/"

# Pictures are kept so that unchanged strips compare equal and are not resent.
_glyphs = {}
_palettes = {}
_icon = None


def clear_cache():
    global _icon
    _glyphs.clear()
    _icon = None


def palette(colour):
    if colour not in _palettes:
        _palettes[colour] = shades(colour)
    return _palettes[colour]


def metrics(name, char):
    """Return (advance, x, y, width, height, offset), or None without a glyph."""
    index = getattr(nav_fonts, name + "_CHARS").find(char)
    if index < 0:
        return None
    table = getattr(nav_fonts, name + "_TABLE")
    return struct.unpack_from(nav_fonts.ENTRY, table, index * nav_fonts.ENTRY_BYTES)


def glyph_picture(name, char, colour):
    """The glyph as a Bitmap, its pixels read from the font file once."""
    key = (name, char, colour)
    if key not in _glyphs:
        _, _, _, width, height, offset = metrics(name, char)
        data = bytearray((width + 1) // 2 * height)
        with open(FONT_DIR + "nav_fonts.bin", "rb") as font_file:
            font_file.seek(offset)
            font_file.readinto(data)
        _glyphs[key] = Bitmap(width, height, palette(colour), buffer=data)
    return _glyphs[key]


def text_width(name, text):
    total = 0
    for char in text:
        entry = metrics(name, char)
        if entry is not None:
            total += entry[0]
    return total


def draw_text(g, x, y, name, text, colour):
    for char in text:
        entry = metrics(name, char)
        if entry is None:
            continue
        advance, left, top, width = entry[:4]
        if width:
            g.bitmap(x + left, y + top, glyph_picture(name, char, colour))
        x += advance


def draw_centred(g, y, name, text, colour):
    draw_text(g, (WIDTH - text_width(name, text)) // 2, y, name, text, colour)


def wrap(text, limit):
    """Split text into at most `limit` lines that fit LINE_WIDTH."""
    lines = []
    line = ""
    # A line may also break after a "/" ("Bahnhofpassage/Bahnhofplatz").
    for word in text.replace("/", "/ ").split():
        joined = word if not line else line + ("" if line.endswith("/") else " ") + word
        if text_width("TEXT", joined) <= LINE_WIDTH:
            line = joined
            continue
        if line:
            lines.append(line)
        line = word
        while text_width("TEXT", line) > LINE_WIDTH:  # A very long street name.
            cut = len(line) - 1
            while text_width("TEXT", line[:cut]) > LINE_WIDTH:
                cut -= 1
            lines.append(line[:cut])
            line = line[cut:]
    if line:
        lines.append(line)
    if len(lines) > limit:
        lines = lines[:limit]
        last = lines[-1]
        while last and text_width("TEXT", last + "...") > LINE_WIDTH:
            last = last[:-1]
        lines[-1] = last + "..."
    return lines


def draw_distance(g, distance):
    """The number large, its unit small on the same baseline."""
    number, _, unit = distance.partition(" ")
    if any(char not in nav_fonts.BIG_CHARS for char in number):
        draw_centred(g, BIG_Y + 30, "TEXT", distance, WHITE)
        return
    width = text_width("BIG", number) + ICON_GAP + text_width("TEXT", unit)
    x = (WIDTH - width) // 2
    draw_text(g, x, BIG_Y, "BIG", number, WHITE)
    # Both baselines: bottom of the digit 0 and of the letter m.
    _, _, big_top, _, big_height, _ = metrics("BIG", "0")
    _, _, small_top, _, small_height, _ = metrics("TEXT", "m")
    unit_y = BIG_Y + big_top + big_height - small_top - small_height
    draw_text(g, x + text_width("BIG", number) + ICON_GAP, unit_y, "TEXT", unit, GREY)


def draw_pill(g, x, y, width, height, colour):
    """A bar with rounded ends."""
    if width < height:
        return
    for row in range(height):
        inset = 2 if row in (0, height - 1) else 1 if row in (1, height - 2) else 0
        g.fill_rect(x + inset, y + row, width - 2 * inset, 1, colour)


def draw_icon(g, navigation):
    """The arrow, drawn straight from the buffer the message was copied to."""
    global _icon
    if _icon is None or _icon[0] != navigation.icon_version:
        picture = Bitmap(NAV_ICON_SIZE, NAV_ICON_SIZE, palette(WHITE), buffer=navigation.icon)
        _icon = (navigation.icon_version, picture)
    g.bitmap((WIDTH - NAV_ICON_SIZE) // 2, ICON_Y, _icon[1])


def draw(g, navigation, lost_text):
    g.fill_rect(0, 0, WIDTH, HEIGHT, BLACK)
    distance, instruction, arrival, progress = navigation.text
    if navigation.icon is not None:
        draw_icon(g, navigation)
    if distance:
        draw_distance(g, distance)
        y, limit = TEXT_Y, LINES
    else:
        y, limit = TEXT_Y_ALONE, LINES_ALONE
    for line in wrap(instruction, limit):
        draw_centred(g, y, "TEXT", line, WHITE)
        y += LINE_HEIGHT
    x, bar_y, width, height = BAR
    if progress is not None:
        draw_pill(g, x, bar_y, width, height, TRACK)
        draw_pill(g, x, bar_y, max(height, width * progress // 1000), height, ACCENT)
    if navigation.lost:
        draw_centred(g, ARRIVAL_Y, "TEXT", lost_text, YELLOW)
    elif any(char.isdigit() for char in arrival):
        # While rerouting, Maps sends "Arrive" without a time.
        draw_centred(g, ARRIVAL_Y, "TEXT", arrival, GREY)
