"""Per-book chapter artwork: a 5-layer Scene Composer.

Every pilot book is a declarative recipe (sky, glow, terrain, emblem,
motion). Layers are built once and reused. Only allowlisted glyphs are
ever drawn (Cairo monospace has no font fallback); curved focal forms
use vector paths and radial gradients. Every scene ends with a bottom
feather into the reading canvas bg. Full 150px height on every chapter.
"""

import cairo
from math import sin, cos, pi, tau
from random import Random

from art import rgb, spectrum

SAFE_GLYPHS = set(" .,:;'-_`~=+*#/\\^|()[]{}<>!\"?oO0123456789")
DAY = ("6a9cc8", "d99a4e", "c07a9a", "6aa86a", "8a7ac8", "c86a5a", "a8a86a")
NIGHT = ("7fb2d9", "e8b06a", "c98aa0", "8fc98a", "b8a8e8", "e88a7a", "d9d9a8")
GRID = 8


def _lum(hexcol):
    r, g, b = rgb(hexcol)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _band(p):
    return tuple(rgb(k) for k in spectrum(p))


def _mix(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _seed(book_index, chapter):
    return Random(1000 * book_index + chapter * 37 + 11)


_EXTENTS = {}


def cell(c, x, y, s, col, alpha=1.0, size=8):
    """Draw one allowlisted glyph, centered on (x, y)."""
    assert set(s) <= SAFE_GLYPHS, f"unsafe glyph {s!r}"
    key = (size, s)
    ext = _EXTENTS.get(key)
    if ext is None:
        c.select_font_face("DejaVu Sans Mono")
        c.set_font_size(size)
        ext = c.text_extents(s)
        _EXTENTS[key] = ext
    _, _, tw, th, _, yoff = ext
    c.set_source_rgba(*col, max(0.0, min(1.0, alpha)))
    c.move_to(x - tw / 2, y + th / 2 + yoff)
    c.show_text(s)


def glow(c, x, y, r, col, a, w=None):
    """Tight jewel-like radial glow — never wider than 0.22*w."""
    if w is not None:
        r = min(r, 0.22 * w)
    if r <= 0:
        return
    pat = cairo.RadialGradient(x, y, 0, x, y, r)
    pat.add_color_stop_rgba(0, *col, a)
    pat.add_color_stop_rgba(0.45, *col, a * 0.45)
    pat.add_color_stop_rgba(1, *col, 0)
    c.save()
    c.set_source(pat)
    c.rectangle(x - r, y - r, 2 * r, 2 * r)
    c.fill()
    c.restore()


def _starfield(c, w, h, rng, ink, band, t, y_frac=0.7, n=70):
    stars = [
        (rng.random() * w, rng.random() * h * y_frac, rng.random() * tau,
         rng.uniform(0.4, 1.2), rng.choice(". :+*"))
        for _ in range(n)
    ]
    for x, y, ph, v, ch in stars:
        a = 0.35 + 0.65 * (0.5 + 0.5 * sin(t * v + ph))
        cell(c, x, y, ch, band[int(ph) % len(band)] if ph % 3 < 1 else ink,
             0.3 + 0.6 * a, GRID)


# --- Layer 1: sky -----------------------------------------------------------
def draw_sky_gradient(c, w, h, p, sky_kind):
    """Static gradient only — stars are the dynamic layer (see _stars)."""
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    stops = {
        "night": (band[4], bg),
        "deep": (band[4], bg),
        "dawn": (band[5], bg),
        "twilight": (band[2], bg),
        "golden": (band[1], bg),
    }
    top, bot = stops.get(sky_kind, stops["night"])
    # Deep, high-contrast: top stays rich (not washed toward bg), bottom
    # settles to the true bg so the feather is seamless.
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0, *_mix(top, bg, 0.15))
    g.add_color_stop_rgb(0.55, *_mix(bg, top, 0.12))
    g.add_color_stop_rgb(1, *_mix(bot, bg, 0.35))
    c.save()
    c.set_source(g)
    c.rectangle(0, 0, w, h)
    c.fill()
    c.restore()


def draw_stars(c, w, h, p, sky_kind, t):
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    rng = _seed(sum(map(ord, sky_kind)), 0)
    if _lum(p[0]) <= 0.45:
        _starfield(c, w, h, rng, ink, band, t)
    else:
        _starfield(c, w, h, rng, quiet, band, t, y_frac=0.45, n=30)


