"""Reader typography and frame-clock ornament. Scripture stays plain selectable text."""

from ui import Gtk, Pango, label, COLORS
from art import rgb, spectrum, scene, genre
from studio import animate, short
from engine import BOOKS
from motion import spring
from ui import box, button


def opener(r, head, title):
    b, ch, _ = r.place
    book = (
        "GOSPEL OF " + b.upper()
        if b in ("Matthew", "Mark", "Luke", "John")
        else b.upper()
    )
    row = box(False, 18)
    head.prepend(row)
    numeral = r.folio = label(f"{ch:02}", "folio")
    numeral.set_wrap(False)
    row.append(numeral)
    copy = box(gap=5)
    copy.set_hexpand(True)
    copy.set_valign(Gtk.Align.CENTER)
    row.append(copy)
    r.running_title = label(f"{book}  //  CHAPTER {ch:02}", "hud")
    copy.append(r.running_title)
    copy.append(Gtk.Separator())
    if title:
        copy.append(label(title, "section-title"))
    # Chapter navigation stays on H/L and ←/→; no PREV/NEXT buttons here.


def bloom(r):
    if not r.motion or r.focused:
        return
    root = r.window.get_child()
    stars = Gtk.DrawingArea(can_target=False)
    root.add_overlay(stars)
    phase = 0

    def paint(_, ctx, w, h):
        for i in range(16):
            ctx.set_source_rgba(*rgb(spectrum(r.palette)[i % 7]), 1 - phase)
            ctx.set_font_size(12 + i % 6)
            ctx.move_to(
                w / 2 + (i - 7.5) * (14 + phase * 9), h - 74 - (80 + i % 5 * 23) * phase
            )
            ctx.select_font_face("DejaVu Sans")
            ctx.show_text("+✦·*"[i % 4])

    def drift(t):
        nonlocal phase
        phase = t
        stars.queue_draw()
        if t >= 1 or r.focused:
            if stars.get_parent():
                root.remove_overlay(stars)

    stars.set_draw_func(paint)
    animate(r, stars, 600, drift)


def complete(r, paper):
    b, c, _ = r.place
    key = f"{b}|{c}"
    i = BOOKS.index(b)
    more = c < r.bible.chapters(r.ed, b)
    next_book = b if more else (BOOKS[i + 1] if i + 1 < len(BOOKS) else None)
    card = r.complete_card = box(False, gap=6, style="end-bar")
    card.set_visible(not r.focused)
    card.set_margin_top(30)
    end = label(f"┌─ END OF {b.upper()} {c:02}", "hud")
    end.set_hexpand(True)
    end.set_ellipsize(Pango.EllipsizeMode.END)
    end.set_wrap(False)
    card.append(end)

    def mark(go=False):
        if not r.flush_note():
            return
        marked = set(r.get("read", []))
        marked.add(key)
        r.save("read", sorted(marked))
        read_button().get_child().set_text("✓ READ")
        if go:
            r.turn(1)
        bloom(r)

    done = r.mark_read = button(
        "✓ READ" if key in r.get("read", []) else "✓ MARK READ", mark
    )
    read_button = done.weak_ref()
    card.append(done)
    r.mark_next = None
    if next_book:
        r.mark_next = button("✓ →", lambda: mark(True))
        r.mark_next.set_tooltip_text("Mark read and continue")
        card.append(r.mark_next)
        card.append(
            button(
                f"NEXT: {short(next_book)} {c + 1 if more else 1:02} →",
                lambda: r.turn(1),
                style="accent",
            )
        )
    card.append(label("─┐", "hud"))
    paper.append(card)
    # Room below the card so the last verses can still reach the optical line.
    spacer = r.reading_spacer = Gtk.Box(can_target=False)
    paper.append(spacer)
    pin_spacer(r)


def pin_spacer(reader):
    """Size the trailing spacer to ~45% of the viewport in Centered mode."""
    spacer = getattr(reader, "reading_spacer", None)
    page = getattr(reader, "page", None)
    if spacer is None or page is None:
        return
    view = page.get_height() or reader.stack.get_height()
    centered = reader.get("reading_scroll", "Centered") == "Centered"
    want = int(view * 0.45) if centered and view else 0
    if getattr(spacer, "pinned", None) == want:
        return
    spacer.pinned = want
    spacer.set_size_request(-1, want)


def toggle_layout(r):
    if not r.flush_note():
        return
    if r.get("parallel", ""):
        r.save("parallel", "")
    r.save("layout", "Verse by verse" if r.flowing else "Reader Flow")
    r.go(*r.place, end=r.end)


