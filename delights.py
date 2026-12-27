"""Local reading record, practice and explicit exports. No messaging or network."""

import io, math, re, tempfile, textwrap, time, os, cairo
from pathlib import Path
from ui import Gtk, Gdk, Pango, GLib, label, button, describe, COLORS
from studio import short, flow
from art import rgb, spectrum
from engine import BOOKS


def toggle_read(r):
    b, c, _ = r.place
    key = f"{b}|{c}"
    read = set(r.get("read", []))
    read.symmetric_difference_update({key})
    r.save("read", sorted(read))


def chapters(r):
    read = set(r.get("read", []))
    cells = {
        (b, c): dict(read=f"{b}|{c}" in read, note=0, bookmark=False, color="")
        for b in BOOKS
        for c in range(1, r.bible.chapters(r.ed, b) + 1)
    }
    for item in r.lib.entries():
        ed, b, c, v = item["ref"].split("|")
        cell = cells.get((b, int(c)))
        if cell is None:
            continue
        cell["note"] += int(bool(item["note"]))
        cell["bookmark"] |= item["bookmark"]
        cell["color"] = item["color"] or cell["color"]
    return cells


def sky(r, projection=None):
    from ui import box
    from art import spectrum, genre
    from motion import spring

    cells = chapters(r)
    hits = r.stars = []
    read = [b for (b, c), v in cells.items() if v["read"]]
    ot = sum(BOOKS.index(b) < 39 for b in read)
    count = len(read)
    ratio = count / len(cells)
    bar = box(False, 4, "rail")
    bar.set_margin_top(4)
    r.canvas.append(bar)
    lit = round(12 * ratio)
    if projection is not None:
        import roots

        meter = r.sky_meter = label(
            roots.telemetry(getattr(r, "projection_code", "") or ""), "hud"
        )
    else:
        meter = r.sky_meter = label(
            f"CANON SKY // {count:04} / {len(cells)} [{'▓' * lit}{'░' * (12 - lit)}] {ratio:.1%} · OT:{ot:02} NT:{count - ot:02}",
            "hud",
        )
    meter.set_hexpand(True)
    meter.set_wrap(False)
    meter.set_ellipsize(Pango.EllipsizeMode.END)
    bar.append(meter)
    mode = ""
    controls = {}

    def choose(key):
        nonlocal mode
        mode = key
        preview(area, None)
        area.grab_focus()
        for k, ref in controls.items():
            item = ref()
            (item.add_css_class if k == key else item.remove_css_class)("current")
        area.queue_draw()

    for k, title in [
        ("", "ALL"),
        ("read", "READ"),
        ("note", "NOTES"),
        ("bookmark", "MARKS"),
    ]:
        item = button(title, lambda k=k: choose(k), style="compact")
        bar.append(item)
        controls[k] = item.weak_ref()
    area = Gtk.DrawingArea(vexpand=True, focusable=True)
    r.canvas.append(area)
    describe(area, "Every chapter, in Bible order. Use left and right to explore, Enter to read.")
    pill = box(gap=2, style="readout")
    r.canvas.append(pill)
    legend = "└─ EXPLORE   ·   ✦ Mark   ◎ Note   + Read"
    info = label(legend, "hud")
    info.set_wrap(False)
    info.set_ellipsize(Pango.EllipsizeMode.END)
    pill.append(info)
    counts = [r.bible.chapters(r.ed, b) for b in BOOKS]
    # Balance the columns by chapter density, keeping book order within each.
    groups = [range(17), range(17, 39), range(39, 66)]
    phase = 1
    selected = None

    def paint(_, ctx, w, h):
        hits.clear()
        palette = spectrum(r.palette)
        width = (w - 32) / 3
        light = rgb(r.palette[0])[0] > 0.6

        def star_color(hex_color):
            tone = rgb(hex_color)
            if light:
                return tuple(a * 0.58 + b * 0.42 for a, b in zip(tone, rgb(r.palette[1])))
            return tone

        ctx.select_font_face("JetBrains Mono")
        ctx.set_font_size(10)

        def halo(x, y, col, radius, alpha):
            g = cairo.RadialGradient(x, y, 0, x, y, radius)
            g.add_color_stop_rgba(0, *col, alpha)
            g.add_color_stop_rgba(0.36, *col, alpha * 0.42)
            g.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(g)
            ctx.arc(x, y, radius, 0, math.tau)
            ctx.fill()

        for j, group in enumerate(groups):
            left = 16 + j * width
            cols = max(8, int((width - 47) / 8.7))
            pitch = (width - 45) / cols
            heights = [math.ceil(counts[i] / cols) + 0.58 for i in group]
            unit = (h - 40) / sum(heights)
            ctx.set_source_rgb(*rgb(r.palette[2]))
            ctx.move_to(left, 21)
            ctx.show_text(
                [
                    "OT   /   LAW & HISTORY",
                    "OT   /   POETRY & PROPHECY",
                    "NT   /   GOSPEL & LETTERS",
                ][j]
            )
            y = 36
            for i, scale in zip(group, heights):
                book = BOOKS[i]
                tone = star_color(palette[genre(i)])
                cy = y + (scale - 0.58) * unit / 2
                if i == group.start or genre(i) != genre(i - 1):
                    halo(left + width * 0.46, cy, tone, width * 0.58, 0.075)
                ctx.set_source_rgb(*rgb(r.palette[1]))
                ctx.move_to(left, cy + 3)
                ctx.show_text(short(book))
                previous = None
                for v in range(counts[i]):
                    row, col = divmod(v, cols)
                    x = left + 35 + pitch * (col + 0.35 + 0.36 * (row % 2))
                    z = (
                        y
                        + (row + 0.5) * unit
                        + min(2, unit * 0.16) * math.sin(0.55 * col + i)
                    )
                    cell = cells[book, v + 1]
                    if projection is not None:
                        n = projection.get((book, v + 1), 0)
                        visible = n > 0
                    else:
                        visible = not mode or cell[mode]
                    hot = selected == (book, v + 1)
                    if visible:
                        hits.append((x, z, book, v + 1))
                    color = (
                        star_color(COLORS[cell["color"]]) if cell["color"] in COLORS else tone
                    )
                    if hot or cell["bookmark"]:
                        color = rgb(r.palette[3])
                    if previous and cell["read"] and visible:
                        for width_px, alpha in ((3, 0.13), (0.85, 0.61)):
                            ctx.set_source_rgba(*tone, alpha)
                            ctx.set_line_width(width_px)
                            ctx.move_to(*previous)
                            ctx.line_to(x, z)
                            ctx.stroke()
                    previous = (x, z) if visible and cell["read"] else None
                    lit = any(cell.values()) or hot
                    if projection is not None and visible:
                        halo(
                            x,
                            z,
                            rgb(r.palette[3]),
                            9 + 6 * math.log1p(n),
                            0.85,
                        )
                    elif lit and visible:
                        marked = cell["bookmark"] or cell["note"]
                        halo(x, z, color, 11 if hot else 7 if marked else 5,
                             0.56 if hot else 0.38 if marked else 0.22)
                    ctx.set_source_rgba(
                        *color,
                        (1 if lit or projection is not None else 0.48 if light else 0.36)
                        if visible
                        else 0.045,
                    )
                    if cell["bookmark"]:
                        for n in range(8):
                            s = (4.2 if n % 2 == 0 else 1.55) * phase
                            ctx.line_to(
                                x + math.cos(n * math.pi / 4) * s,
                                z + math.sin(n * math.pi / 4) * s,
                            )
                        ctx.close_path()
                    else:
                        if cell["read"]:
                            ctx.rectangle(x - 3 * phase, z - 0.7, 6 * phase, 1.4)
                            ctx.rectangle(x - 0.7, z - 3 * phase, 1.4, 6 * phase)
                        else:
                            ctx.arc(x, z, (3 if hot else 2.15 if lit else 1.35) * phase, 0, math.tau)
                    ctx.fill()
                    if not lit and visible:
                        ctx.set_source_rgba(*rgb(r.palette[1]), 0.34)
                        ctx.arc(x, z, 0.95 * phase, 0, math.tau)
                        ctx.fill()
                    if cell["note"] and visible:
                        ctx.set_source_rgb(*rgb(r.palette[1]))
                        ctx.set_line_width(1)
                        ctx.arc(x, z, 3.9, 0, math.tau)
                        ctx.stroke()
                y += unit * scale

    area.set_draw_func(paint)

    def update(t):
        nonlocal phase
        phase = 0.28 + 0.72 * t
        area.queue_draw()

    spring(r, area, update, True)

    def hover(controller, x, y):
        d, key = min(
            ((math.hypot(x - a, y - b), (book, c)) for a, b, book, c in hits),
            default=(100, None),
        )
        key = key if d < 7 else None
        preview(controller.get_widget(), key)
        return key

    def preview(area, key):
        nonlocal selected
        if not key:
            info.set_text(legend)
        if key != selected:
            selected = key
            area.queue_draw()
            area.set_cursor_from_name("pointer" if key else "default")
            if key:
                b, c = key
                first = next(iter(r.bible.chapter(r.ed, b, c)), (0, ""))[1]
                count = cells[key]["note"]
                suffix = (
                    ("  ·  1 note" if count == 1 else f"  ·  {count} notes")
                    if count
                    else ""
                )
                info.set_text(
                    f"└─ {short(b)} {c:02}{suffix} · "
                    + textwrap.shorten(
                        first, 38 if area.get_width() < 800 else 82, placeholder="…"
                    )
                )

    def navigate(ctl, key, code, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and selected:
            r.go(*selected)
        elif key == Gdk.KEY_Escape and selected:
            preview(ctl.get_widget(), None)
        elif key in (Gdk.KEY_Left, Gdk.KEY_Right) and hits:
            keys = [(b, c) for _, _, b, c in hits]
            current = selected or tuple(r.place[:2])
            step = 1 if key == Gdk.KEY_Right else -1
            i = keys.index(current) if current in keys else (-1 if step > 0 else 0)
            preview(ctl.get_widget(), keys[(i + step) % len(keys)])
        else:
            return False
        return True

    choose("")
    keyboard = Gtk.EventControllerKey()
    keyboard.connect("key-pressed", navigate)
    area.add_controller(keyboard)

    def pick(ctl, n, x, y):
        k = hover(ctl, x, y)
        if k:
            r.go(*k)

    move = Gtk.EventControllerMotion()
    move.connect("motion", hover)
    move.connect("leave", lambda ctl: preview(ctl.get_widget(), None))
    area.add_controller(move)
    click = Gtk.GestureClick()
    click.connect("released", pick)
    area.add_controller(click)


def constellation(r, **options):
    if not r.building_canvas:
        return r.switch(4, **options)
    return sky(r, projection=options.get("projection"))


def chapter_index(r):
    body = r.panel("My Bible Map")
    body.append(button("✦ Open Cosmos", lambda: r.switch(4), style="accent"))
    cells = chapters(r)
    b, c, _ = r.place

    def toggle():
        toggle_read(r)
        constellation(r)

    body.append(
        button(
            ("Unmark " if cells[b, c]["read"] else "Mark read · ") + f"{b} {c}",
            toggle,
            style="accent",
        )
    )
    body.append(
        label(
            "One square per chapter. Glow = read, diamond = bookmark, bright center = note. Colors follow your highlights. Includes all editions.",
            "small",
        )
    )
    area = Gtk.DrawingArea()
    body.append(area)
    hits = []
    rows = []
    for book in BOOKS:
        for start in range(1, r.bible.chapters(r.ed, book) + 1, 25):
            rows.append((book, start))
    area.set_content_height(16 * len(rows) + 6)
    describe(area, "Chapters in Bible order. Use Contents for keyboard navigation.")

    def paint(_, ctx, w, h):
        hits.clear()
        step = max(1, (w - 43) / 25)
        ctx.select_font_face("monospace")
        ctx.set_font_size(10)
        for i, (book, start) in enumerate(rows):
            y = 12 + i * 16
            ctx.set_source_rgb(*rgb(r.palette[2]))
            ctx.move_to(2, y)
            ctx.show_text(short(book) if start == 1 else str(start))
            for j in range(25):
                ch = start + j
                cell = cells.get((book, ch))
                if not cell:
                    break
                x = 40 + j * step
                hits.append((x, y - 10, step, book, ch))
                tone = COLORS.get(
                    cell["color"],
                    r.palette[3] if cell["bookmark"] or cell["read"] else r.palette[1],
                )
                s = min(9, step - 1)
                if cell["read"]:
                    ctx.set_source_rgba(*rgb(tone), 0.18)
                    ctx.rectangle(x - 2, y - 12, s + 4, s + 4)
                    ctx.fill()
                ctx.set_source_rgba(*rgb(tone), 0.91 if any(cell.values()) else 0.15)
                ctx.new_path()
                if cell["bookmark"]:
                    for dx, dy in [(0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5)]:
                        ctx.line_to(x + s * dx, y - 10 + s * dy)
                    ctx.close_path()
                else:
                    ctx.rectangle(x, y - 10, s, s)
                ctx.fill()
                if cell["note"]:
                    ctx.set_source_rgb(*rgb(r.palette[0]))
                    ctx.arc(x + s / 2, y - 10 + s / 2, 2.5, 0, math.tau)
                    ctx.fill()
                    ctx.set_source_rgb(*rgb(r.palette[1]))
                    ctx.arc(x + s / 2, y - 10 + s / 2, 1.5, 0, math.tau)
                    ctx.fill()

    area.set_draw_func(paint)

    def hit(x, y):
        return next(
            (
                (b, c)
                for a, d, s, b, c in hits
                if a <= x < a + s and d - 2 <= y <= d + 11
            ),
            None,
        )

    def hover(controller, x, y):
        cell = hit(x, y)
        controller.get_widget().set_tooltip_text("%s %s" % cell if cell else None)

    def pick(_, n, x, y):
        cell = hit(x, y)
        if cell:
            r.go(*cell)

    motion = Gtk.EventControllerMotion()
    motion.connect("motion", hover)
    area.add_controller(motion)
    tap = Gtk.GestureClick()
    tap.connect("released", pick)
    area.add_controller(tap)


def ascii_card(citation, kind=0, ratio="16:9"):
    w, h = RATIOS[ratio]
    width = 68 if w > h else 52 if w == h else 44
    tl, tr, bl, br, rule, side = ["╭╮╰╯─│", "┌┐└┘─│", "✧✧✧✧─┊", "╔╗╚╝═║"][kind]
    motif = [
        r"·  ✦  ·   /\   †   /\   ·  ✦  ·",
        "// S E L A H  ░▒▓█",
        "◇    S e l a h    ◇",
        "[ SELAH : TEXT ]",
    ][kind]
    lines = [s for p in citation.splitlines() for s in textwrap.wrap(p, width - 4)]
    gap = max(1, round((h / w * width * 0.49 - len(lines) - 5) / 2))
    content = [""] * gap + [motif, "", *lines] + [""] * gap
    return "\n".join(
        [
            tl + rule * width + tr,
            *[side + s.center(width) + side for s in content],
            bl + rule * width + br,
        ]
    )


STYLES = ("Promise 10× Night", "Omarchy Native", "Illuminated Linen", "Terminal Relic")
RATIOS = {"16:9": (1600, 900), "1:1": (1200, 1200), "4:5": (1200, 1500)}


def _card_plate(r, ctx, w, top, palette, kind):
    """Top the card with the chapter's compiled plate; False if none."""
    try:
        import plate_renderer

        book, chapter, _ = r.place
        if not plate_renderer.available() or not plate_renderer.resolve(book, chapter):
            return False
        plate_h = max(120, int(top - 54))
        surface = plate_renderer.render_surface(book, chapter, w - 108, plate_h, palette, motion=False)
        ctx.save()
        ctx.translate(54, 54)
        ctx.set_source_surface(surface, 0, 0)
        ctx.paint()
        ctx.restore()
        return True
    except Exception:
        return False


def png(r, ornament=True, style=STYLES[0], ratio="16:9", plate=True):
    import gi

    gi.require_version("PangoCairo", "1.0")
    from gi.repository import PangoCairo

    text, ref = r.citation().rsplit("\n— ", 1)
    import theme
    from ascii_engine import render
    from art import palettes

    w, h = RATIOS[ratio]
    kind = STYLES.index(style)
    mono = kind == 3
    top = min(360, h * 0.30) if ornament and kind in (0, 1, 2) else 105
    native = (
        theme.adapt(theme.semantics()) if theme.theme_path().is_file() else r.palette
    )
    bg, ink, accent = [
        ("0b0d18", "fff5e1", "c1adff"),
        (native[0], native[1], native[3]),
        ("f5ecd3", "432f21", "965322"),
        ("061612", "aaffe3", "42e7a3"),
    ][kind]
    probe = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
    layout = PangoCairo.create_layout(probe)
    layout.set_width((w - 196) * Pango.SCALE)
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_spacing(12 * Pango.SCALE)
    layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_text(text, -1)
    for size in range(48, 10, -2):
        layout.set_font_description(
            Pango.FontDescription(("monospace " if mono else "Noto Serif ") + str(size))
        )
        height = layout.get_pixel_size()[1]
        if height < h - top - 180:
            break
    else:
        raise ValueError("Choose a shorter passage for a picture.")
    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(image)
    ctx.set_source_rgb(*rgb(bg))
    ctx.paint()
    wash = cairo.RadialGradient(w / 2, top, 0, w / 2, top, w * 0.61)
    wash.add_color_stop_rgba(
        0, *rgb("8b54f5" if kind == 0 else accent), 0.28 if kind == 0 else 0.13
    )
    wash.add_color_stop_rgba(1, *rgb(bg), 0)
    ctx.set_source(wash)
    ctx.paint()
    ctx.set_source_rgba(*rgb(accent), 0.7)
    ctx.set_line_width(2)
    for gap in [40, 48] if kind >= 2 else [40]:
        ctx.rectangle(gap, gap, w - 2 * gap, h - 2 * gap)
        ctx.stroke()
    if ornament and kind != 3 and plate and _card_plate(
        r, ctx, w, top,
        palettes["Linen"] if kind == 2 else (native if kind else (bg, ink, *palettes["Vespers"][2:])),
        kind,
    ):
        pass
    elif ornament and kind < 2:
        ctx.save()
        ctx.translate(54, 54)
        ctx.scale((w - 108) / 900, (top - 54) / 150)
        palette = native if kind else (bg, ink, *palettes["Vespers"][2:])
        render(ctx, 900, 150, palette, 4.1, 4)
        ctx.restore()
    elif ornament:
        ctx.select_font_face("DejaVu Sans Mono" if mono else "DejaVu Sans")
        ctx.set_font_size(41)
        for x, y, s in [
            (41, 41, "╔"),
            (w - 48, 41, "╗"),
            (41, h - 48, "╚"),
            (w - 48, h - 48, "╝"),
        ]:
            ctx.move_to(x - 10, y + 17)
            ctx.show_text(s if mono else "❖")
    if mono:
        for y in range(0, h, 6):
            ctx.rectangle(0, y, w, 1)
        ctx.set_source_rgba(*rgb(accent), 0.06)
        ctx.fill()
        ctx.move_to(98, top + (h - 182 - top - height) / 2)
        PangoCairo.layout_path(ctx, layout)
        ctx.set_source_rgba(*rgb(accent), 0.13)
        ctx.set_line_width(6)
        ctx.stroke()
    ctx.set_source_rgb(*rgb(ink))
    ctx.move_to(98, top + (h - 182 - top - height) / 2)
    PangoCairo.show_layout(ctx, layout)
    layout.set_font_description(Pango.FontDescription("monospace 21"))
    layout.set_text(ref, -1)
    ctx.set_source_rgb(*rgb(accent))
    ctx.move_to(98, h - 122)
    PangoCairo.show_layout(ctx, layout)
    stream = io.BytesIO()
    image.write_to_png(stream)
    return stream.getvalue()


def save_png(data, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink():
        raise OSError("Linked destination")
    with tempfile.NamedTemporaryFile(dir=folder) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
        path = folder / f"Selah-{time.time_ns()}.png"
        path.hardlink_to(temp.name)
        return path


def export(r):
    body = r.panel("Selah Card Studio")
    text = r.citation()
    art = Gtk.CheckButton(label="Artwork and ornaments", active=True)
    body.append(art)
    plate_toggle = Gtk.CheckButton(label="Chapter plate instead of Promise ornament", active=True)
    body.append(plate_toggle)
    image = Gtk.Picture(can_shrink=True, height_request=162)
    body.append(image)
    status = label("Only the passage and citation are included.", "small")
    data = None

    def draw(*_):
        nonlocal data
        try:
            data = png(
                r,
                illustration().get_active(),
                STYLES[theme_menu().get_selected()],
                list(RATIOS)[shape_menu().get_selected()],
                plate=plate_toggle.get_active(),
            )
            status.set_text("Only the passage and citation are included.")
            image.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
        except (ValueError, cairo.Error, GLib.Error):
            data = None
            image.set_paintable(None)
            status.set_text("Try a shorter passage or copy text.")

    style = Gtk.DropDown.new_from_strings(STYLES)
    ratio = Gtk.DropDown.new_from_strings(list(RATIOS))
    illustration, theme_menu, shape_menu = (
        art.weak_ref(),
        style.weak_ref(),
        ratio.weak_ref(),
    )
    for menu in (style, ratio):
        body.append(menu)
        menu.connect("notify::selected", draw)
    art.connect("toggled", draw)
    draw()

    def save():
        if not data:
            return
        try:
            status.set_text(
                "Saved · " + str(save_png(data, Path.home() / "Pictures" / "Selah"))
            )
        except OSError:
            status.set_text("Could not save. Check Pictures permissions or free space.")

    def copy(value):
        if value is not None:
            r.window.get_clipboard().set(value)
            status.set_text("Copied locally.")

    body.append(button("Save PNG · Pictures/Selah", save, style="tile"))
    body.append(button("Copy PNG", lambda: copy(image.get_paintable())))
    body.append(
        button(
            "Copy framed ASCII",
            lambda: copy(
                ascii_card(
                    text,
                    theme_menu().get_selected(),
                    list(RATIOS)[shape_menu().get_selected()],
                )
            ),
        )
    )
    body.append(
        button(
            "Copy Markdown",
            lambda: copy("\n".join("> " + s for s in text.splitlines())),
        )
    )
    body.append(status)


def mask(text, level):
    count = 0

    def replace(m):
        nonlocal count
        count += 1
        return (
            "___"
            if level and (level == 3 or count % (4 if level == 1 else 2) == 1)
            else m[0]
        )

    return re.sub(r"\w+(?:[’']\w+)*", replace, text)


class Recall:
    def __init__(self, r, text, verse, hint):
        self.r, self.text, self.label, self.hint = r, text, verse, hint
        self.matches = list(re.finditer(r"\w+(?:[’']\w+)*", text))
        self.serial = 0
        self.change(0)

    def change(self, level):
        self.serial += 1
        self.index = 0
        self.done = False
        self.label.set_margin_start(0)
        self.hidden = [
            m
            for i, m in enumerate(self.matches)
            if level and i % (4 if level == 1 else 2 if level == 2 else 1) == 0
        ]
        self.blanks = [m[0] for m in self.hidden]
        self.render()
        self.hint.set_text(
            "Type each missing initial  ·  ? for a hint"
            if level
            else "Choose a level below to begin."
        )

    def render(self, pulse=1):
        escape = GLib.markup_escape_text
        bits = []
        end = 0
        for i, m in enumerate(self.hidden):
            bits.append(escape(self.text[end : m.start()]))
            end = m.end()
            word = escape(m[0])
            accent = self.r.surfaces["accent"]
            if i >= self.index:
                word = (
                    f'<span font_family="monospace" foreground="#{accent}">___</span>'
                )
            elif i == self.index - 1 and pulse < 1:
                glint = spectrum(self.r.palette)[(i + round(6 * pulse)) % 7]
                word = f'<span weight="bold" foreground="#{glint}">{word}</span>'
            bits.append(word)
        self.label.set_markup("".join(bits) + escape(self.text[end:]))

    def type(self, ch):
        from motion import spring
        from reading import bloom

        if self.index >= len(self.blanks) or not (ch.isalnum() or ch == "?"):
            return False
        expected = self.blanks[self.index][0]
        self.serial += 1
        serial = self.serial
        self.label.set_margin_start(0)
        if ch == "?":
            self.hint.set_text("Next initial   ·   " + expected.upper())
            return True
        if ch.casefold() != expected.casefold():
            self.hint.set_text("Try again   ·   ? for a hint")
            self.render()
            spring(
                self.r,
                self.label,
                lambda t: (
                    self.label.set_margin_start(round(1 - t))
                    if self.serial == serial
                    else None
                ),
            )
            return True
        self.index += 1
        self.done = self.index == len(self.blanks)
        self.hint.set_text(
            "✦  SELAH" if self.done else "Type the next initial  ·  ? for a hint"
        )
        spring(
            self.r,
            self.label,
            lambda t: self.render(t) if serial == self.serial else None,
        )
        if self.done:
            bloom(self.r)
        return True


def practice(r, collection=None, index=0):
    if not r.flush_note():
        return
    if collection:
        ed, b, c, v = collection[index].split("|")
        text = (
            dict(r.bible.chapter(ed, b, int(c))).get(int(v))
            if ed in r.bible.editions
            else None
        )
        ref = f"{b} {c}:{v} · {ed}"
    else:
        text, ref = r.citation().rsplit("\n— ", 1)
    body = r.panel("Selah Pause")
    body.append(label(ref, "hud"))
    verse = label(text or "Passage not installed.", "prose")
    body.append(verse)
    buttons = flow(2)
    body.append(buttons)
    if text:
        hint = label("", "hud")
        body.insert_child_after(hint, verse)
        game = r.recall = Recall(r, text, verse, hint)
        game.change(3)
        for i, name in enumerate(("Reveal", "Light", "Half", "Recall")):
            buttons.append(button(name, lambda i=i: game.change(i), style="tile"))
    if collection:
        body.append(
            button(
                "Next passage →",
                lambda: practice(r, collection, (index + 1) % len(collection)),
            )
        )
