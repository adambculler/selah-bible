"""Promise. All coordinates are logical pixels, time in frame-clock seconds."""

import cairo
from math import sin, cos, pi, tau
from functools import lru_cache
from random import Random
from time import perf_counter
from art import rgb, spectrum


def ramp(x):
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


def glow(c, x, y, r, color, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *color, a)
    g.add_color_stop_rgba(1, *color, 0)
    c.set_source(g)
    c.rectangle(x - r, y - r, 2 * r, 2 * r)
    c.fill()


@lru_cache(256)
def mask(s, size):
    surf = cairo.ImageSurface(cairo.FORMAT_A8, size * 2, size * 2)
    c = cairo.Context(surf)
    c.select_font_face("DejaVu Sans" if s == "✦" else "DejaVu Sans Mono", 0, 1)
    c.set_font_size(size)
    x, y, w, h, *_ = c.text_extents(s)
    c.move_to(round(size - x - w / 2), round(size - y - h / 2))
    c.show_text(s)
    return surf


def cell(c, x, y, s, col, alpha=1, size=9):
    if alpha <= 0.01:
        return
    c.set_source_rgba(*col, alpha)
    c.mask_surface(mask(s, size), round(x) - size, round(y) - size)


def write(c, x, y, text, size, col, a=1, font="DejaVu Sans Mono"):
    c.select_font_face(font)
    c.set_font_size(size)
    width = c.text_extents(text).x_advance
    if width > 1.86 * x:
        c.set_font_size(size * x * 1.86 / width)
        width = c.text_extents(text).x_advance
    c.set_source_rgba(*col, a)
    c.move_to(round(x - width / 2), round(y))
    c.show_text(text)


