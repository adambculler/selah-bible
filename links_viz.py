"""Ranked links on a chapter-proportional strip. Hit testing uses the painted curve."""

import math
from engine import BOOKS, OSIS
from art import spectrum, rgb
from ui import Gdk, Gtk, Pango, button, label, box, describe
from motion import spring
import study


def links(reader, chapter=False):
    b, c, v = reader.place
    if not study.DB.is_file():
        return []
    src = f"{OSIS[BOOKS.index(b)]}.{c}."
    out = []
    where, args = (
        ("src>=? and src<?", (src, src + "~"))
        if chapter
        else ("src=?", (src + str(v),))
    )
    for dest, vote in study.database().execute(
        "select dest,votes from links where " + where + " order by votes desc", args
    ):
        first, _, last = dest.partition("-")
        parts = first.split(".")
        if len(parts) != 3 or parts[0] not in study.BOOK:
            continue
        name = study.BOOK[parts[0]]
        q = f"{name} {parts[1]}:{parts[2]}"
        if last and last != first:
            end = last.split(".")
            if len(end) != 3 or end[0] not in study.BOOK:
                continue
            q += (
                "–"
                + (study.BOOK[end[0]] + " " if end[0] != parts[0] else "")
                + (end[1] + ":" if parts[:2] != end[:2] else "")
                + end[2]
            )
        out.append((q, vote, name, int(parts[1]), int(parts[2])))
    return out


