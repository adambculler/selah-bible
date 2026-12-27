"""Selah's chapter frontispiece. Legacy print plates and living scene adapter."""

import cairo
from functools import lru_cache
from math import sin, cos, pi

# paper, ink, quiet ink, ornament, raised, sky, horizon, sun
palettes = {
    "Vespers": (
        "151d24",
        "f2ebda",
        "a6b5b9",
        "efbd7a",
        "212c35",
        "233443",
        "c37860",
        "ffdd9b",
    ),
    "Linen": (
        "faf4e7",
        "352c29",
        "726257",
        "884327",
        "f1e8d5",
        "88a6ac",
        "f1b477",
        "fff4ce",
    ),
    "Olive": (
        "152420",
        "edead7",
        "acbcb0",
        "e6c58d",
        "243730",
        "304d4d",
        "bd925e",
        "fff0bc",
    ),
    "Ink": (
        "101115",
        "faf8f5",
        "bfbdca",
        "cbc5fb",
        "21222a",
        "302f51",
        "887399",
        "fff2db",
    ),
}


def theme_path():
    from pathlib import Path

    return Path.home() / ".local/state/omarchy/current/theme/colors.toml"


def default_theme():
    return "Omarchy" if theme_path().is_file() else "Vespers"


def rgb(value):
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))


def mix(a, b, t):
    return "".join(
        f"{round(255 * (x + (y - x) * t)):02x}" for x, y in zip(rgb(a), rgb(b))
    )