# --- Layer 2: terrain (dense ASCII, never flat polygons) -------------------
def _ridge_line(c, w, y, amp, seed, ink, col, phase=0.0):
    n = int(w / GRID) + 1
    for i in range(n + 1):
        x = i * GRID
        z = (x - w / 2) / max(w / 2, 1)
        yy = y - amp * (0.55 * abs(z) + 0.32 * abs(sin(3.1 * z + seed))
                        + 0.12 * sin(9.7 * z - seed * 2 + phase))
        cell(c, x, yy, "/\\^"[i % 3], ink if i % 5 == 0 else col,
             0.55 + 0.35 * (0.5 + 0.5 * sin(phase + i)), GRID)
        if yy < y:
            for j in range(1, int((y - yy) / GRID)):
                # Fine slope fill: slashes/dashes fading down, no block bricks.
                cell(c, x, yy + j * GRID, "/\\^-_|"[j % 6], col,
                     max(0.12, 0.55 - j * 0.12), GRID)


def draw_terrain(c, w, h, p, kind, t):
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    rng = _seed(77, 0)
    if kind == "mountains":
        for k, (base, amp) in enumerate(((0.72, 0.22), (0.82, 0.16), (0.92, 0.09))):
            _ridge_line(c, w, h * base, h * amp, k * 1.7 + 1, ink, band[k % len(band)])
    elif kind == "valley":
        for k, (base, amp) in enumerate(((0.68, 0.14), (0.8, 0.2), (0.93, 0.12))):
            _ridge_line(c, w, h * base, h * amp, k * 2.3, ink, band[k % len(band)])
    elif kind == "dunes":
        for k in range(3):
            y = h * (0.68 + 0.1 * k)
            for i in range(int(w / GRID) + 1):
                x = i * GRID
                cell(c, x, y + sin(i * 0.22 + k * 1.9) * 5,
                     "~-_:.-"[i % 6], band[k % len(band)], 0.45, GRID)
    elif kind == "pasture":
        _ridge_line(c, w, h * 0.8, h * 0.14, 3.1, ink, band[3])
        for _ in range(40):
            cell(c, rng.random() * w, h * 0.82 + rng.random() * h * 0.14,
                 rng.choice(".:,'~"), quiet, 0.4, GRID)
    elif kind == "river":
        for i in range(int(w / GRID) + 1):
            x = i * GRID
            cell(c, x, h * 0.86 + sin(i * 0.3) * 2, "~=-:"[i % 4],
                 band[0], 0.5, GRID)
    elif kind == "parted_sea":
        # Static concave tidal walls built from fine glyphs only: crest
        # (bright cyan-white, inner edge) -> body -> deep foam. The dry
        # corridor and Pillar of Fire are dynamic layers.
        for side in (0, 1):
            for row in range(18):
                y = h * 0.06 + row * (h * 0.94 / 18)
                # Concave curve: walls bow outward toward the top, closing
                # inward at the bottom; thickness grows downward.
                bulge = (1.0 - y / h) ** 1.35
                edge = w * (0.34 + 0.16 * bulge)
                thick = 3 + int(6 * bulge)
                for j in range(thick):
                    x = (edge - j * 7) if side == 0 else (w - edge + j * 7)
                    if side == 0:
                        ch = ")*+~-=" [j] if j < 6 else "~=--"[j % 4]
                    else:
                        ch = "(*+~-=" [j] if j < 6 else "~=--"[j % 4]
                    crest = j == 0
                    cell(c, x, y + sin(j * 1.3 + row * 0.5) * 1.2, ch,
                         band[0] if crest else (band[0] if j < 2 else ink),
                         0.95 if crest else max(0.35, 0.85 - j * 0.08), GRID)


# --- Layer 3: emblems --------------------------------------------------------
def _moon(c, x, y, r, col, t):
    c.push_group()
    c.set_source_rgba(*col, 0.95)
    c.arc(x, y, r, 0, tau)
    c.fill()
    c.save()
    c.set_operator(cairo.OPERATOR_DEST_OUT)
    c.set_source_rgba(1, 1, 1, 1)
    c.arc(x + r * 0.45, y - r * 0.2, r * 0.85, 0, tau)
    c.fill()
    c.restore()
    c.pop_group_to_source()
    c.paint()
    glow(c, x, y, r * 2.4, col, 0.3)