def show(reader, large=False, chapter=None, **options):
    full = reader.building_canvas
    chapter = full if chapter is None else chapter
    body = reader.canvas if full else reader.panel("Connections")
    data = links(reader, chapter)
    b, c, v = reader.place
    if full:
        tools = box(False, 8)
        tools.set_halign(Gtk.Align.START)
        tools.set_margin_top(5)
        tools.set_margin_start(14)
        body.append(tools)
        for name, val in [("CH", True), ("VS", False)]:
            n = len(data if val == chapter else links(reader, val))
            btn = button(
                f"{name}: {n:,} LINKS",
                lambda val=val: reader.switch(3, chapter=val),
                style="compact",
            )
            btn.get_child().set_wrap(False)
            btn.get_child().add_css_class("hud")
            if val == chapter:
                btn.add_css_class("current")
            tools.append(btn)
        tools.append(label(f"// {b} {c}:{v}", "hud"))
    if not data:
        body.append(label("No indexed links here, or study pack not installed."))
        return
    counts = [reader.bible.chapters(reader.ed, n) for n in BOOKS]
    total = sum(counts)
    offsets = {n: sum(counts[:i]) for i, n in enumerate(BOOKS)}

    def pos(n, ch, num):
        return (offsets[n] + ch - 1 + num / 200) / total

    source = pos(b, c, v)
    thread_pts = []
    if options.get("thread"):
        import threads as thread_data

        found = thread_data.get(options["thread"])
        if found:
            for ref, _note in found[1]:
                parsed = thread_data.parse_ref(ref)
                if parsed:
                    thread_pts.append((ref, *parsed, pos(*parsed)))
    peak = max(1, data[0][1])
    laser = None
    selected = None
    phase = 1
    paths = []
    top = box(False)
    body.append(top)
    top.append(label(f"{b} {c}:{v}  ·  {len(data)} connections", "hud"))
    top.append(
        button(
            "[THREADS]",
            lambda: reader.switch(3, thread=reader.thread or "The Seed & The Lamb"),
            style="compact",
        )
    )
    if not large:
        top.append(
            button(
                "⤢ Expand",
                lambda: reader.drill(1, lambda: show(reader, True), True),
                style="compact",
            )
        )
    area = Gtk.DrawingArea(
        content_height=max(156, reader.window.get_height() - 310) if large else 158
    )
    body.append(area)
    describe(
        area, "Connections from Genesis to Revelation. The same links are listed below."
    )
    top.set_visible(not full)
    if full:
        area.set_content_height(90)
        area.set_vexpand(True)
    preview = label("Move over a strand to preview a passage.", "small")
    card = box(not full, 16, "readout" if full else "card")
    body.append(card)
    current = 0

    def show_preview(index):
        nonlocal current
        current = index
        q, _, name, ch, num = data[index]
        text = dict(reader.bible.chapter(reader.ed, name, ch)).get(
            num, "Not numbered here"
        )
        if full:
            citation.set_text(f"┌─ {q} · {reader.ed}")
            preview.set_text(text)
            excerpt.get_vadjustment().set_value(0)
        else:
            preview.set_text(q + " · " + text)

    if full:
        # The plot alone claims extra vertical room. Long verses scroll inside the bar.
        card.set_vexpand(False)
        card.set_size_request(-1, 88)
        area.set_margin_bottom(max(0, round(reader.window.get_height() * 0.25) - 172))
        details = box(gap=4)
        details.set_hexpand(True)
        card.append(details)
        citation = label("", "accent")
        citation.add_css_class("hud")
        citation.set_wrap(False)
        citation.set_ellipsize(Pango.EllipsizeMode.END)
        details.append(citation)
        preview = label("", "passage")
        preview.set_valign(Gtk.Align.START)
        preview.set_margin_end(8)
        excerpt = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True
        )
        excerpt.set_child(preview)
        details.append(excerpt)
        action = button("↵ JUMP", lambda: jump(current), style="current")
        action.get_child().set_wrap(False)
        action.set_valign(Gtk.Align.CENTER)
        card.append(action)
        def navigate(_, keyval, code, state):
            nonlocal selected
            step = {Gdk.KEY_Right: 1, Gdk.KEY_Down: 1, Gdk.KEY_Left: -1, Gdk.KEY_Up: -1}.get(keyval)
            if not step or state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
                return False
            selected = (current + step) % len(data)
            show_preview(selected)
            area.queue_draw()
            return True

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", navigate)
        action.add_controller(keys)
        action.grab_focus()
        show_preview(0)
    else:
        card.append(preview)

    plate = axis = key = None

    def draw(_, target, w, h):
        import cairo

        nonlocal plate, axis, key
        base = h - 49
        gold = rgb(spectrum(reader.palette)[2])

        def composite():
            target.save()
            target.translate(0, base)
            target.scale(1, 0.4 + 0.6 * phase)
            target.translate(0, -base)
            target.set_source_surface(plate)
            target.paint_with_alpha((0.3 + 0.7 * phase) * (0.26 if selected is not None else 1))
            target.restore()
            target.set_source_surface(axis)
            target.paint()
            if thread_pts:
                for width, alpha in [(7, 0.16), (1.5, 0.9)]:
                    target.set_source_rgba(*gold, alpha)
                    target.set_line_width(width)
                    for i in range(len(thread_pts) - 1):
                        target.move_to(
                            12 + (w - 24) * thread_pts[i][4], base
                        )
                        target.line_to(
                            12 + (w - 24) * thread_pts[i + 1][4], base
                        )
                    target.stroke()
                for ref, _b, _c, _v, p in thread_pts:
                    target.set_source_rgba(*gold, 0.95)
                    target.arc(12 + (w - 24) * p, base, 4, 0, 2 * math.pi)
                    target.fill()
            if laser is not None:
                for width, alpha in [(7, 0.12), (1, 0.89)]:
                    target.set_source_rgba(*rgb(reader.palette[3]), alpha)
                    target.set_line_width(width)
                    target.move_to(laser, 0)
                    target.line_to(laser, base + 12)
                    target.stroke()
            if selected is not None:
                _, path, end = paths[len(data) - 1 - selected]
                ink = rgb(spectrum(reader.palette)[4])
                target.set_antialias(cairo.ANTIALIAS_BEST)
                target.append_path(path)
                target.set_source_rgba(*ink, 0.19)
                target.set_line_width(6)
                target.stroke_preserve()
                target.set_source_rgb(*gold)
                target.set_line_width(2.2)
                target.stroke()
                for x in (12 + (w - 24) * source, end):
                    target.arc(x, base, 6, 0, math.tau)
                    target.stroke()

        if key == (w, h, reader.palette):
            composite()
            return
        key = (w, h, reader.palette)
        plate = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        ctx = cairo.Context(plate)
        paths.clear()
        span = max(1, w - 24)
        origin = 12 + span * source
        colors = spectrum(reader.palette)
        axis = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        ctx = cairo.Context(axis)
        for i, n in enumerate(BOOKS):
            x = 12 + span * offsets[n] / total
            ctx.set_source_rgba(*rgb(colors[i % 7]), 0.73)
            ctx.rectangle(x, base, span * counts[i] / total - 0.25, 6)
            ctx.fill()
            for j in range(counts[i]):
                ctx.rectangle(x + j * span / total, base + 7, 0.45, 2 if j else 5)
            ctx.fill()
        ctx = cairo.Context(plate)
        ctx.set_antialias(cairo.ANTIALIAS_BEST)
        for i in reversed(range(len(data))):
            q, votes, n, ch, num = data[i]
            end = 12 + span * pos(n, ch, num)
            d = end - origin
            height = min(
                base - 5,
                (base - 10) * (0.17 + 0.72 * math.sqrt(abs(d) / span)) + (i % 9) * 1.6,
            )
            k = (
                int(abs(d) * 17 / span)
                + (3 if (BOOKS.index(n) < 39) != (BOOKS.index(b) < 39) else 0)
            ) % 7
            ctx.new_path()
            ctx.move_to(origin, base)
            bow = ((i % 5) - 2) * 2.6
            control = base - 4 * height / 3
            end = origin + d
            ctx.curve_to(origin + d / 3 + bow, control, end - d / 3 + bow, control, end, base)
            paths.append((i, ctx.copy_path(), end))
            weight = math.sqrt(max(0, votes) / peak)
            alpha = (0.10 if chapter else 0.22) + 0.63 * weight
            ink = rgb(colors[(i % 7) if chapter else k])
            ctx.set_source_rgba(*ink, alpha)
            ctx.set_line_width(0.85 + 0.85 * weight)
            ctx.stroke()
        from studio import short

        ctx = cairo.Context(axis)
        ctx.select_font_face("JetBrains Mono")
        ctx.set_font_size(11)
        ctx.set_source_rgb(*rgb(reader.palette[1]))
        right = 0
        for ix in (0, 1, 18, 22, 39, 42, 44, 65):
            a = 12 + span * offsets[BOOKS[ix]] / total
            name = short(BOOKS[ix])
            width = ctx.text_extents(name).x_advance
            left = round(max(5, min(w - width - 5, a - width / 2)))
            if left >= right:
                ctx.move_to(left, base + 25)
                ctx.show_text(name)
                right = left + width + 6
        notch = 12 + span * offsets[BOOKS[39]] / total
        ctx.set_source_rgb(*rgb(reader.palette[3]))
        ctx.move_to(round(notch - ctx.text_extents("OT │ NT").x_advance / 2), base + 42)
        ctx.show_text("OT │ NT")
        ctx.rectangle(notch - 1, base - 6, 2, 18)
        ctx.fill()
        ctx.arc(origin, base, 3, 0, math.tau)
        ctx.fill()
        composite()

    area.set_draw_func(draw)

    def update(t):
        nonlocal phase
        phase = t
        area.queue_draw()

    spring(reader, area, update, True)

    def hover(controller, x, y):
        nonlocal selected, laser
        area = controller.get_widget()
        laser = x
        area.queue_draw()
        import cairo

        if not paths:
            return None
        probe = cairo.Context(plate)
        idx = None
        for width in (3, 7, 14):
            probe.set_line_width(width)
            for i, path, _ in reversed(paths):
                probe.new_path()
                probe.append_path(path)
                if probe.in_stroke(x, y):
                    idx = i
                    break
            if idx is not None:
                break
        if idx == selected:
            return
        selected = idx
        area.queue_draw()
        if idx is not None:
            show_preview(idx)
        elif not full:
            preview.set_text("Genesis → Revelation  ·  select a strand")
        # Keep the last full-window preview when moving down to Open Passage.

    def jump(i):
        parts = study.sections(reader.bible, reader.ed, data[i][0])
        if parts:
            reader.find(parts[0])
        else:
            preview.set_text("This reference is unavailable in " + reader.ed)

    def pick(ctl, num, x, y):
        hover(ctl, x, y)
        if selected is not None:
            jump(selected)

    motion = Gtk.EventControllerMotion()

    def leave(controller):
        nonlocal laser, selected
        laser = selected = None
        controller.get_widget().queue_draw()

    motion.connect("leave", leave)
    motion.connect("motion", hover)
    area.add_controller(motion)
    tap = Gtk.GestureClick()
    tap.connect("released", pick)
    area.add_controller(tap)

    def batch(start):
        for i in range(start, min(len(data), start + 18)):
            q, _, name, ch, num = data[i]
            text = dict(reader.bible.chapter(reader.ed, name, ch)).get(
                num, "Not numbered here"
            )
            if q.count(":") > 1:
                from ui import disclosure

                exp = disclosure(q)
                sections = box()
                exp.set_child(sections)
                body.append(exp)
                for part in study.sections(reader.bible, reader.ed, q):
                    sections.append(button(part, lambda p=part: reader.find(p)))
            else:
                reader.tile(body, q, text, lambda i=i: jump(i))
        if len(data) > start + 18:
            more = button("More links", lambda: (body.remove(more), batch(start + 18)))
            body.append(more)

    if thread_pts:
        body.append(label(f"THREAD // {options['thread'].upper()}", "hud"))
        row = box(False)
        body.append(row)
        for ref, b, c, v, _p in thread_pts:
            row.append(
                button(
                    ref,
                    lambda b=b, c=c, v=v: reader.go(b, c, v),
                    style="compact",
                )
            )

    if not full:
        batch(0)
