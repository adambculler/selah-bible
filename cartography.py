"""Pan and zoom an offline Natural Earth plate. The trace connects sightings, not roads."""

import cairo, math
from ui import Gtk, Gdk, Pango, button, label, box, describe
from studio import animate, flow, clear
from art import rgb, spectrum
import atlas
from ascii_engine import cell, glow


class Map:
    def __init__(self, r, active, route, index, large):
        self.reader = r
        self.large = large
        self.points = atlas.sites()
        self.by_name = {p["name"]: p for p in self.points}
        self.route = route
        self.full = r.building_canvas
        self.labels = []
        self.verse = {p["name"] for p in atlas.match(*r.place)}
        self.by_name.update(
            {
                n: dict(name=n, x=x, y=y, modern=desc, confidence="illustrative")
                for n, (x, y, desc) in atlas.markers.items()
            }
        )
        self.stops = (
            [(n, q) for n, q, _ in atlas.stories[route]]
            if route in atlas.stories
            else {**atlas.journeys, **atlas.voyages}.get(route, [])
        )
        self.index = index
        self.active = self.stops[index][0] if self.stops else active
        self.seconds = 0
        self.hovered = None
        self.plate = None
        self.phase = 1
        self.pins = []
        p = self.by_name.get(self.active)
        self.zoom = 1
        self.overview = True
        self.flight = None
        self.pan = (0, 0)
        self.cx, self.cy, self.span = 35.38, 32.35, 3.6
        if route in atlas.voyages or (route or "").startswith("Paul ·"):
            self.cx, self.cy, self.span = 28, 37, 14
        elif p and not (34 < p["x"] < 36.8 and 30.9 < p["y"] < 33.9):
            self.cx, self.cy = p["x"], p["y"]

    def change(self, factor):
        self.flight = None
        self.overview = False
        self.phase = 1
        new = max(0.12, min(40, self.zoom * factor))
        self.pan = tuple(a * new / self.zoom for a in self.pan)
        self.zoom = new
        self.area.queue_draw()

    def reset(self):
        self.pan = (0, 0)
        self.phase = 1
        self.zoom = 1
        self.overview = True
        self.flight = None
        self.area.queue_draw()

    def advance(self, d):
        i = self.index + d
        if not 0 <= i < len(self.stops):
            return
        name, q = self.stops[i]
        r = self.reader
        if not r.bible.resolve(r.ed, q):
            self.info.set_text(q + " · not numbered in " + r.ed)
            return
        if self.full:
            self.index = i
            self.active = name
            self.fly()
            return
        origin = r.place
        route = self.route
        large = self.large
        r.find(q)
        r.studio(2, lambda: show(r, name, route, i, large), wide=large)

        def previous():
            if r.trail and r.trail[-1][1:4] == origin:
                r.back()
            r.studio(
                2, lambda: show(r, self.active, route, self.index, large), wide=large
            )

        r.crumbs.append((2, previous, large, 0))
        r.side.get_first_child().prepend(
            button("← Back", r.studio_back, style="compact")
        )

    def project(self, x, y):
        return self.w / 2 + self.pan[0] + (
            x - self.cx
        ) * 0.84 * self.scale, self.h / 2 + self.pan[1] + (self.cy - y) * self.scale

    def background(self, ctx, w, h):
        p = self.reader.palette
        col = spectrum(p)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        data = atlas.geography()
        ctx.set_source_rgb(*rgb(p[0]))
        ctx.paint()
        ctx.set_source_rgba(*rgb(col[5]), 0.24)
        ctx.paint()

        def path(line):
            ctx.new_path()
            ctx.move_to(*self.project(*line[0]))
            for point in line[1:]:
                ctx.line_to(*self.project(*point))

        # Sample a water-only coverage mask once per projection. Do not
        # hatch roads, labels or the land behind the shoreline.
        water = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
        mask = cairo.Context(water)
        mask.paint()
        mask.set_operator(cairo.OPERATOR_CLEAR)
        ctx.set_line_width(0.7)
        for line in data["land"]:
            path(line)
            ctx.close_path()
            mask.append_path(ctx.copy_path())
            mask.fill()
            ctx.set_source_rgb(*rgb(p[4]))
            ctx.fill_preserve()
            ctx.set_source_rgba(*rgb(col[4]), 0.16)
            ctx.set_line_width(3.5)
            ctx.stroke_preserve()
            ctx.set_line_width(1)
            ctx.set_source_rgba(*rgb(col[4]), 0.8)
            ctx.stroke()
        mask.set_operator(cairo.OPERATOR_OVER)
        for name, lines in data["waters"].items():
            for line in lines:
                path(line)
                mask.append_path(ctx.copy_path())
                ctx.set_source_rgba(*rgb(col[4]), 0.36)
                if name == "Jordan":
                    mask.set_line_width(6)
                    mask.stroke()
                    ctx.set_line_width(3)
                    ctx.stroke_preserve()
                else:
                    mask.fill()
                    ctx.close_path()
                    ctx.fill_preserve()
                ctx.set_source_rgba(*rgb(col[4]), 0.92)
                ctx.set_line_width(1.25)
                ctx.stroke()
        stride_bytes = water.get_stride()
        buf = water.get_data()
        self.wavelets = [
            (x, y)
            for y in range(9, h - 8, 14)
            for x in range(10 + y % 13, w - 12, 26)
            if buf[y * stride_bytes + x] > 200
        ]
        if "Jordan" in data["waters"]:
            for line in data["waters"]["Jordan"]:
                last = None
                for point in line:
                    x, y = self.project(*point)
                    if (
                        0 < x < w
                        and 0 < y < h
                        and (not last or math.dist((x, y), last) > 16)
                    ):
                        last = x, y
                        self.wavelets.append(last)
        ctx.set_source_rgba(*rgb(p[1]), 0.4)
        ctx.set_line_width(1)
        for i in range(-180, 181):
            x = self.project(i, 0)[0]
            if 0 < x < w:
                for j in range(-90, 91):
                    y = self.project(i, j)[1]
                    if 0 < y < h:
                        ctx.move_to(x - 4, y)
                        ctx.line_to(x + 4, y)
                        ctx.move_to(x, y - 4)
                        ctx.line_to(x, y + 4)
        ctx.stroke()
        ctx.set_source_rgba(*rgb(p[1]), 0.19)
        for y in range(8, h, 17):
            for x in range(8, w, 17):
                ctx.rectangle(x, y, 1, 1)
        ctx.fill()
        ctx.select_font_face("JetBrains Mono")
        ctx.set_font_size(11)
        ctx.set_source_rgb(*rgb(p[1]))
        ctx.move_to(w - 35, 19)
        ctx.show_text("N ↑")
        ctx.new_path()
        self.pins = []
        self.labels = []
        self.label_boxes = {}
        focus = {a for a, _ in self.stops} | {self.active} | self.verse
        ctx.set_font_size(9)
        ctx.set_source_rgba(*rgb(p[1]), 0.66)
        stride = max(1, math.ceil(48 / self.scale))
        for deg in range(0, 90, stride):
            u, v = self.project(deg, deg)
            if 40 < u < w - 35:
                ctx.move_to(u, h - 6)
                ctx.show_text(f"┴ {deg}°E")
            if 35 < v < h - 22:
                ctx.move_to(3, v)
                ctx.show_text(f"─ {deg}°N")
        for item in self.points + [
            self.by_name[n] for n in atlas.markers if n in focus
        ]:
            x, y = self.project(item["x"], item["y"])
            name = item["name"]
            if not (2 < x < w - 2 and 2 < y < h - 2):
                continue
            self.pins.append((x, y, name))
            ctx.new_path()
            if name in focus:
                glow(ctx, x, y, 13, rgb(p[3]), 0.38)
            ctx.set_line_width(1.2)
            ctx.arc(x, y, 4 if name in focus else 1.9, 0, math.tau)
            ctx.set_source_rgb(*rgb(p[3] if name in focus else p[2]))
            if item["confidence"] == "disputed":
                ctx.stroke()
            else:
                ctx.fill()
        # Keep type above the moving water and route, but off the instruments.
        self.lettering = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        ctx = cairo.Context(self.lettering)
        occupied = [(0, 0, w, 32), (0, h - 23, w, h), (0, 0, 40, h)]
        if self.full:
            hud = self.detail.get_parent()
            occupied.append((0, h - hud.get_height() - 52, hud.get_width() + 52, h))
        for x, y, name in sorted(
            self.pins, key=lambda a: (a[2] != self.active, a[2] not in focus)
        ):
            if (
                (self.overview or self.zoom <= 1.6)
                and name not in focus
                and name not in atlas.anchors
            ):
                continue
            ctx.select_font_face("JetBrains Mono", 0, 1 if name in focus else 0)
            ctx.set_font_size(13 if name in focus else 11)
            text = atlas.clean(name)
            width = ctx.text_extents(text).x_advance + 16
            gap = 14 if name in focus else 7
            for left, dy in [
                (x + gap, -7),
                (x - gap - width, -7),
                (x + gap, -24),
                (x - gap - width, 10),
                (x + gap, 10),
                (x - gap - width, -24),
            ]:
                left, top = round(left), round(y + dy)
                if not (2 < left < w - width - 2 and 2 < top < h - 20):
                    continue
                if any(
                    left < b + 5
                    and left + width + 5 > a
                    and top < d + 3
                    and top + 21 > c
                    for a, c, b, d in occupied
                ):
                    continue
                if any(
                    left - 10 < xx < left + width + 10 and top - 10 < yy < top + 25
                    for xx, yy, nn in self.pins
                    if nn != name and (nn in focus or name not in focus)
                ):
                    continue
                self.label_boxes[name] = (left, top, left + width, top + 18)
                occupied.append(self.label_boxes[name])
                ctx.new_path()
                self.labels.append(name)
                if name in focus:
                    ctx.set_source_rgba(*rgb(p[0]), 0.93)
                    ctx.set_line_width(16)
                    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                    ctx.move_to(left + 8, top + 9)
                    ctx.line_to(left + width - 8, top + 9)
                    ctx.stroke()
                    ctx.set_source_rgb(*rgb(p[3]))
                    ctx.set_line_width(1.4)
                    ctx.arc(x, y, 6, 0, math.tau)
                    ctx.stroke()
                if name not in focus:
                    # Halo the letters so nearby pins don't read as punctuation.
                    ctx.move_to(left + 8, top + 13)
                    ctx.text_path(text)
                    ctx.set_source_rgba(*rgb(p[0]), 0.88)
                    ctx.set_line_width(3)
                    ctx.stroke()
                ctx.move_to(left + 8, top + 13)
                ctx.set_source_rgb(*rgb(p[3] if name in focus else p[1]))
                ctx.show_text(text)
                break

    def draw(self, _, ctx, w, h):
        if min(w, h) < 4:
            return
        self.w, self.h = w, h
        self.scale = min(h, w * 1.1) / self.span * self.zoom
        key = (
            w,
            h,
            self.reader.palette,
            self.pan,
            self.zoom,
            self.overview,
            self.cx,
            self.cy,
            self.active,
            self.detail.get_parent().get_width() if self.full else 0,
            self.detail.get_parent().get_height() if self.full else 0,
        )
        if getattr(self, "plate_key", None) != key:
            self.plate = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            self.background(cairo.Context(self.plate), w, h)
            self.plate_key = key
        ctx.set_source_surface(self.plate)
        ctx.paint()
        t = self.seconds
        cyan = rgb(spectrum(self.reader.palette)[4])
        for x, y in self.wavelets:
            wave = math.sin(t * 1.4 + y * 0.65 + x * 0.04)
            cell(ctx, x + wave * 3, y, "~", cyan, 0.32 + 0.14 * wave, 10)
        if self.stops:
            coords = [
                self.project(self.by_name[n]["x"], self.by_name[n]["y"])
                for n, _ in self.stops
            ]
            atlas.trace(ctx, coords, self.phase)
            color = rgb(self.reader.palette[3])
            ctx.set_source_rgba(*color, 0.24)
            ctx.set_line_width(6)
            ctx.stroke_preserve()
            ctx.set_dash([5, 3])
            ctx.set_source_rgb(*color)
            ctx.set_line_width(2)
            ctx.stroke()
            ctx.set_dash([])
            ctx.arc(*coords[self.index], 7, 0, math.tau)
            ctx.stroke()

            for i, (a, b) in enumerate(coords):
                if i != self.index and (a, b) == coords[self.index]:
                    continue
                ctx.set_source_rgb(*color)
                pulse = (t * 0.66 + i * 0.28) % 1
                ctx.set_source_rgba(*color, 0.78 * (1 - pulse))
                ctx.set_line_width(1.3)
                ctx.arc(a, b, 11 + pulse * 12, 0, math.tau)
                ctx.stroke()
                ctx.set_source_rgb(*color)
                ctx.arc(a, b, 10, 0, math.tau)
                ctx.fill()
                ctx.set_source_rgb(*rgb(self.reader.palette[0]))
                ctx.set_font_size(10)
                ctx.select_font_face("monospace", 0, 1)
                ctx.move_to(a - 6, b + 3)
                ctx.show_text(f"{i + 1:02}")
            if len(coords) > 1 and self.reader.motion:
                leg = max(1, self.index)
                u, v = coords[leg - 1]
                x, y = coords[leg]
                progress = (t / 3.4) % 1
                for j in range(14):
                    k = max(0, progress - j * 0.008)
                    a = u + (x - u) * k
                    b = v + (y - v) * k
                    if j == 0:
                        glow(ctx, a, b, 19, color, 0.91)
                    ctx.set_source_rgba(*color, 1 - j / 14)
                    ctx.arc(a, b, 4 - j * 0.23, 0, math.tau)
                    ctx.fill()

        ctx.set_source_surface(self.lettering)
        ctx.paint()
        if self.full:
            p = self.reader.palette
            site = self.by_name.get(self.hovered)
            lon = self.cx - self.pan[0] / (0.84 * self.scale)
            lat = self.cy + self.pan[1] / self.scale
            if site:
                lon, lat = site["x"], site["y"]
                x, y = self.project(lon, lat)
                glow(ctx, x, y, 15, cyan, 0.48)
                ctx.arc(x, y, 8, 0, math.tau)
                ctx.set_source_rgb(*cyan)
                ctx.set_line_width(1.5)
                ctx.stroke()
            ctx.select_font_face("JetBrains Mono")
            ctx.set_font_size(11)
            text = f"{abs(lat):05.2f}°{'N' if lat >= 0 else 'S'}  {abs(lon):05.2f}°{'E' if lon >= 0 else 'W'}  //  {self.zoom:.2f}×"
            if site:
                text += "  ·  " + atlas.clean(self.hovered)
            ctx.set_source_rgba(*rgb(p[0]), 0.95)
            ctx.rectangle(7, 5, ctx.text_extents(text).x_advance + 16, 22)
            ctx.fill()
            ctx.move_to(15, 20)
            ctx.set_source_rgb(*rgb(p[1]))
            ctx.show_text(text)

    def fly(self):
        from motion import spring

        clear(self.detail)
        pt = self.by_name[self.active]
        i = self.index
        if self.stops:
            name, q = self.stops[i]
            self.info.set_text(
                f"┌─ TRAIL // {self.route.upper()}  [{i + 1:02}/{len(self.stops):02}]"
            )
            start = atlas.clean(self.stops[max(i - 1, 0)][0])
            end = atlas.clean(self.stops[max(i, 1)][0])
            self.detail.append(label(f"{start} → {end} · {q}", "hud"))
            if self.route in atlas.stories:
                self.info.set_tooltip_text(atlas.stories[self.route][i][2])
            if name in atlas.markers:
                self.detail.append(label(pt["modern"], "small"))
            r = self.reader
            place = r.bible.resolve(r.ed, q)
            import plate_renderer

            if place and plate_renderer.available():
                try:
                    short = self.reader.window.get_height() < 480
                except Exception:
                    short = False
                strip = Gtk.DrawingArea(content_height=32 if short else 64)
                strip.set_draw_func(
                    lambda _, c, w, h: plate_renderer.draw(c, w, h, r.palette, 1, place[0], place[1], motion=False)
                )
                self.detail.append(strip)
            text = (
                dict(r.bible.chapter(r.ed, *place[:2])).get(place[2]) if place else None
            )
            snippet = label(text or f"Not numbered in {r.ed}", "passage")
            snippet.set_lines(2)
            snippet.set_ellipsize(Pango.EllipsizeMode.END)
            snippet.set_max_width_chars(26)
            snippet.set_tooltip_text(text)
            self.detail.append(snippet)
            row = box(False, 3)
            self.detail.append(row)
            for title, d in [("← PREV", -1), ("NEXT →", 1), ("↵ READ", 0)]:
                btn = button(
                    title,
                    lambda d=d: self.advance(d) if d else self.reader.find(q),
                    style="compact",
                )
                btn.set_sensitive(0 <= i + d < len(self.stops))
                row.append(btn)
                if not d:
                    btn.grab_focus()
        else:
            self.info.set_text(atlas.clean(self.active))
            self.detail.append(label(pt["modern"] + " · " + pt["confidence"], "small"))
            self.detail.append(
                button(
                    "All passages",
                    lambda: self.reader.studio(
                        2, lambda: show(self.reader, self.active)
                    ),
                    style="compact",
                )
            )
        targets = [
            self.by_name[n]
            for n, q in (self.stops if not i else self.stops[i - 1 : i + 1])
        ] or [pt]
        xs = [a["x"] for a in targets]
        ys = [a["y"] for a in targets]
        span = max(
            0.38 if i else 1.9, (max(xs) - min(xs)) * 1.55, (max(ys) - min(ys)) * 1.7
        )
        start = (self.cx, self.cy, self.zoom, *self.pan)
        inset = (
            self.reader.window.get_height() * 0.14
            if self.reader.window.get_width() < 880
            else 0
        )
        # Camera framing is not a user request to expose the dense site index.
        # Keep journey legs and selected sites at overview detail until zoomed.
        self.overview = True
        fit = self.span / (span * (1.17 if inset else 1))
        end = (
            (max(xs) + min(xs)) / 2,
            (max(ys) + min(ys)) / 2,
            fit if i else min(1.0, fit),
            0,
            -inset,
        )
        self.flight = object()
        flight = self.flight

        def step(t):
            if self.flight is not flight:
                return
            self.cx, self.cy, self.zoom, px, py = [
                a + (b - a) * t for a, b in zip(start, end)
            ]
            self.pan = (px, py)
            self.phase = t
            self.area.queue_draw()

        spring(self.reader, self.area, step, True)

    def instrument(self, body, tools):
        r = self.reader
        overlay = Gtk.Overlay(vexpand=True)
        body.append(overlay)
        self.area.set_content_height(90)
        overlay.set_child(self.area)
        card = box(style="floater")
        card.add_css_class("map-hud")
        card.set_size_request(240, -1)
        card.set_halign(Gtk.Align.START)
        card.set_valign(Gtk.Align.END)
        card.set_margin_start(14)
        card.set_margin_bottom(22)
        overlay.add_overlay(card)
        card.append(tools)
        self.search = Gtk.SearchEntry(placeholder_text="Find a site", visible=False)
        card.append(self.search)
        self.search.connect("activate", self.find_site)
        self.search.connect("stop-search", self.close_search)
        tools.append(button("Sites  /", self.open_search, style="compact"))
        menu = Gtk.MenuButton(label=self.route or "Guided story trails")
        pop = Gtk.Popover()
        trails = box()
        pop.set_child(trails)
        menu.set_popover(pop)
        card.append(menu)
        popup = pop.weak_ref()
        for name in atlas.stories:
            trails.append(
                button(
                    name,
                    lambda n=name: (popup().popdown(), r.switch(2, route=n)),
                    style="compact",
                )
            )
        self.info = label("Levant   /   " + str(len(self.points)) + " sites", "accent")
        self.info.add_css_class("hud")
        attrs = Pango.AttrList.new()
        attrs.insert(Pango.attr_family_new("JetBrains Mono, monospace"))
        attrs.insert(Pango.attr_font_features_new("tnum=1"))
        self.info.set_attributes(attrs)
        self.info.set_max_width_chars(42)
        card.append(self.info)
        self.detail = box()
        card.append(self.detail)
        info = Gtk.MenuButton(label="ⓘ")
        describe(info, "Atlas sources and route information")
        tip = Gtk.Popover()
        text = label(
            "Stops, not reconstructed roads.\n\nSites: OpenBible.info · CC BY 4.0\nMap: Natural Earth"
        )
        text.set_max_width_chars(30)
        tip.set_child(text)
        info.set_popover(tip)
        tools.append(info)
        if not self.route:
            card.append(label("Drag to move  ·  Scroll to zoom", "small"))
        if self.active:
            self.fly()
        if not self.stops:
            self.area.set_focusable(True)
            keys = Gtk.EventControllerKey()
            self.keys = keys
            keys.connect("key-pressed", self.navigate)
            self.area.add_controller(keys)
            self.area.grab_focus()

    def open_search(self, *_):
        self.search.set_visible(True)
        self.search.grab_focus()

    def close_search(self, *_):
        self.search.set_visible(False)
        self.search.set_text("")
        self.search.remove_css_class("error")
        self.area.grab_focus()

    def find_site(self, entry):
        query = entry.get_text().strip().casefold()
        if not query:
            return
        matches = [name for name in self.by_name if query in name.casefold()]
        if not matches:
            entry.add_css_class("error")
            return
        name = min(matches, key=lambda n: (not n.casefold().startswith(query), len(n)))
        self.close_search()
        self.select_site(name)

    def select_site(self, name):
        self.active = name
        self.route = None
        self.stops = []
        self.index = 0
        self.plate_key = None
        self.fly()

    def navigate(self, controller, key, code, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        if key == Gdk.KEY_slash:
            self.open_search()
            return True
        if key == Gdk.KEY_Escape and self.active:
            self.active = self.hovered = None
            clear(self.detail)
            self.info.set_text(f"Levant   /   {len(self.points)} sites")
            self.cx, self.cy, self.span = 35.38, 32.35, 3.6
            self.reset()
            return True
        pan = {Gdk.KEY_Right: (-1, 0), Gdk.KEY_Left: (1, 0),
               Gdk.KEY_Up: (0, 1), Gdk.KEY_Down: (0, -1)}
        if key not in pan:
            return False
        self.hovered = None
        self.change(1)
        self.pan = tuple(a + d * 48 for a, d in zip(self.pan, pan[key]))
        self.area.queue_draw()
        return True

    def bind(self, body):
        r = self.reader
        tools = box(False, 3)
        if not self.full:
            body.append(tools)
        for name, fn in [
            ("−", lambda: self.change(0.75)),
            ("+", lambda: self.change(4 / 3)),
            ("Reset", self.reset),
        ]:
            tools.append(button(name, fn, style="compact"))
        if not self.large:
            tools.append(
                button(
                    "⤢ Expand",
                    lambda: r.drill(
                        2,
                        lambda: show(r, self.active, self.route, self.index, True),
                        True,
                    ),
                    style="compact",
                )
            )
        area = self.area = Gtk.DrawingArea(
            content_height=max(226, r.window.get_height() - 304)
            if self.large
            else min(305, max(146, r.window.get_height() - 322))
        )
        area.set_draw_func(self.draw)

        def drift(widget, clock):
            if not r.motion:
                return False
            self.seconds = clock.get_frame_time() / 1e6
            widget.queue_draw()
            return True

        timer = area.add_tick_callback(drift) if r.motion else 0
        if not self.full:
            body.append(area)
        describe(area, "Map · scroll to zoom, drag to pan. Choose a site below.")

        def update(t):
            self.phase = t
            area.queue_draw()

        if self.stops and not self.full:
            animate(r, area, 640 + 190 * len(self.stops), update)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect(
            "scroll",
            lambda _, dx, dy: (self.change(1.23 ** max(-3, min(3, -dy))), True)[1],
        )
        area.add_controller(scroll)

        def begin(_, x, y):
            self.base = self.pan
            self.dragged = False

        def pan(_, dx, dy):
            if math.hypot(dx, dy) > 4:
                self.dragged = True
                self.pan = (self.base[0] + dx, self.base[1] + dy)
                area.queue_draw()

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", begin)
        drag.connect("drag-update", pan)
        area.add_controller(drag)

        def hit(x, y):
            dist, key = min(
                ((math.hypot(x - a, y - b), key) for a, b, key in self.pins),
                default=(99, None),
            )
            return key if dist < 10 else None

        def pick(_, count, x, y):
            name = hit(x, y)
            if name and not getattr(self, "dragged", False):
                if self.full:
                    if name in atlas.markers:
                        return
                    self.select_site(name)
                    return
                r.drill(2, lambda: show(r, name, large=self.large), self.large)

        tap = Gtk.GestureClick()
        tap.connect("released", pick)
        area.add_controller(tap)
        hover = Gtk.EventControllerMotion()
        def highlight(name):
            if name != self.hovered:
                self.hovered = name
                if not self.full:
                    area.set_tooltip_text(atlas.clean(name or "") or None)
                area.set_cursor_from_name("pointer" if name else "default")
                area.queue_draw()

        hover.connect("motion", lambda _, x, y: highlight(hit(x, y)))
        hover.connect("leave", lambda _: highlight(None))
        area.add_controller(hover)
        from gi.repository import GLib

        def release(widget):
            # Crossing the docking threshold reparents a still-live map.
            if widget.get_root() or getattr(widget, "retired", False):
                return False
            widget.retired = True
            if timer:
                widget.remove_tick_callback(timer)
            if self.full:
                # Stop/verse buttons refer to their map. Drop them before
                # releasing the backing surface, including on interrupted flights.
                clear(self.detail)
                self.search.disconnect_by_func(self.find_site)
                self.search.disconnect_by_func(self.close_search)
                if getattr(self, "keys", None) is not None:
                    widget.remove_controller(self.keys)
                    self.keys = None
            self.plate = None
            self.lettering = None
            widget.set_draw_func(None)
            for controller in (scroll, drag, tap, hover):
                widget.remove_controller(controller)
            widget.disconnect(handler)
            if r.map_view is self:
                r.map_view = None
            return False

        handler = area.connect(
            "unrealize", lambda widget: GLib.idle_add(release, widget)
        )
        if self.full:
            return self.instrument(body, tools)
        self.info = label(
            self.route or atlas.clean(self.active or "Explore the Levant"), "accent"
        )
        body.append(self.info)
        if self.stops:
            controls = box(False)
            body.append(controls)
            for title, d in [("← Prev", -1), ("Next →", 1)]:
                item = button(title, lambda d=d: self.advance(d), style="compact")
                item.set_sensitive(0 <= self.index + d < len(self.stops))
                controls.append(item)
            controls.append(label(self.stops[self.index][1], "hud"))


def show(reader, active=None, route=None, index=0, large=False):
    body = reader.canvas if reader.building_canvas else reader.panel("Atlas")
    places = atlas.sites()
    hits = atlas.match(*reader.place)
    if reader.building_canvas and places:
        view = reader.map_view = Map(
            reader,
            active or (hits[0]["name"] if hits and not route else None),
            route,
            index,
            True,
        )
        view.bind(body)
        return
    names = {p["name"] for p in places}
    if not places:
        body.append(label("Atlas pack not installed."))
        return
    trails = {
        k: v
        for k, v in {**atlas.journeys, **atlas.voyages}.items()
        if all(n in names for n, _ in v)
    }
    b, c, v = reader.place
    ref = f"{b} {c}:{v}"
    if active is None and not route:
        active = hits[0]["name"] if hits else None
        route, index = next(
            (
                (k, i)
                for k, stops in trails.items()
                for i, (_, q) in enumerate(stops)
                if q == ref
            ),
            (None, 0),
        )
    if isinstance(active, int):
        active = places[active]["name"]
    view = reader.map_view = Map(
        reader, active, route if route in trails else None, index, large
    )
    view.bind(body)
    p = view.by_name.get(view.active)
    if p:
        body.append(
            label(
                atlas.clean(p["name"])
                + " · "
                + p["modern"]
                + " · "
                + p["confidence"]
                + " confidence",
                "small",
            )
        )
    if route:
        body.append(
            label(
                "Selected stops in narrative order · not a reconstructed road", "small"
            )
        )
    if hits:
        body.append(
            label(
                "Here · " + ", ".join(atlas.clean(point["name"]) for point in hits),
                "small",
            )
        )
    if p:
        refs = sorted(p["refs"], key=lambda x: x[:2] != list(reader.place[:2]))

        def batch(i, after):
            for book, ch, num in refs[i : i + 15]:
                q = f"{book} {ch}:{num}"
                if not reader.bible.resolve(reader.ed, q):
                    row = label(q + " · not numbered in " + reader.ed, "small")
                else:
                    row = button(q, lambda q=q: reader.find(q), style="compact")
                body.insert_child_after(row, after)
                after = row
            if i + 15 < len(refs):
                more = button(
                    "More passages", lambda: (body.remove(more), batch(i + 15, after))
                )
                body.insert_child_after(more, after)

        batch(0, body.get_last_child())

    body.append(label("JOURNEYS", "eyebrow"))
    for name, stops in trails.items():

        def travel(name=name, stops=stops):
            if reader.bible.resolve(reader.ed, stops[0][1]):
                reader.find(stops[0][1])
                reader.studio(
                    2, lambda: show(reader, route=name, large=large), wide=large
                )
            else:
                view.info.set_text("First stop not numbered in " + reader.ed)

        body.append(button(name, travel, style="compact"))
    field = Gtk.Entry(placeholder_text=f"Find a place · {len(places)} sites")
    body.append(field)
    grid = flow(3)
    body.append(grid)

    ordered = sorted(names)
    for name in ordered:
        grid.append(
            button(
                atlas.clean(name),
                lambda n=name: reader.drill(
                    2, lambda: show(reader, n, large=large), large
                ),
                style="compact",
            )
        )

    def search(entry):
        query = entry.get_text().strip().casefold()
        grid.set_filter_func(lambda cell: query in ordered[cell.get_index()].casefold())

    field.connect("changed", search)