def _tree(c, x, y, scale, ink, col, gold, t=0.0, fruit=False):
    for j in range(5):
        cell(c, x, y + j * 10 * scale, "|", ink, 0.9, 9 * scale)
    # Rounded crown: widest in the middle rows, top row narrower.
    for lvl, taper in enumerate((1.0, 1.25, 1.05, 0.7)):
        yy = y - (lvl + 1) * 11 * scale
        half = taper * 8 * scale
        for dx in range(-int(half), int(half) + 1, 7):
            cell(c, x + dx, yy, "/\\^"[abs(dx) % 3], col if lvl % 2 else ink,
                 0.8, 8 * scale)
    if fruit:
        for i in range(7):
            cell(c, x + (i - 3) * 9 * scale, y - 22 * scale + (i % 3) * 8 * scale,
                 "*", gold, 0.9 + 0.1 * sin(t + i), 8)


def _wheels(c, w, h, p, t, ember=False):
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    cx, cy = w * 0.5, h * 0.5
    R = min(h * 0.36, w * 0.12)
    glow_col = band[5] if ember else gold
    glow(c, cx, cy, R * 2.4, glow_col, 0.4, w=w)
    for rr, sp, ch in ((R, 0.06, "*"), (R * 0.58, -0.1, "o"), (R * 0.3, 0.16, "+")):
        for i in range(28 if rr == R else 18):
            a = i / (28 if rr == R else 18) * tau + t * sp
            cell(c, cx + rr * cos(a), cy + rr * sin(a), ch, glow_col,
                 0.9, GRID)
    cell(c, cx, cy, "o", gold, 1.0, 14)
    for row in range(3):
        for i in range(int(w / GRID) + 1):
            x = i * GRID
            cell(c, x, h * 0.88 + row * 9 + sin(i * 0.35 + t * 0.8 + row) * 2,
                 "~=-:"[i % 4], band[0], 0.4 + 0.2 * sin(t + i), GRID)