class Field:
    def __init__(self, w, h, p, genre):
        self.w = w
        self.h = h
        self.g = genre
        self.full = genre == -1
        self.x = w / 2
        self.n = max(150, min(190, round(w / 6)))
        self.rows = max(48, min(62, round(h / 12)))
        self.dx = w / self.n
        self.dy = h / self.rows
        self.size = 9 if self.full else 7
        self.base = h * (0.55 if self.full else 0.76)
        self.span = min(w * 0.347, self.base * 1.58)
        self.rise = min(self.base * 0.79, self.span * 0.90 if self.full else self.span)
        self.paper, self.ink, self.quiet, self.gold = map(rgb, p[:4])
        self.band = list(map(rgb, spectrum(p)))
        self.gold = tuple(0.84 * x + 0.16 * y for x, y in zip(self.band[2], self.ink))
        self.rng = Random(73)
        self.stars = [
            (
                self.rng.random() * w,
                self.rng.random() * self.base * 0.9,
                self.rng.random() * tau,
                self.rng.uniform(0.6, 2),
            )
            for _ in range(186 if self.full else 100)
        ]
        self.sky = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        c = cairo.Context(self.sky)
        c.set_source_rgb(*self.paper)
        c.paint()
        # Low-frequency nebula: rasterize at quarter scale, sample once.
        mist = cairo.ImageSurface(cairo.FORMAT_ARGB32, w // 4 + 1, h // 4 + 1)
        m = cairo.Context(mist)
        m.scale(0.25, 0.25)
        glow(m, w * 0.41, h * 0.05, h * 0.64, self.band[6], 0.125)
        glow(m, w * 0.65, h * 0.26, h * 0.5, self.band[4], 0.115)
        c.scale(4, 4)
        c.set_source_surface(mist)
        c.paint()
        # A few faint points of first light before font masks are needed.
        c.identity_matrix()
        c.set_source_rgba(*self.ink, 0.32)
        for x, y, _, _ in self.stars[::4]:
            c.rectangle(round(x), round(y), 1, 1)
        c.fill()
        self.layers = {}
        self.warmup = None

    def layer(self, key, fn, y, height, pad=0):
        if key not in self.layers:
            s = cairo.ImageSurface(
                cairo.FORMAT_ARGB32, self.w + 2 * pad, int(height) + 2
            )
            ctx = cairo.Context(s)
            ctx.translate(pad, -int(y))
            fn(ctx)
            self.layers[key] = s
        return self.layers[key]

    def stars_at(self, c, t):
        for i, (x, y, f, v) in enumerate(self.stars):
            a = (0.5 + 0.5 * sin(t * v + f)) * ramp((t - 0.04 * f) / 0.46)
            if a > 0.88 and i % 5 == 0:
                glow(c, x, y, 11, self.band[i % 7], (a - 0.88) * 2)
            cell(
                c,
                x,
                y,
                ".·+*✦"[int(a * 4.1)],
                self.ink if i % 3 else self.band[i % 7],
                0.12 * ramp(t / 0.5) + a * 0.72,
                self.size + (2 if i % 5 == 0 else 0),
            )
        u = (t - 0.45) / 0.46
        if self.full and 0 < u < 1:
            for j, s in enumerate("···---*"):
                cell(
                    c,
                    self.w * (0.92 - 0.29 * u) - j * 6,
                    self.h * (0.034 + 0.155 * u) + j * 3,
                    s,
                    self.ink,
                    sin(pi * u) * (0.2 + j * 0.13),
                    12,
                )

    def ridge(self, c, k):
        for _ in self.ridge_steps(c, k):
            pass

    def ridge_steps(self, c, k):
        rng = Random(177 + k)
        dx = max(4, self.dx)
        dy = max(4, min(self.dy, 8 if self.full else 5))
        base = self.base
        for i in range(-6, self.n + 7):
            x = i * dx
            z = (x - self.x) / self.x
            slope = (
                0.68 * abs(z)
                + 0.28 * abs(sin(6 * z))
                + 0.14 * sin(15 * z + k)
                + 0.061 * sin(41 * z - k * 4)
                + rng.uniform(-0.04, 0.04)
            )
            high = round(
                max(0, base * ((0.65 - k * 0.115) * slope + 0.08 - k * 0.016)) / dy
            )
            y = base - high * dy
            c.set_source_rgb(*self.paper)
            c.rectangle(
                round(x - dx / 2),
                y,
                round(x + dx / 2) - round(x - dx / 2),
                base - y + 1,
            )
            c.fill()
            hue = self.band[(5, 6, 4, 3, 5)[k]]
            for j in range(high + 1):
                s = rng.choice(
                    "^/\\" if not j else ("░▒▓/\\" if (i + j) % 9 < 3 else ".:░-")
                )
                cell(
                    c,
                    x,
                    y + j * dy,
                    s,
                    hue if j else self.ink,
                    (0.36 + 0.095 * k) * (1 - 0.65 * j / (high + 1)),
                    self.size,
                )

            if i % 12 == 0:
                yield

    def prepare(self):
        # Spend the quiet starfield frames building the densest plates. Publish
        # only complete surfaces: a seek or late frame can always draw directly.
        for k in range(5):
            key = ("ridge", k)
            if key in self.layers:
                continue
            surface = cairo.ImageSurface(
                cairo.FORMAT_ARGB32, self.w + 44, int(self.base + 6) + 2
            )
            ctx = cairo.Context(surface)
            ctx.translate(22, 0)
            for _ in self.ridge_steps(ctx, k):
                yield
                if key in self.layers:
                    break
            else:
                self.layers[key] = surface
        for i in range(7):
            yield from self.build_bow(i)

    def mountains(self, c, t):
        for k in range(5):
            a = ramp((t - 0.25 - 0.085 * k) / 0.61)
            if not a:
                continue
            s = self.layer(
                ("ridge", k), lambda ctx: self.ridge(ctx, k), 0, self.base + 6, 22
            )
            c.set_source_surface(
                s, round(-22 + (4 - k) * 4 * (1 - a)), round((k + 1) * 6 * (1 - a))
            )
            c.paint_with_alpha(a)

    def valley(self, c, t):
        if t >= 1.2:
            s = self.layer(
                "valley", lambda ctx: self.mountains(ctx, 1.2), 0, self.base + 8
            )
            c.set_source_surface(s)
            c.paint()
        else:
            self.mountains(c, t)
        for i in range(51):
            x = (i * 47 + t * 8) % (self.w + 25) - 12
            cell(
                c,
                x,
                self.base - 3 - (i % 3) * self.size + sin(i + t) * 2,
                "~≈~- "[i % 5],
                self.quiet,
                0.45 * ramp((t - 0.45) / 0.75),
                self.size,
            )

    def rays(self, c, t, sun=False):
        a = ramp((t - 0.75) / 0.85)
        x = self.x
        y = self.base - self.rise * (0.27 if sun else 0.37)
        d = self.rise
        if not a:
            return
        if sun:
            y += d * 0.07 * cos(0.65 * t)
        radius = round(d * 0.67)
        if not radius:
            return
        if "halo" not in self.layers:
            halo = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2 * radius, 2 * radius)
            glow(cairo.Context(halo), radius, radius, radius, self.gold, 0.48)
            self.layers["halo"] = halo
        c.set_source_surface(self.layers["halo"], round(x - radius), round(y - radius))
        c.paint_with_alpha(a * (0.8 + 0.125 * sin(t * 2)))
        for i in range(-4, 5):
            vx = (i + 0.48 * sin(t * 0.72 + i)) * d * 0.26
            for j in range(1, 16):
                cell(
                    c,
                    x + vx * j / 16,
                    y + (self.base - y) * j / 16,
                    "|" if i == 0 else "/" if i < 0 else "\\",
                    self.gold,
                    a * (0.27 - j * 0.013),
                    self.size,
                )
        if sun:
            c.set_source_rgba(*self.gold, a)
            c.arc(x, y, d * 0.17, 0, tau)
            c.fill()
            return
        step = max(3, d / 30)
        glow(c, x, y, step * 5, self.gold, 0.85 * a)
        for i in range(-5, 12):
            cell(c, x, y + i * step, "█", self.gold, a, max(5, round(step * 1.19)))
            if abs(i) < 5:
                cell(c, x + i * step, y, "█", self.gold, a, max(5, round(step * 1.19)))
        cell(c, x, y, "✦", self.ink, a, round(step * 2.7))

    def arc(self, i, u):
        return self.x - (self.span - i * self.rise * 0.037) * cos(
            u * pi
        ), self.base - self.rise * (1 - i * 0.039) * sin(u * pi)

    def build_bow(self, i):
        # Spread the three glow passes over adjacent early frames. The
        # fallback below drains this generator immediately for static prints.
        col = self.band[i]
        top = int(self.base - self.rise - 14)
        plate = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.w, int(self.rise + 23) + 2)
        ctx = cairo.Context(plate)
        ctx.translate(0, -top)
        n = max(90, round(self.span * 0.61))
        points = [self.arc(i, j / n) for j in range(n + 1)]
        for point in points:
            ctx.line_to(*point)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        for width, alpha in ((22, 0.075), (9, 0.20), (2, 0.29)):
            ctx.set_line_width(width if self.full else width * 0.42)
            ctx.set_source_rgba(*col, alpha)
            ctx.stroke_preserve()
            yield
        ctx.new_path()
        for j, point in enumerate(points):
            cell(ctx, *point, "▓▒*+=:~"[j % 7], col, 0.96, self.size)
        self.layers["arc", i] = plate
        yield

    def arc_plate(self, c, i, a=1):
        if ("arc", i) not in self.layers:
            for _ in self.build_bow(i):
                pass
        s = self.layers["arc", i]
        top = int(self.base - self.rise - 14)
        c.save()
        c.rectangle(0, 0, self.arc(i, a)[0] + 9, self.h)
        c.clip()
        c.set_source_surface(s, 0, top)
        c.paint()
        c.restore()

    def rainbow(self, c, t):
        if t >= 2.2:

            def prism(ctx):
                for i in range(7):
                    self.arc_plate(ctx, i)

            s = self.layer("prism", prism, 0, self.base + 12)
            c.set_source_surface(s)
            c.paint()

        for i, col in enumerate(self.band):
            a = ramp((t - 1 - 0.07 * i) / 0.78)
            if not a:
                continue

            if t < 2.2:
                self.arc_plate(c, i, a)
            u = ((t - 2.2) * 0.23 + i * 0.048) % 1 if a == 1 else a
            x, y = self.arc(i, u)
            glow(c, x, y, self.size * 1.8, col, 0.62)
            cell(c, x, y, "✦", self.ink, 0.95, self.size + 2)

    def water(self, c, t):
        step = min(self.dy * 0.86, self.h * 0.013 if self.full else 3.2)
        for j in range(10):
            y = self.base + step * (j + 1)
            a = ramp((t - 1 - j * 0.055) / 0.65) * (1 - j * 0.078)
            if not a:
                continue

            # Advect a dense strip independently for each depth; the pillar
            # is painted separately so it never follows the current.
            def ripples(ctx):
                for k in range(119):
                    x = self.x + self.span * 2.52 * (
                        (k + 0.32 * sin(k + j)) / 118 - 0.5
                    )
                    col = self.band[int(abs(x - self.x) / self.span * 9 + j * 0.32) % 7]
                    cell(
                        ctx,
                        x,
                        7,
                        "~≈-="[(k + j) % 4],
                        col,
                        0.73 + 0.25 * sin(j + k),
                        self.size + 1,
                    )

            strip = self.layer(("sea", j), ripples, 0, 14)
            c.save()
            c.rectangle(0, round(y) - 7, self.w, strip.get_height())
            c.clip()
            c.set_source_surface(
                strip, round((6 + j * 0.7) * sin(t * 1.34 + j)), round(y) - 7
            )
            c.paint_with_alpha(a * (0.83 + 0.16 * sin(t * 2 + j)))
            c.restore()
            for i in range(-2, 3):
                cell(
                    c,
                    self.x + sin(j + t * 2) * (3 + j) + i * (4 + j),
                    y,
                    "~=-"[i % 3],
                    self.gold,
                    a * (1 - 0.2 * abs(i)),
                    self.size + 1,
                )

    def signature(self, c, t, verse):
        unit = min(self.h / 680, self.w / 700, 1.45)
        y = self.h * 0.817
        for i, s in enumerate("SELAH"):
            u = (t - 1.9 - i * 0.21) / 0.2
            if u < 0:
                continue
            x = self.x + (i - 2) * 49 * unit
            if u < 1:
                cell(
                    c,
                    x,
                    y - unit * 20,
                    "░▒▓"[int(3 * u)],
                    self.band[i],
                    0.78,
                    round(35 * unit),
                )
            else:
                write(c, x, y, s, 64 * unit, self.ink, 1, "Noto Serif")
        write(
            c,
            self.x,
            self.h * 0.875,
            "// OFFLINE SCRIPTURE INSTRUMENT",
            max(9, 11 * unit),
            self.quiet,
            ramp((t - 2.8) / 0.4),
        )
        if verse:
            write(
                c,
                self.x,
                self.h * 0.947 + sin(t * 0.67) * 2,
                verse,
                16 * unit,
                self.ink,
                ramp((t - 2.60) / 0.40)
                * ramp((12 - t % 12) / 0.6)
                * ramp(t % 12 / 0.6),
                "Noto Serif",
            )

    def emblem(self, c, t):
        x = self.x
        y = self.h * 0.485
        gold = self.gold
        if self.g == 0:
            glow(c, x, y, 74, gold, 0.7)
            for j in range(19):
                for i in range(-1, 2):
                    cell(
                        c,
                        x + (i + sin(j * 0.35 + t)) * (3 + j * 0.28),
                        111 - 4 * j,
                        "▒▓░"[i],
                        gold if j < 13 else self.ink,
                        0.72 + 0.25 * sin(t * 3 + j),
                    )
        elif self.g == 1:
            for k in range(4):
                for j in range(4):
                    for i in range(-27 + k * 6, 28 - k * 6):
                        cell(
                            c,
                            x + i * 6,
                            111 - k * 18 - j * 5,
                            "▀" if j == 3 and i % 2 else "▒" if (i + j) % 4 else "░",
                            self.band[k],
                            0.68,
                        )
                for side in (-1, 1):
                    u = x + (25 - 6 * k) * 6 * side
                    v = 88 - k * 18
                    glow(c, u, v, 25, gold, 0.55 + 0.25 * sin(t * 5 + k))
                    cell(c, u, v, "✦", gold, 1, 12)
        elif self.g == 2:
            c.push_group()
            c.set_source_rgb(*gold)
            c.arc(x - 107, 55, 27, 0, tau)
            c.fill()
            c.set_operator(cairo.OPERATOR_DEST_OUT)
            c.arc(x - 97, 47, 26, 0, tau)
            c.fill()
            c.set_operator(cairo.OPERATOR_OVER)
            c.pop_group_to_source()
            c.paint()
            for i in range(21):
                for j in range(3 + i // 2):
                    cell(
                        c,
                        x + i * 6 - 44,
                        106 - j * 7,
                        "|",
                        self.band[i % 7],
                        0.62 + 0.37 * sin(t * 2 - i * 0.7),
                    )
        elif self.g == 5:
            for i in range(3):
                c.save()
                c.translate(x, y)
                c.rotate((i - 1) * 0.19)
                c.scale(min(230, x * 0.8), 38)
                c.arc(0, 0, 1, 0, tau)
                c.restore()
                c.set_line_width(1)
                c.set_source_rgba(*self.band[i + 3], 0.6)
                c.stroke()
            for i in range(8):
                u = i * pi / 4 + t * 0.18
                for j in range(1, 10 if not i % 2 else 6):
                    cell(
                        c,
                        x + cos(u) * 6 * j,
                        y + sin(u) * 6 * j,
                        "✦" if j == 9 else "+",
                        gold,
                        0.78,
                    )
                glow(c, x + cos(u) * 146, y + sin(u) * 38, 16, self.band[i % 7], 0.5)
        elif self.g == 6:
            for i, col in enumerate(self.band):
                for j in range(64):
                    u = j * tau / 64
                    r = 14 + i * 6 + sin(t * 2 - i * 0.35) * 4
                    cell(
                        c,
                        x + cos(u) * r * 2.2,
                        y + sin(u) * r,
                        "+" if j % 4 == 0 else ":",
                        col,
                        0.8,
                        7,
                    )
                u = i * tau / 7 - pi / 2
                v = x + cos(u) * 139
                z = y + sin(u) * 59
                glow(c, v, z, 22, col, 0.8)
                cell(c, v, z, "✦", gold, 1, 16)

    def paint(self, c, t, verse):
        if self.full and not t:
            c.set_source_surface(self.sky)
            c.paint()
            return
        if self.full and t < 1 and ("arc", 6) not in self.layers:
            if self.warmup is None:
                self.warmup = self.prepare()
            deadline = perf_counter() + 0.0026
            while perf_counter() < deadline:
                next(self.warmup, None)
                if ("arc", 6) in self.layers:
                    break
        if t >= 1 or ("arc", 6) in self.layers:
            self.warmup = None
        c.set_source_surface(self.sky, 0, 0)
        c.paint()
        self.stars_at(c, t)
        if self.g in (-1, 0, 3, 4):
            self.valley(c, t)
        if self.g in (-1, 4, 3):
            self.rays(c, t, self.g == 3)
        if self.g in (-1, 4):
            self.rainbow(c, t)
        if self.g in (-1, 2, 4):
            self.water(c, t)
        if self.full:
            self.signature(c, t, verse)
        else:
            self.emblem(c, t)
            for vertical in (True, False):
                grad = cairo.LinearGradient(
                    0, 0, 0 if vertical else self.w, self.h if vertical else 0
                )
                for pos, a in ((0, 1), (0.14, 0), (0.85, 0), (1, 1)):
                    grad.add_color_stop_rgba(pos, *self.paper, a)
                c.set_source(grad)
                c.paint()


@lru_cache(2)
def field(w, h, p, g):
    return Field(w, h, p, g)


def render(c, w, h, p, t, g=-1, verse=""):
    if min(w, h) < 1:
        return
    c.save()
    c.rectangle(0, 0, w, h)
    c.clip()
    if h <= 26:
        ink = rgb(p[3])
        for i in range(-34, 35):
            cell(
                c,
                w / 2 + i * 7,
                h / 2 + 2 * sin(i * 0.25 + t),
                "~",
                ink,
                0.38 * (1 - abs(i) / 35),
            )
    else:
        field(w, h, tuple(p), g).paint(c, t, verse)
    c.restore()