def clickable(reader, widget, resolve):
    widget.set_selectable(True)
    # A selectable GtkLabel claims pointer sequences for text selection. A
    # competing capture gesture receives a press but never the matching release.
    tap = next(
        (g for g in widget.observe_controllers() if isinstance(g, Gtk.GestureClick)),
        None,
    )
    if tap is None:
        tap = Gtk.GestureClick()
        widget.add_controller(tap)

    def pick(gesture, count, x, y):
        widget = gesture.get_widget()
        if (
            gesture.get_current_button() != 1
            or count != 1
            or widget.get_selection_bounds()[0]
        ):
            return
        dx, dy = widget.get_layout_offsets()
        ok, i, _ = widget.get_layout().xy_to_index(
            int((x - dx) * Pango.SCALE), int((y - dy) * Pango.SCALE)
        )
        if ok:
            for echo_start, (echo_end, echo) in getattr(widget, "echoes", {}).items():
                if echo_start <= i < echo_end:
                    open_echo(reader, widget, echo)
                    return
            if reader.lens:
                import lens

                if lens.inspect(reader, widget, i):
                    return
            reader.select(resolve(i))

    tap.connect_after("released", pick)

    def hover(_, x, y):
        if reader.lens:
            import lens

            lens.hover(reader, _.get_widget(), x, y)

    motion = Gtk.EventControllerMotion()
    motion.connect("motion", hover)
    widget.add_controller(motion)


def open_echo(reader, widget, echo):
    """Compact popover with the original Old Testament verse text."""
    reader.dismiss_pop()
    pop = reader.pop = Gtk.Popover(autohide=True)
    pop.set_parent(widget)
    body = box(True)
    pop.set_child(body)
    body.append(label("← " + echo["label"], "title"))
    verses = dict(reader.bible.chapter(reader.ed, echo["book"], echo["chapter"]))
    verse = verses.get(echo["verse"], "")
    if verse:
        body.append(label(verse, "prose"))
    controls = box(False)
    body.append(controls)
    open_button = button(
        "[↵ OPEN]",
        lambda: (reader.dismiss_pop(), reader.go(echo["book"], echo["chapter"], echo["verse"])),
        style="accent",
    )
    controls.append(open_button)
    controls.append(button("×", reader.dismiss_pop))
    pop.popup()


def paragraph(reader, paper, items, marked):
    row = label("", "prose")
    row.set_margin_bottom(15)
    row.set_margin_start(10)
    row.set_margin_end(10)
    paper.append(row)
    row.spans = {}
    row.echoes = {}
    row.marked = marked
    text = ""
    b, ch, _ = reader.place
    nt = BOOKS.index(b) >= 39
    show_echoes = nt and reader.get("echoes", True) and not reader.focused
    for n, s in items:
        if text:
            text += " "
        start = len(text.encode())
        text += str(n) + "\u2009" if reader.get("numbers", True) else ""
        a = len(text.encode())
        text += s
        row.spans[n] = (start, a, len(text.encode()), s)
        reader.rows[n] = row
        if show_echoes:
            import echoes

            echo = echoes.best_echo(b, ch, n)
            if echo:
                tag = " ← " + echo["label"]
                tag_start = len(text.encode())
                text += tag
                row.echoes[tag_start] = (len(text.encode()), echo)
    row.set_text(text)
    style_flow(reader, row)
    clickable(
        reader,
        row,
        lambda i, spans=row.spans: max(
            n for n, (start, *_) in spans.items() if start <= i
        ),
    )


def style_flow(reader, row):
    attrs = Pango.AttrList()

    def add(a, b, attr):
        attr.start_index = a
        attr.end_index = b
        attrs.insert(attr)

    def color(value):
        return tuple(round(x * 65535) for x in rgb(value))

    for n, (start, a, b, s) in row.spans.items():
        mark = reader.lib.lookup(reader.ref(n))
        if a > start:
            for attr in (
                Pango.attr_family_new("monospace"),
                Pango.attr_rise_new(6 * Pango.SCALE),
                Pango.attr_scale_new(0.6),
                Pango.attr_foreground_new(*color(reader.palette[3])),
            ):
                add(start, a, attr)
            if mark["bookmark"] or mark["note"]:
                add(start, a, Pango.attr_underline_new(Pango.Underline.SINGLE))
        emphasis_end = start
        if n == 1 and s.strip():
            # Preserve the source whitespace and Pango's UTF-8 byte offsets.
            import re

            phrase = re.match(r"\s*\S+(?:[ \t]+\S+){0,2}", s).group()
            emphasis_end = a + len(phrase.encode())
            add(
                a,
                emphasis_end,
                Pango.attr_foreground_new(*color(reader.surfaces["accent"])),
            )
            add(a, emphasis_end, Pango.attr_weight_new(Pango.Weight.BOLD))
        # Selection is a whisper tint on the exact verse span. Weight or size
        # would reflow the paragraph, so neither changes.
        if mark["color"] in COLORS:
            add(a, b, Pango.attr_background_new(*color(COLORS[mark["color"]])))
            add(a, b, Pango.attr_background_alpha_new(14500))
        elif reader.place[2] <= n <= reader.end:
            add(a, b, Pango.attr_background_new(*color(reader.surfaces["accent"])))
            add(a, b, Pango.attr_background_alpha_new(6500))
        for x, y in row.marked.get(n, ()):
            add(
                a + len(s[:x].encode()),
                a + len(s[:y].encode()),
                Pango.attr_foreground_new(*color(reader.red)),
            )
    row.set_attributes(attrs)