def draw_emblem(c, w, h, p, emblem, t):
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    cx = w * 0.5
    if emblem == "creation_burst":
        glow(c, cx, h * 0.42, min(w, h) * 0.42, band[1], 0.5, w=w)
        for ring in range(5):
            r = 14 + ring * 16 + (t * 6 % 16)
            for i in range(20 + ring * 8):
                a = i / (20 + ring * 8) * tau + ring * 0.3
                cell(c, cx + r * cos(a), h * 0.42 + r * sin(a) * 0.8,
                     "*+=:."[ring % 5], band[ring % len(band)],
                     max(0.15, 0.9 - ring * 0.16), GRID)
        cell(c, cx, h * 0.42, "*", gold, 1.0, 16)
    elif emblem == "eden_canopy":
        _tree(c, w * 0.2, h * 0.78, 1.1, ink, band[3], gold, t)
        _tree(c, w * 0.8, h * 0.78, 1.1, ink, band[3], gold, t)
        glow(c, cx, h * 0.72, h * 0.3, band[1], 0.35, w=w)
        for i in range(14):
            cell(c, w * 0.38 + i * (w * 0.24 / 14), h * 0.86 + sin(i + t) * 2,
                 "~=-:"[i % 4], band[1], 0.55, GRID)
    elif emblem == "burning_bush":
        # Sculpted acacia: trunk, branches, dense canopy shell; fire
        # tongues flicker inside the canopy, embers drift up.
        glow(c, cx, h * 0.6, h * 0.42, band[1], 0.55, w=w)
        for j in range(4):  # trunk
            cell(c, cx, h * 0.82 - j * 9, "|", ink, 0.9, GRID)
        for dx, ch in ((-12, "/"), (12, "\\")):  # branches
            cell(c, cx + dx, h * 0.72, ch, ink, 0.85, GRID)
            cell(c, cx + dx * 1.5, h * 0.66, ch, ink, 0.8, GRID)
        for lvl in range(5):  # canopy: elliptical shell, densest middle
            yy = h * 0.68 - lvl * 10
            half = 8 + (lvl == 2) * 14 + (lvl in (1, 3)) * 9
            for dx in range(-half, half + 1, 7):
                edge = abs(dx) >= half - 6
                if edge:
                    cell(c, cx + dx, yy, "/\\^"[(dx // 7) % 3], ink, 0.9, GRID)
                else:  # fire tongues inside
                    fl = 0.5 + 0.5 * sin(t * 3.2 + dx * 0.4 + lvl * 1.7)
                    cell(c, cx + dx, yy, "^*+'"[int(fl * 4) % 4],
                         band[1] if lvl % 2 == 0 else gold, 0.55 + 0.45 * fl, GRID)
        for i in range(5):  # embers rising from the crown
            cell(c, cx + sin(t * 2 + i * 2.1) * 14, h * 0.5 - (i % 3) * 11,
                 "'", gold, 0.7, GRID)
    elif emblem == "pillar_of_fire":
        # Crisp golden 3-column pillar: bright core, flickering halo.
        for j in range(12):
            y = h * 0.08 + j * (h * 0.84 / 12)
            sway = sin(t * 1.4 + j * 0.7) * 3
            cell(c, cx + sway, y, "|*+"[j % 3], gold, 0.95, GRID)
            if j % 2 == 0:
                cell(c, cx + sway - 8, y, "^/'"[j % 3], band[1],
                     0.6 + 0.3 * sin(t * 3 + j), GRID)
                cell(c, cx + sway + 8, y, "^\\'"[j % 3], band[1],
                     0.6 + 0.3 * sin(t * 3 + j + 1), GRID)
        glow(c, cx, h * 0.45, h * 0.4, band[1], 0.4, w=w)
        for i in range(int(w * 0.14 / GRID) + 1):  # dry corridor shimmer
            x = cx + (i - 3) * GRID
            cell(c, x, h * 0.92 + sin(i + t) * 2, "~=-:"[i % 4], gold, 0.55, GRID)
    elif emblem == "tree_by_water":
        _tree(c, w * 0.32, h * 0.78, 1.15, ink, band[3], gold, t)
        for band_i, yy in enumerate((h * 0.82, h * 0.88, h * 0.94)):
            for i in range(int(w / GRID) + 1):
                cell(c, i * GRID, yy + sin(i * 0.25 + t * 1.2 + band_i) * 1.5,
                     "~=-:.*"[int(i + t * 2 + band_i * 2) % 6], band[0],
                     0.45 + 0.3 * sin(t * 1.5 + i * 0.4 + band_i * 2), GRID)
    elif emblem == "shepherd_moon":
        _moon(c, w * 0.72, h * 0.3, min(13, h * 0.1), band[6], t)
        for i in range(4):
            cell(c, w * 0.72 + (i - 1.5) * 9, h * 0.3 + 22 + i * 9, "|",
                 gold, 0.7 + 0.2 * sin(t + i), GRID)
        _ridge_line(c, w, h * 0.84, h * 0.1, 5.0, ink, band[3])
    elif emblem in ("ezekiel_wheels", "ezekiel_wheels_ember"):
        _wheels(c, w, h, p, t, ember=(emblem.endswith("_ember")))
    elif emblem == "promise_cross":
        glow(c, cx, h * 0.45, min(w, h) * 0.4, gold, 0.45, w=w)
        for j in range(9):
            cell(c, cx, h * 0.18 + j * (h * 0.56 / 9), "|", gold, 0.95, GRID)
        for i in range(-4, 5):
            cell(c, cx + i * GRID, h * 0.42, "-", gold, 0.95, GRID)
        for i in range(7):
            cell(c, w * (0.32 + 0.06 * i), h * 0.88, "*+=:~"[i % 5],
                 band[i % len(band)], 0.7, GRID)
    elif emblem == "true_vine":
        # Lush multi-strand arch: 3 interwoven sine strands, upward
        # branches, leaf/fruit glints — not a single thin wave.
        glow(c, w * 0.55, h * 0.5, h * 0.45, band[3], 0.35, w=w)
        for strand, (phase, amp, col) in enumerate(
                ((0.0, 0.20, band[3]), (0.8, 0.16, gold), (1.6, 0.12, band[3]))):
            for i in range(int(w / 6)):
                x = i * 6
                arch = sin(pi * i * 6 / max(w, 1))  # rises to an arch apex
                y = h * 0.62 - arch * h * 0.34 + sin(i * 0.09 + phase + t * 0.3) * h * amp * 0.4
                cell(c, x, y, "/\\-_~"[i % 5], col, 0.85, GRID)
                if i % 9 == strand + 3:  # leaf / fruit glints
                    cell(c, x, y - 9, "/\\~*o"[(i // 9) % 5], gold if i % 18 else col,
                         0.9, GRID)
                if i % 17 == 8:  # upward branch
                    cell(c, x, y - 9, "/", col, 0.7, GRID)
    elif emblem == "seven_lampstands":
        for k in range(7):
            x = w * (0.12 + 0.1267 * k)
            glow(c, x, h * 0.42, 26, band[1], 0.4, w=w)
            cell(c, x, h * 0.42, "*", gold, 1.0, 12)
            cell(c, x, h * 0.55, "|", gold, 0.9, GRID)
            cell(c, x, h * 0.68, "+", band[1], 0.8, GRID)
        # Thick multi-band rainbow: 5 concentric arcs, 2 rows each.
        for band_i in range(5):
            for sub in range(2):
                r = 1.0 - band_i * 0.055 - sub * 0.028
                for i in range(90):
                    u = i / 89
                    x = w * 0.5 + (w * 0.44 * r) * cos(pi * (1 - u))
                    y = h * 0.98 - h * 0.86 * r * sin(pi * u)
                    cell(c, x, y, "*+=:~"[i % 5], band[band_i % len(band)],
                         0.85, GRID)
        for i in range(int(w / GRID) + 1):  # shimmering water below
            x = i * GRID
            cell(c, x, h * 0.94 + sin(i * 0.3 + t * 0.9) * 1.5, "~=-:"[i % 4],
                 band[0], 0.4 + 0.25 * sin(t + i), GRID)
    elif emblem == "crystal_river":
        _tree(c, w * 0.18, h * 0.8, 1.1, ink, band[3], gold, t, fruit=True)
        _tree(c, w * 0.82, h * 0.8, 1.1, ink, band[3], gold, t, fruit=True)
        # River of Life: luminous stream widening toward the reader.
        for j in range(9):
            y = h * 0.6 + j * (h * 0.38 / 9)
            half = w * (0.03 + 0.045 * j)
            for i in range(int(half / GRID) + 1):
                x = cx + (i - int(half / GRID) / 2) * GRID
                cell(c, x, y + sin(i * 0.4 + t * 0.9 + j) * 2,
                     "~=-*"[(i + j + int(t)) % 4], band[0] if i % 2 else band[1],
                     0.65, GRID)


# --- Layer 4: ambient motion -------------------------------------------------
def draw_ambient(c, w, h, p, motion, t):
    bg, ink, quiet, gold = map(rgb, p[:4])
    band = _band(p)
    rng = _seed(4242, 0)
    if motion == "embers":
        for _ in range(26):
            x = rng.random() * w
            y = h - ((t * 18 + rng.random() * 120) % (h * 0.8))
            cell(c, x, y, rng.choice("'*+."), gold, 0.5, GRID)
    elif motion == "ripples":
        for _ in range(18):
            x, y = rng.random() * w, h * 0.75 + rng.random() * h * 0.2
            cell(c, x, y + sin(t + x * 0.05) * 2, "~=", band[0],
                 0.35 + 0.25 * sin(t * 1.3 + x), GRID)
    elif motion == "mist":
        for k in range(3):
            for i in range(int(w / GRID) + 1):
                x = i * GRID
                cell(c, x, h * (0.55 + 0.12 * k) + sin(i * 0.15 + t * 0.4 + k) * 3,
                     "~- .:"[i % 5], quiet, 0.25, GRID)
    elif motion == "rays":
        for i in range(-4, 5):
            for j in range(1, 10):
                cell(c, w / 2 + i * (w / 16) * j / 10, h * 0.45 + (h * 0.45) * j / 10,
                     "/" if i < 0 else "\\" if i > 0 else "|", gold,
                     0.3 * (1 - j / 11), GRID)
    elif motion == "wheels":
        _starfield(c, w, h, rng, ink, band, t, y_frac=0.45, n=40)
    # "stars" handled by draw_sky; others are no-ops here.


# --- Layer 5: seamless bottom feather ---------------------------------------
def feather_bottom(c, w, h, p):
    bg = rgb(p[0])
    g = cairo.LinearGradient(0, 0.68 * h, 0, h)
    g.add_color_stop_rgba(0, *bg, 0.0)
    g.add_color_stop_rgba(1, *bg, 1.0)
    c.save()
    c.set_source(g)
    c.rectangle(0, 0.68 * h, w, 0.32 * h)
    c.fill()
    c.set_source_rgb(*bg)
    c.rectangle(0, h - 1, w, 1)
    c.fill()
    c.restore()


# --- Recipes -----------------------------------------------------------------
_DEFAULT = {
    "Genesis": dict(sky="deep", terrain="mountains", emblem="creation_burst", motion="stars"),
    "Exodus": dict(sky="golden", terrain="dunes", emblem="pillar_of_fire", motion="mist"),
    "Psalms": dict(sky="twilight", terrain="pasture", emblem="tree_by_water", motion="mist"),
    "Ezekiel": dict(sky="night", terrain="river", emblem="ezekiel_wheels", motion="wheels"),
    "John": dict(sky="night", terrain="valley", emblem="promise_cross", motion="rays"),
    "Revelation": dict(sky="deep", terrain="river", emblem="seven_lampstands", motion="stars"),
}
_OVERRIDES = {
    ("Genesis", 1): dict(sky="deep", terrain="none", emblem="creation_burst", motion="ripples"),
    ("Genesis", 3): dict(sky="twilight", terrain="pasture", emblem="eden_canopy", motion="stars"),
    ("Exodus", 3): dict(sky="golden", terrain="mountains", emblem="burning_bush", motion="embers"),
    ("Exodus", 14): dict(sky="deep", terrain="parted_sea", emblem="pillar_of_fire", motion="ripples"),
    ("Psalms", 1): dict(sky="twilight", terrain="river", emblem="tree_by_water", motion="ripples"),
    ("Psalms", 23): dict(sky="night", terrain="pasture", emblem="shepherd_moon", motion="ripples"),
    ("Ezekiel", 1): dict(sky="night", terrain="river", emblem="ezekiel_wheels", motion="wheels"),
    ("Ezekiel", 10): dict(sky="deep", terrain="river", emblem="ezekiel_wheels_ember", motion="wheels"),
    ("John", 1): dict(sky="night", terrain="valley", emblem="promise_cross", motion="rays"),
    ("John", 15): dict(sky="twilight", terrain="pasture", emblem="true_vine", motion="mist"),
    ("Revelation", 1): dict(sky="deep", terrain="none", emblem="seven_lampstands", motion="stars"),
    ("Revelation", 22): dict(sky="twilight", terrain="river", emblem="crystal_river", motion="ripples"),
}
BOOKS_ART = set(_DEFAULT) | {b for b, _ in _OVERRIDES}


# --- Composition ------------------------------------------------------------
_PLATES = {}


def _get_plate(recipe, w, h, p):
    """Cache static sky + terrain per (recipe, w, h, palette).

    Only the dynamic layer (stars, emblems, ambient) is drawn per frame.
    """
    key = (tuple(sorted(recipe.items())), w, h, tuple(p))
    plate = _PLATES.get(key)
    if plate is None:
        if len(_PLATES) >= 32:
            _PLATES.clear()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        pc = cairo.Context(surf)
        draw_sky_gradient(pc, w, h, tuple(p), recipe["sky"])
        draw_terrain(pc, w, h, tuple(p), recipe["terrain"], 0.0)
        plate = surf
        _PLATES[key] = plate
    return plate


def render_book(c, w, h, p, t, book, chapter):
    if book not in BOOKS_ART or min(w, h) < 1:
        return False
    recipe = _OVERRIDES.get((book, chapter), _DEFAULT[book])
    c.save()
    c.rectangle(0, 0, w, h)
    c.clip()
    c.set_source_surface(_get_plate(recipe, w, h, p), 0, 0)
    c.paint()
    draw_stars(c, w, h, tuple(p), recipe["sky"], t)
    draw_emblem(c, w, h, tuple(p), recipe["emblem"], t)
    draw_ambient(c, w, h, tuple(p), recipe["motion"], t)
    feather_bottom(c, w, h, tuple(p))
    c.restore()
    return True


def has_book_art(book):
    return book in BOOKS_ART
