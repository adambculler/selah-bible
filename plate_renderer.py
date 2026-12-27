"""Living compiled plates from data/art.db (zero NumPy/Pillow at runtime).

Plates are precompiled glyph fields: 6-byte cells (y, x, ord, slot, alpha,
tag) where tag 0=static, 1=fire, 2=water, 3=star. The static layer (all
cells in base glyph form + base radial glows) is cached as a Cairo
ImageSurface; the dynamic layer (fire/water/star shimmer, embers) is
drawn live per frame. Pure sqlite3, zlib, json, pycairo.
"""

import hashlib
import atexit
import json
import math
import sqlite3
import struct
import zlib
from functools import lru_cache
from pathlib import Path

import cairo

from art import palettes, rgb

DB_PATH = Path(__file__).resolve().parent / "data" / "art.db"
LIGHT_PLATES = "151d24"  # deep nocturnal plate surface for light themes

_db = _stamp = None


def _connection():
    global _db, _stamp
    try:
        st = DB_PATH.stat()
    except OSError:
        close()
        raise
    stamp = (st.st_ino, st.st_mtime_ns)
    if _db is not None and _stamp != stamp:
        close()
    if _db is None:
        _db = sqlite3.connect(DB_PATH.as_uri() + '?mode=ro', uri=True)
        _db.execute('pragma cache_size=-32')
        _stamp = stamp
    return _db


@lru_cache(maxsize=1)
def _keys(db):
    packed, = db.execute("select group_concat(key, ',') from plates").fetchone()
    return frozenset(packed.split(',')) if packed else frozenset()


def keys():
    try:
        return _keys(_connection())
    except (OSError, sqlite3.Error):
        return frozenset()


def available():
    return bool(keys())


@atexit.register
def close():
    global _db, _stamp
    if _db is not None:
        _db.close()
    _db = _stamp = None
    for cache in (_keys, _get_plate, _static_surface, _moving):
        cache.cache_clear()


class _Cells:
    __slots__ = ('payload', 'has_fire')

    def __init__(self, payload):
        self.payload = payload
        self.has_fire = 1 in zlib.decompress(payload)[5::6]

    def __iter__(self):
        return struct.iter_unpack('6B', zlib.decompress(self.payload))

    def __len__(self):
        return len(zlib.decompress(self.payload)) // 6


@lru_cache(maxsize=32)
def _get_plate(db, key):
    row = db.execute(
        'SELECT cols, rows, glows, payload FROM plates WHERE key=?', (key,)
    ).fetchone()
    if row is None:
        return None
    cols, rows, glows, payload = row
    return cols, rows, json.loads(glows), _Cells(payload)


def get_plate(key):
    # Check identity even when both the index and the row are already cached.
    return _get_plate(_connection(), key)


get_plate.cache_clear = _get_plate.cache_clear
get_plate.cache_info = _get_plate.cache_info


def slug(book, chapter):
    return f"{book.lower().replace(' ', '-')}-{chapter}"


def resolve_exact(book, chapter):
    """Only the chapter's own compiled key (no Chapter-1 fallback)."""
    key = slug(book, chapter)
    return key if key in keys() else None


def resolve(book, chapter):
    """Exact chapter key, else the book's Chapter 1 plate, else None."""
    plates = keys()
    for key in (slug(book, chapter), slug(book, 1)):
        if key in plates:
            return key
    return None


def has_plate(book, chapter):
    return resolve(book, chapter) is not None


def is_light(palette):
    bg = palette[0]
    # Luminance of the paper: light themes read better on black than white.
    r, g, b = rgb(bg)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) > 0.45


def _mix(a, b, t):
    ra, rb = rgb(a), rgb(b)
    return tuple(ra[i] + (rb[i] - ra[i]) * t for i in range(3))


@lru_cache(maxsize=128)
def _slot_color(palette, slot):
    """Map the 8 semantic slots (0=shadow … 7=emerald) onto a palette.

    `palette` is (bg, fg, quiet, accent, raised, sky, horizon, sun) — not the
    slots. Light themes render on the dark `#151d24` inset, so their slots
    resolve from Vespers' luminous palette instead of dark paper inks.
    """
    from art import spectrum

    source = palettes["Vespers"] if is_light(palette) else palette
    sp = spectrum(source)
    return (
        _mix(source[0], source[2], 0.55),  # 0 shadow
        rgb(source[2]),  # 1 mid
        rgb(source[1]),  # 2 bright
        rgb(sp[1]),  # 3 warm_deep
        rgb(sp[2]),  # 4 warm_gold
        rgb(sp[5]),  # 5 cool_deep
        rgb(sp[4]),  # 6 cool_cyan
        rgb(sp[3]),  # 7 emerald
    )[slot % 8]