@lru_cache(maxsize=512)
def _luminance(value):
    linear = [
        x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
        for x in rgb(value)
    ]
    return sum(c * k for c, k in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(a, b):
    lo, hi = sorted((_luminance(a), _luminance(b)))
    return (hi + 0.05) / (lo + 0.05)


def ink_on(color, papers, ratio=4.5):
    """Keep the original hue; take only the tint or shade needed for contrast."""
    def fits(ink):
        return all(contrast(ink, paper) >= ratio for paper in papers)

    if fits(color):
        return color
    end = "ffffff" if contrast(papers[0], "ffffff") > contrast(papers[0], "000000") else "000000"
    lo, hi = 0, 1
    for _ in range(8):
        mid = (lo + hi) / 2
        if fits(mix(color, end, mid)):
            hi = mid
        else:
            lo = mid
    return mix(color, end, hi)


def readable(palette):
    bg, fg, quiet, accent, raised = palette[:5]

    def safe(color):
        return min(contrast(color, bg), contrast(color, raised)) >= 4.5

    if not safe(fg):
        return palettes[
            "Linen" if contrast(bg, "000000") > contrast(bg, "ffffff") else "Vespers"
        ]
    return (
        bg,
        fg,
        ink_on(quiet, (bg, raised)),
        ink_on(accent, (bg, raised)),
        raised,
    ) + palette[5:]


def gear(area, c, w, h):
    if min(w, h) <= 0:
        return
    c.save()
    c.translate(w / 2, h / 2)
    c.scale(min(w, h) / 14, min(w, h) / 14)
    tone = area.get_color()
    c.set_source_rgba(tone.red, tone.green, tone.blue, tone.alpha)
    # Whole-pixel axial teeth at 14 logical pixels, antialiased diagonals.
    for _ in range(8):
        c.line_to(-1, -5)
        c.line_to(-1, -7)
        c.line_to(1, -7)
        c.line_to(1, -5)
        c.rotate(pi / 4)
    c.close_path()
    c.new_sub_path()
    c.arc_negative(0, 0, 2, 2 * pi, 0)
    c.fill()
    c.restore()


@lru_cache(maxsize=2)
def _plates(size, p=None, sky_only=False):
    """Print each part once, at display resolution, cropped to its ink."""
    unit = size / 790
    layers = []

    def plate(x, y, w, h, begin, end):
        image = cairo.ImageSurface(
            cairo.FORMAT_ARGB32, int(w * unit) + 2, int(h * unit) + 2
        )
        ctx = cairo.Context(image)
        ctx.scale(unit, unit)
        ctx.translate(-x, -y)
        ctx.select_font_face(
            "monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD
        )
        ctx.set_font_size(max(12, 5.8 / unit))
        layers.append((image, x, y, begin, end))
        return ctx

    c = plate(-366, -410, 732, 736, 0, 0)
    sky = cairo.RadialGradient(0, -42, 10, 0, -42, 356)
    halo = rgb(p[3] if p else "543460")
    sky.add_color_stop_rgba(0, *halo, 0.13 if p else 0.46)
    sky.add_color_stop_rgba(1, *halo, 0)
    c.set_source(sky)
    c.paint()
    c.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(max(12, 5.8 / unit))
    tones = list(map(rgb, spectrum(p) if p else NIGHT))
    for i in range(63):
        x = ((i * 0.618034) % 1 - 0.5) * 700
        y = -220 + (i * 0.314159 % 1) * 181
        if x * x + (y + 12) ** 2 < 176**2:
            continue
        c.set_source_rgba(*tones[i % 7], 0.35 + 0.5 * (i % 5 == 0))
        # These tiny stars are also the cold-start plate. Use paths so that
        # the first frame doesn't have to resolve and rasterize any fonts.
        if i % 5 == 0:
            c.rectangle(x + 3, y - 8, 1.4, 7)
            c.rectangle(x + 0.2, y - 5.2, 7, 1.4)
        else:
            c.rectangle(x + 3, y - 2, 2, 2)
        c.fill()
    if sky_only:
        return layers
    hills = plate(-340, -145, 680, 155, 0, 0.38)
    cross = plate(-40, -103, 80, 110, 0.08, 0.42)
    arcs = [
        plate(-180, -200, 360, 200, 0.18 + 0.044 * (6 - k), 0.52 + 0.044 * (6 - k))
        for k in range(7)
    ]
    water = [
        plate(-330, j * 11 - 19, 660, 25, 0.32 + 0.043 * j, 0.63 + 0.043 * j)
        for j in range(1, 7)
    ]
    for j in range(-16, 7):
        y = j * 11
        for i in range(-45, 46):
            x = i * 7.2
            r = (x * x + (y + 12) ** 2) ** 0.5
            band = int((166 - r) / 10)
            s = sin(i * 0.33) + 0.52 * sin(i * 0.71) + 0.18 * cos(i * 2.1)
            ridge = -0.32 * abs(x) + 14 * s + 9
            ch = " "
            ink = None
            if y <= 0 and y >= ridge:
                ch = (
                    ("/" if i > 0 else chr(92))
                    if y - ridge < 11
                    else " .:+-"[(i * 37 + j * 13) % 5]
                )
                ink = rgb(p[2] if p else "aac9e4" if y - ridge < 11 else "657597")
            elif -166 <= y <= -12 and 96 < r <= 166:
                ch = "*+=:~+*"[band]
                ink = tones[band]
            elif j >= 1 and abs(i) < 44 - j * 4 and (i * 23 + j * 17) % 11 < 7 - j // 2:
                ch = "~" if j % 2 else "-"
                ink = (
                    tones[(abs(i) + j) % 7]
                    if abs(i) < 10 - j
                    else rgb(p[2] if p else "7585a5")
                )
            elif abs(x) < 53 and abs(y + 44) < 38:
                if abs(x) < 4 and -78 <= y <= -11:
                    ch = "|"
                    ink = rgb("ffedc6")
                if j == -5 and abs(i) <= 3:
                    ch = "+" if i == 0 else "-"
                    ink = rgb("ffedc6")
            if ink and ch != " ":
                if j > 0:
                    target = water[j - 1]
                elif y >= ridge:
                    target = hills
                elif ink == rgb("ffedc6"):
                    target = cross
                else:
                    target = arcs[band]
                target.set_source_rgb(*(rgb(p[3]) if p and target is cross else ink))
                target.move_to(x - 3.6, y)
                target.show_text(ch)
    title = plate(-160, 82, 320, 98, 0.54, 1)
    title.select_font_face("Noto Serif")
    title.set_font_size(70)
    title.set_source_rgb(*rgb(p[1] if p else "fff1d6"))
    for i, char in enumerate("SELAH"):
        ext = title.text_extents(char)
        title.move_to((i - 2) * 54 - ext.x_advance / 2, 158)
        title.show_text(char)
    return layers


def illuminate(c, w, h, t, p=None):
    """Reveal the valley, then the bow and its reflection, then the title."""
    if min(w, h) <= 0:
        return
    size = max(1, round(min(w, 790 * h / 490, 1066)))
    unit = size / 790
    c.save()
    c.set_source_rgb(*rgb(p[0] if p else "0b0d18"))
    c.paint()
    for image, x, y, begin, end in _plates(size, p, t <= 0):
        if end and t <= begin:
            continue
        a = 1 if t >= end else (t - begin) / (end - begin)
        a = a * a * (3 - 2 * a)
        left, top = round(w / 2 + x * unit), round(h / 2 + y * unit)
        c.save()
        c.rectangle(left, top, image.get_width(), image.get_height())
        c.clip()
        c.set_source_surface(image, left, top)
        c.paint_with_alpha(a)
        c.restore()
    c.restore()


def opening(c, w, h, p, t, kind, verse=""):
    if min(w, h) <= 0:
        return
    if kind.startswith("Promise"):
        if kind.endswith("Night"):
            p = ("0b0d18", *palettes["Vespers"][1:])
        from ascii_engine import render

        return render(c, w, h, p, t * 3.2, verse=verse)

    def ease(a, b):
        u = max(0, min(1, (t - a) / (b - a)))
        return u * u * (3 - 2 * u)

    c.save()
    c.set_source_rgb(*rgb(p[0]))
    c.paint()
    plain = kind == "Plain"
    if not plain:
        height = min(h * 0.72, w * 0.98)
        top = h * 0.70 - height * 0.96
        c.set_source_rgb(*rgb("202847" if kind == "Moonrise" else p[5]))
        c.rectangle(0, 0, w, top + 1)
        c.fill()
        c.save()
        c.translate(0, top)
        c.rectangle(0, 0, w, height)
        c.clip()
        scene(c, w, height, p, ease(0.04, 0.79), kind)
        c.restore()
        c.set_source_rgba(*rgb(p[0]), 1 - ease(0, 0.38))
        c.paint()
    unit = min(w / 790, h / 490, 1.35)
    c.translate(w / 2, h * (0.5 if plain else 0.823))
    c.scale(unit, unit)
    c.select_font_face("Noto Serif")
    c.set_font_size(70)
    c.set_source_rgba(*rgb(p[1]), ease(0 if plain else 0.54, 1))
    for i, char in enumerate("SELAH"):
        ext = c.text_extents(char)
        c.move_to((i - 2) * 54 - ext.x_advance / 2, 23)
        c.show_text(char)
    c.restore()


NIGHT = ("ff807d", "ffac69", "ffda83", "81e3ab", "6adced", "919fff", "d8a4ff")
DAY = ("a43447", "a95622", "87651f", "38774c", "197386", "3658a2", "864798")


def spectrum(p):
    if len(p) >= 15:
        return p[8:15]
    return DAY if contrast(p[0], "000000") > contrast(p[0], "ffffff") else NIGHT


def genre(book):
    return sum(book >= edge for edge in (5, 17, 22, 39, 43, 65))


@lru_cache(maxsize=8)
def plates(g, p):
    colors = tuple(rgb(k) for k in spectrum(p))
    sheets = []

    def layer():
        sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 920, 144)
        sheets.append(sheet)
        ctx = cairo.Context(sheet)
        ctx.translate(460, 0)
        ctx.select_font_face("monospace")
        return ctx

    def glow(x, y, r, col, alpha):
        shade = cairo.RadialGradient(x, y, 0, x, y, r)
        shade.add_color_stop_rgba(0, *colors[col % 7], alpha)
        shade.add_color_stop_rgba(1, *colors[col % 7], 0)
        ctx.set_source(shade)
        ctx.rectangle(x - r, y - r, 2 * r, 2 * r)
        ctx.fill()

    def mark(x, y, text, i, alpha=1, size=10):
        ctx.set_font_size(size)
        ctx.set_source_rgba(*colors[i % 7], alpha)
        ctx.move_to(x - len(text) * size * 0.3, y)
        ctx.show_text(text)

    ctx = layer()
    tone = (2, 1, 4, 0, 5, 4, 6)[g]
    glow(0, 35, 390, tone, 0.105)
    for j in range(136):
        x = (j * 263 + g * 83) % 852 - 426
        y = 7 + (j * j * 17 + g * 15) % 79
        mark(x, y, "+..*.:."[j % 7], j, 0.26 + 0.42 * (j % 4) / 3, 7 + j % 5)
    glow(0, 67, 77, 2 if g != 2 else 4, 0.31)
    if g in (0, 3):
        for i in range(-8, 9):
            for j in range(4, 12):
                mark(
                    i * j * 2.6,
                    82 - j * 6,
                    "/|\\"[(i > 0) - (i < 0) + 1],
                    (1 + j // 6),
                    0.6 - j * 0.04,
                )
    if g in (2, 3):
        # Cut only the lunar disc, keeping the sky and glow underneath intact.
        ctx.push_group()
        ctx.set_source_rgba(*colors[2 if g == 3 else 4], 0.93)
        ctx.arc(0, 49, 19, 0, 2 * pi)
        ctx.fill()
        if g == 2:
            ctx.set_operator(cairo.OPERATOR_DEST_OUT)
            ctx.set_source_rgba(0, 0, 0, 1)
            ctx.arc(7, 43, 17, 0, 2 * pi)
            ctx.fill()
        ctx.pop_group_to_source()
        ctx.paint()
    ctx = layer()
    if g in (0, 1, 3, 4):
        for j in range(3):
            for i in range(-68, 69):
                x = i * 6
                hill = abs(abs(x) - 103 - 44 * j)
                y = (
                    84
                    + j * 11
                    - max(0, 1 - hill / 104) * (49 if g == 3 else 26)
                    + 7 * sin(i * 0.19 + j * 2)
                    + 4 * sin(i * 0.52 + g)
                )
                for k in range(3):
                    mark(
                        x,
                        y + k * 7,
                        "/\\^:.."[(i + j) % 2 + 2 * k],
                        (tone + j + 3) % 7,
                        0.84 - 0.23 * k,
                    )
    if g == 4:
        for j in range(7):
            for i in range(-30, 31):
                a = i * pi / 74
                mark(
                    (182 - 7 * j) * sin(a),
                    103 - (86 - 6 * j) * cos(a),
                    "=~+"[i % 3],
                    j,
                    0.97,
                    11,
                )
    if g in (2, 4):
        for j in range(6):
            for i in range(-39, 40):
                mark(
                    8 * i + 3 * (j % 2),
                    86 + j * 8 + 2 * sin(i * 0.7 + j),
                    "~=-."[(i + j) % 4],
                    (i // 6 + j) % 7,
                    0.92 - abs(i) / 57,
                    12,
                )
    if g == 2:
        for i in range(-7, 8):
            if abs(i) < 3:
                continue
            for y in range(25 + abs(i) * 5, 88, 8):
                mark(i * 13, y, "|", i, 0.72)
    if g in (5, 6):
        for j in range(7):
            for i in range(84):
                a = i * pi / 42
                mark(
                    (65 + 25 * j) * cos(a),
                    69 + (23 + 6 * j) * sin(a),
                    "*+=:~"[i % 5] if g == 6 else ".:."[i % 3],
                    j,
                    0.55 if i % 3 else 0.88,
                    9,
                )
    ctx = layer()
    if g == 1:
        for i in range(-4, 5):
            for j, s in enumerate(("[]_[]", "| : |", "|___|")):
                mark(i * 26, 54 + abs(i) * 7 + 8 * j, s, 2 if not i else 1, 0.88, 10)
        glow(-26, 93, 31, 1, 0.58)
        mark(-26, 95, "*", 2, 1, 16)
    if g == 5:
        for i in range(8):
            for j in range(2, 9 if i % 2 == 0 else 6):
                a = i * pi / 4
                mark(10 * j * cos(a), 73 + 6 * j * sin(a), "-/|\\"[i % 4], i, 0.96, 12)
        mark(0, 14, "N", 2)
        mark(0, 139, "S", 2)
        mark(-99, 73, "W", 2)
        mark(99, 73, "E", 2)
    if g == 6:
        for i in range(-3, 4):
            x = 57 * i
            y = 54 + 24 * cos(i * pi / 3)
            glow(x, y, 27, i, 0.6)
            mark(x, y + 4, "*", i, 1, 21)
    motifs = [
        (" __   __ ", "/  | |  \\", "|--| |--|", "|__| |__|"),
        (" _i_ ", "|:::|", "| H |"),
        (".  *  .",),
        (" .----. ", "( ==== )", " '----' "),
        ("  |  ", "--+--", "  |  ", "  |  "),
        ("*",),
        ("+",),
    ]
    for i, s in enumerate(motifs[g]):
        mark(0, (27, 29, 81, 73, 57, 76, 54)[g] + 13 * i, s, 2 if g != 2 else 4, 1, 15)
    return sheets


def panel_art(c, w, h, p, title=""):
    """Artwork strip for a panel header, from the existing genre plates.

    Genre is chosen deterministically from the title so each panel keeps
    its own sky/landscape across theme changes and reopenings.
    """
    if min(w, h) <= 0:
        return
    sky, terrain, _ = plates(sum(map(ord, title)) % 7, tuple(p))
    light = contrast(p[0], "000000") > contrast(p[0], "ffffff")
    c.save()
    c.rectangle(0, 0, w, h)
    c.clip()
    c.push_group()
    c.save()
    scale = h / sky.get_height()
    c.translate((w - sky.get_width() * scale) / 2, 0)
    c.scale(scale, scale)
    for sheet, opacity in ((sky, 1 if light else 0.85), (terrain, 0.8 if light else 0.65)):
        c.set_source_surface(sheet, 0, 0)
        c.paint_with_alpha(opacity)
    c.restore()
    c.pop_group_to_source()
    # Fade into the actual drawer, not an opaque stripe of canvas color.
    fade = cairo.LinearGradient(0, h * 0.58, 0, h)
    fade.add_color_stop_rgba(0, 1, 1, 1, 1)
    fade.add_color_stop_rgba(1, 1, 1, 1, 0)
    c.mask(fade)
    c.restore()


def vignette(c, w, h, p, t, book=0, chapter=1):
    if min(w, h) <= 0:
        return
    c.save()
    c.translate(w / 2, 0)
    c.scale(min(1, w / 560, h / 144), h / 144)
    fade = cairo.LinearGradient(0, 0, 0, 144)
    fade.add_color_stop_rgba(0, 1, 1, 1, 1)
    fade.add_color_stop_rgba(0.68, 1, 1, 1, 1)
    fade.add_color_stop_rgba(1, 1, 1, 1, 0)
    for i, sheet in enumerate(plates(genre(book), tuple(p))):
        amount = min(1, max(0, (t - 0.14 * i) / 0.72))
        c.push_group()
        c.set_source_surface(sheet, -460, 4 * (1 - amount))
        c.mask(fade)
        c.pop_group_to_source()
        c.paint_with_alpha(1 - (1 - amount) ** 3)
    c.restore()


def scene(c, w, h, p, t, kind):
    if min(w, h) <= 0:
        return
    if kind.startswith("Promise"):
        return vignette(c, w, h, p, t)
    bg, ink, muted, accent, panel, sky, horizon, sun = map(rgb, p[:8])

    def color(col, a=1):
        c.set_source_rgba(*col, a)

    def disk(x, y, r, col, a=1):
        color(col, a)
        c.arc(x, y, r, 0, 2 * pi)
        c.fill()

    c.save()
    c.scale(h, h)
    width = w / h
    x = width / 2
    c.translate(x, 0)
    color(bg)
    c.paint()
    if kind == "Plain":
        c.restore()
        return
    night = kind == "Moonrise"
    if night:
        sky, horizon, sun = rgb("202847"), rgb("777799"), rgb("fff3d8")
    g = cairo.LinearGradient(0, 0, 0, 1)
    for fraction, col in [(0, sky), (0.69, horizon), (1, bg)]:
        g.add_color_stop_rgb(fraction, *col)
    c.set_source(g)
    c.paint()
    y = 0.46 + 0.28 * (1 - t)
    glow = cairo.RadialGradient(0, y, 0.12, 0, y, 0.74)
    glow.add_color_stop_rgba(0, *sun, 0.35)
    glow.add_color_stop_rgba(1, *sun, 0)
    c.set_source(glow)
    c.paint()
    for i in range(47):
        u = (i * 0.618034 % 1 - 0.5) * width
        v = 0.04 + 0.43 * (i * 0.373 % 1)
        if abs(u) > 0.39:
            disk(u, v, 0.002 + i % 4 * 0.001, sun, (0.65 if night else 0.33) * t)
    if night:
        c.push_group()
        disk(0, y, 0.154, sun)
        c.save()
        c.set_operator(cairo.OPERATOR_DEST_OUT)
        disk(0.049, y - 0.042, 0.135, sky)
        c.restore()
        c.pop_group_to_source()
        c.paint()
    else:
        disk(0, y, 0.154, sun)
    c.set_line_width(max(1 / h, 0.004))
    ray = accent if not night and contrast(p[7], p[5]) < 2 else sun
    for r in (0.19, 0.26, 0.335):
        color(ray, 0.34 * t)
        c.arc(0, y, r, pi, 2 * pi)
        c.stroke()
    for i in range(37):
        a = i * pi / 36
        r = 0.365 + 0.027 * (i % 3 == 0)
        c.move_to(0.345 * cos(a), y - 0.345 * sin(a))
        c.line_to(r * cos(a), y - r * sin(a))
    color(ray, 0.55 * t)
    c.stroke()
    # A valley with four ridgelines, a narrow sea and reflected light.
    for j in range(4):
        if j == 2:
            color(sky, 0.7)
            c.rectangle(-x, 0.67, width, 0.33)
            c.fill()
            for i in range(15):
                color(sun, 0.65 - i * 0.03)
                c.rectangle(
                    0.045 * sin(i * 7) - 0.1,
                    0.68 + i * 0.014,
                    0.19 + 0.09 * sin(i * 3.6),
                    0.005,
                )
                c.fill()
        c.move_to(-x, 1)
        for i in range(181):
            u = i * width / 180 - x
            z = u + 0.04 * (1 - t) * (j + 1)
            v = (
                0.595
                + 0.122 * j
                - min(0.37, abs(u) * 0.29)
                + 0.045 * sin(z * 6 + j * 4)
                + 0.021 * sin(z * 13 + j)
                + 0.009 * sin(z * 38 + j)
            )
            c.line_to(u, v)
        c.line_to(x, 1)
        c.close_path()
        color(bg, [0.38, 0.66, 0.84, 1][j])
        c.fill()
    c.restore()