def paragraphs(reader, paper, headings, poetry, marked):
    group = []
    for n, s in reader.lines.items():
        poetic = n in poetry and " ".join(poetry[n].split()) == " ".join(s.split())
        if group and (n in headings or poetic or len(group) >= 5):
            paragraph(reader, paper, group, marked)
            group = []
        if n in headings:
            paper.append(label(headings[n], "section"))
        if poetic:
            paragraph(reader, paper, [(n, poetry[n])], marked)
            stanza = reader.rows[n]
            stanza.set_margin_start(28 if n % 2 == 0 else 10)
            stanza.set_margin_bottom(16 if n % 4 == 0 else 6)
        else:
            group.append((n, s))
    if group:
        paragraph(reader, paper, group, marked)


def banner(reader, kind, previous=None):
    b, ch, _ = reader.place
    widget = reader.banner
    from ascii_engine import render
    import bookart
    import plate_renderer
    import time

    use_book = bookart.has_book_art(b)
    plated = plate_renderer.resolve(b, ch) is not None
    strip = plate_renderer.available() and not plated and ch != 1
    import cairo

    if getattr(previous, "live", 0):
        previous.remove_tick_callback(previous.live)
        previous.live = 0
    widget.chapter = (b, ch)
    fading = plated and reader.motion and previous is not None and previous.chapter != widget.chapter
    # Carry the last composite, not a chain of old drawing functions. A second
    # turn before the first paint inherits exactly the same outgoing frame.
    prior = widget.frame = previous.frame if fading else None
    opened = None
    widget.set_content_height(210 if plated else (48 if strip else (150 if (ch == 1 or use_book) else 22)))
    elapsed = 4

    def paint(widget, ctx, w, h):
        nonlocal opened, prior, fading
        if plated:
            now = time.monotonic()
            if opened is None:
                opened = now
            age = now - opened
            frame = widget.frame
            if frame is prior or frame.get_width() != w or frame.get_height() != h:
                frame = widget.frame = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
            layer = cairo.Context(frame)
            layer.set_source_rgb(*rgb(reader.palette[0]))
            layer.paint()
            plate_renderer.draw(layer, w, h, reader.palette, age, b, ch,
                                motion=reader.motion, radius=reader.radius)
            if fading and reader.motion and age < 0.180:
                t = age / 0.180
                if prior is not None:
                    layer.set_source_surface(prior)
                else:
                    layer.set_source_rgb(*rgb(reader.palette[0]))
                layer.paint_with_alpha(1 - t * t * (3 - 2 * t))
            else:
                fading = False
                prior = None
            ctx.set_source_surface(frame)
            ctx.paint()
        elif strip:
            plate_renderer.horizon(ctx, w, h, reader.palette, b)
        elif use_book:
            bookart.render_book(ctx, w, h, reader.palette, elapsed, b, ch)
        elif kind.startswith("Promise") or ch > 1:
            render(ctx, w, h, reader.palette, elapsed, genre(BOOKS.index(b)))
        else:
            scene(ctx, w, h, reader.palette, 1, kind)

    widget.set_draw_func(paint)
    if getattr(widget, "live", 0):
        widget.remove_tick_callback(widget.live)
        widget.live = 0

    def tick(widget, clock):
        nonlocal elapsed
        if not reader.motion or reader.banner is not widget:
            widget.live = 0
            return False
        if (
            not reader.overture.get_visible()
            and reader.page.get_vadjustment().get_value() < widget.get_height()
        ):
            elapsed = 4 + clock.get_frame_time() / 1e6
            widget.queue_draw()
        return True

    if reader.motion and (use_book or plated or kind.startswith("Promise") or ch > 1):
        widget.live = widget.add_tick_callback(tick)