def _base_glyph(tag, ch):
    if tag == 1:
        return "#"
    if tag == 2:
        return "~"
    if tag == 3:
        return "+"
    return chr(ch)


def _glow(ctx, cx, cy, radius, color, alpha):
    grad = cairo.RadialGradient(cx, cy, 0, cx, cy, max(1.0, radius))
    grad.add_color_stop_rgba(0, *color, alpha)
    grad.add_color_stop_rgba(1, *color, 0)
    ctx.set_source(grad)
    ctx.paint()


def _draw_cells(ctx, key, w, h, palette, t):
    ctx.select_font_face('DejaVu Sans Mono')
    ctx.set_font_size(max(4., h/40))
    for speed, slot, alpha, variants in _moving(key, w, h):
        ctx.set_source_rgba(*_slot_color(palette, slot), alpha)
        ctx.show_glyphs(variants[int(t*speed) % 3])


def _build_static(key, w, h, sig, light):
    cols, rows, glows, cells = get_plate(key)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(*rgb(LIGHT_PLATES if light else sig[0]))
    ctx.paint()
    for cx, cy, radius, slot, alpha in glows:
        _glow(ctx, cx * w, cy * h, radius * max(w, h), _slot_color(sig, slot), alpha)
    cw, ch = w / cols, h / rows
    ctx.select_font_face("DejaVu Sans Mono")
    ctx.set_font_size(max(4.0, ch))
    for y, x, code, slot, alpha, tag in cells:
        ctx.set_source_rgba(*_slot_color(sig, slot), alpha / 255)
        ctx.move_to(x * cw, (y + 1) * ch)
        ctx.show_text(_base_glyph(tag, code))
    return surface


@lru_cache(maxsize=8)
def _static_surface(key, w, h, sig, light):
    return _build_static(key, w, h, sig, light)


def _plate_geometry(w, h, light):
    """(x, y, pw, ph) of the plate area within the given box."""
    if light:
        mx = min(24, int(w * 0.03))
        return mx, 8, max(1, w - 2 * mx), max(1, h - 16)
    return 0, 0, w, h


def inset_path(ctx, w, h, radius):
    """Use the same outline for the light plate and its overlays."""
    x, y, pw, ph = _plate_geometry(w, h, True)
    radius = max(0, min(radius, pw / 2, ph / 2))
    ctx.new_path()
    if radius:
        ctx.arc(x + radius, y + radius, radius, math.pi, 1.5 * math.pi)
        ctx.arc(x + pw - radius, y + radius, radius, 1.5 * math.pi, 2 * math.pi)
        ctx.arc(x + pw - radius, y + ph - radius, radius, 0, 0.5 * math.pi)
        ctx.arc(x + radius, y + ph - radius, radius, 0.5 * math.pi, math.pi)
        ctx.close_path()
    else:
        ctx.rectangle(x, y, pw, ph)


def draw(ctx, w, h, palette, t, book, chapter, motion=True, reveal=False, radius=6):
    """Draw the living plate (or horizon strip) into ctx. t is seconds."""
    if min(w, h) <= 0:
        return False
    key = resolve(book, chapter)
    if not key:
        return horizon(ctx, w, h, palette, book)
    light = is_light(palette)
    x, y, pw, ph = _plate_geometry(w, h, light)
    sig = tuple(palette[:8])
    reveal_a = min(1.0, t / 0.45) if (motion and reveal) else 1.0
    if light:
        ctx.save()
        ctx.set_source_rgb(*rgb(LIGHT_PLATES))
        inset_path(ctx, w, h, radius)
        ctx.clip_preserve()
        ctx.fill_preserve()
        ctx.set_source_surface(_static_surface(key, pw, ph, sig, True), x, y)
        ctx.paint_with_alpha(reveal_a)
        ctx.set_source_rgba(*rgb(palette[3]), 0.55)
        ctx.set_line_width(1)
        ctx.stroke()
        if motion and t >= 0.2:
            ctx.translate(x, y)
            _draw_dynamic(ctx, key, pw, ph, palette, t)
        ctx.restore()
        return True
    ctx.save()
    ctx.set_source_surface(_static_surface(key, pw, ph, sig, False), 0, 0)
    ctx.paint_with_alpha(reveal_a)
    if motion and t >= 0.2:
        _draw_dynamic(ctx, key, pw, ph, palette, t)
    feather = cairo.LinearGradient(0, h * 0.76, 0, h)
    feather.add_color_stop_rgba(0, *rgb(palette[0]), 0)
    feather.add_color_stop_rgba(1, *rgb(palette[0]), 1)
    ctx.set_source(feather)
    ctx.paint()
    ctx.restore()
    return True


@lru_cache(maxsize=2)
def _moving(key, w, h):
    # Group by phase and shade so an animated frame avoids per-cell shaping.
    cols, rows, _, cells = get_plate(key)
    c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
    c.select_font_face('DejaVu Sans Mono')
    c.set_font_size(max(4., h/rows))
    font = c.get_scaled_font()
    glyphs = {s: font.text_to_glyphs(0, 0, s, False)[0].index for s in '*+#~=-.'}
    groups = {}
    for y,x,_,slot,alpha,tag in cells:
        if not tag:
            continue
        phase = (0, (3*x+2*y)//10, 2*x//25, (7*x+13*y)%5)[tag]
        group = groups.setdefault((tag, slot, round(alpha/51)), ([],[],[]))
        for i, target in enumerate(group):
            symbol = ('','*+#','~=-','.+*')[tag][(i+phase)%3]
            target.append((glyphs[symbol], x*w/cols, (y+1)*h/rows))
    return [((0,3,1.2,1.5)[tag],s,a/5,g) for (tag,s,a),g in groups.items()]


@lru_cache(maxsize=4)
def _halo(color):
    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 128, 128)
    _glow(cairo.Context(image), 64, 64, 64, color, 1)
    return image


def _draw_dynamic(ctx, key, w, h, palette, t):
    palette = tuple(palette)
    cols, rows, glows, cells = get_plate(key)
    # Breathing fire glows (slot 4 is the warm focal slot in the masters).
    for cx, cy, radius, slot, alpha in glows:
        if slot != 4:
            continue
        breathe = 1 + 0.08 * math.sin(t * 1.1 + cx * 6)
        r = radius * max(w, h) * breathe
        ctx.save()
        ctx.translate(cx*w-r, cy*h-r)
        ctx.scale(r/64, r/64)
        ctx.set_source_surface(_halo(_slot_color(palette, slot)))
        ctx.get_source().set_filter(cairo.FILTER_NEAREST)
        ctx.rectangle(0, 0, 128, 128)
        ctx.clip()
        ctx.paint_with_alpha(alpha * (.9 + .1*math.sin(t*1.7)))
        ctx.restore()
    _draw_cells(ctx, key, w, h, palette, t)
    if cells.has_fire:
        _embers(ctx, w, h, t, key)


def _embers(ctx, w, h, t, key):
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:6], 16)
    ctx.select_font_face("DejaVu Sans Mono")
    ctx.set_font_size(max(4.0, h / 40))
    for i in range(10):
        x = ((seed + i * 97) % 1000) / 1000 * w
        y = h - ((t * 18 + i * 53 + seed % 40) % (h + 20)) + 10
        ctx.set_source_rgba(1.0, 0.85, 0.55, 0.55)
        ctx.move_to(x, y)
        ctx.show_text("." if i % 2 else "'")


def render_surface(book, chapter, w, h, palette, t=1.0, motion=False, radius=6):
    """A standalone plate surface (static by default, for thumbnails/cards)."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w), int(h))
    ctx = cairo.Context(surface)
    draw(ctx, w, h, palette, t, book, chapter, motion=motion, radius=radius)
    return surface


def horizon(ctx, w, h, palette, book):
    """A quiet 48px atmospheric horizon strip in the book's mood."""
    if min(w, h) <= 0:
        return False
    sky, horizon_c, sun = rgb(palette[5]), rgb(palette[6]), rgb(palette[7])
    grad = cairo.LinearGradient(0, 0, 0, h)
    grad.add_color_stop_rgba(0, *sky, 1)
    grad.add_color_stop_rgba(0.72, *sky, 1)
    grad.add_color_stop_rgba(1, *horizon_c, 1)
    ctx.save()
    ctx.set_source(grad)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()
    seed = int(hashlib.sha256(book.encode()).hexdigest()[:4], 16)
    ctx.set_source_rgba(*sun, 0.85)
    ctx.arc(w * (0.3 + (seed % 40) / 100), h * 0.62, max(3.0, h * 0.22), 0, math.tau)
    ctx.fill()
    ctx.set_source_rgba(*rgb(palette[0]), 0.85)
    ctx.new_path()
    ctx.move_to(0, h)
    for i in range(9):
        ctx.line_to(w * i / 8, h * (0.78 + 0.14 * math.sin(seed + i * 1.7)))
    ctx.line_to(w, h)
    ctx.close_path()
    ctx.fill()
    ctx.restore()
    return True