def verse_band(row, n):
    """Full vertical span of verse n, from its first line to its last."""
    layout = row.get_layout()
    start, _a, end, _s = row.spans[n]
    first, _ = layout.index_to_line_x(start, False)
    last_index = end - 1 if end > start else start
    last, _ = layout.index_to_line_x(max(start, last_index), False)
    last = max(first, last)
    it = layout.get_iter()
    top = bottom = None
    index = 0
    while True:
        y0, y1 = it.get_line_yrange()
        if index == first:
            top = y0
        if index == last:
            bottom = y1
            break
        if not it.next_line():
            bottom = y1
            break
        index += 1
    if top is None or bottom is None:
        top, bottom = it.get_line_yrange()
    return (
        row.get_layout_offsets()[1] + top / Pango.SCALE,
        max(1, (bottom - top) / Pango.SCALE),
    )


def align(reader, adjustment, value):
    # Moving the page to reveal a verse isn't additional reading progress.
    bottom = max(0, adjustment.get_upper() - adjustment.get_page_size())
    y = min(bottom, max(0, value))
    # Do not carry a fractional focus-scroll correction from GTK into the
    # next batch of rows or spring frame. Anchor to the selected verse.
    reader.progress_origin = (y, reader.progress_origin[1])
    adjustment.set_value(y)


def hud(reader):
    b, c, v = reader.place
    a = reader.page.get_vadjustment()
    y = a.get_value()
    bottom = max(0, a.get_upper() - a.get_page_size())
    origin, fraction = reader.progress_origin
    # GTK can clamp the initial offset when it learns the viewport height.
    if origin > bottom:
        origin = bottom
        reader.progress_origin = (origin, fraction)
    # Scroll continuously from the selected verse toward either chapter edge.
    if y < origin:
        fraction *= y / origin
    elif y > origin and bottom > origin:
        fraction += (1 - fraction) * (y - origin) / (bottom - origin)
    reader.progress_fraction = max(0, min(1, fraction))
    digits = 1 if len(reader.lines) > 101 else 0
    percent = f"{reader.progress_fraction:.{digits}%}"
    reader.status.set_text(f"{short(b)} {c:02}:{v:02} · {reader.ed}  {percent}")
    from hardware import gauge

    gauge(reader)
    reader.cursor.queue_draw()


def cursor(reader, old=None):
    if not reader.page:
        return
    reader.cursor_serial = getattr(reader, "cursor_serial", 0) + 1
    serial = reader.cursor_serial
    target = reader.place[2]
    # Use the actual verse order, including editions with gaps in numbering.
    index = list(reader.lines).index(target)
    reader.progress_origin = (
        reader.page.get_vadjustment().get_value(),
        index / max(1, len(reader.lines) - 1),
    )
    prior = reader.rows.get(old)
    current = reader.rows.get(target)

    def update(t):
        if reader.cursor_serial != serial:
            return
        reader.marker = (prior, current, t, old, target)
        reader.cursor.queue_draw()

    if prior is not None and old != target:
        spring(reader, reader.cursor, update)
    else:
        update(1)
    hud(reader)


def instruments(reader, main, overlay):
    indicator = reader.cursor = Gtk.DrawingArea(can_target=False)
    overlay.add_overlay(indicator)

    def draw_cursor(widget, ctx, w, h):
        if reader.focused or not hasattr(reader, "marker"):
            return
        if reader.lens:
            import lens

            lens.paint(reader, widget, ctx)
        old, new, t, a, b = reader.marker

        def bounds(row, n):
            ok, r = row.compute_bounds(widget)
            y = r.get_y()
            height = r.get_height()
            if hasattr(row, "spans"):
                offset, height = verse_band(row, n)
                y += offset
            return (
                r.get_x() + (-14 if reader.flowing else -4),
                y + 5,
                max(2, height - 10),
            )

        if not new or not new.get_mapped():
            return
        x, y, height = bounds(new, b)
        if old and t < 1 and old.get_mapped():
            _, prior, ph = bounds(old, a)
            y = prior + (y - prior) * t
            height = ph + (height - ph) * t
        for width, opacity in ((10, 0.07), (6, 0.14), (2, 1)):
            ctx.set_source_rgba(*rgb(reader.surfaces["accent"]), opacity)
            ctx.rectangle(x + 1 - width / 2, y, width, height)
            ctx.fill()

    indicator.set_draw_func(draw_cursor)
