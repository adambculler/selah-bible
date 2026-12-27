#!/usr/bin/env python3
"""Selah • offline reader for Omarchy."""

import math, sys, time
from pathlib import Path

if __name__ == "__main__":
    import cli

    args = cli.arguments(sys.argv[1:])
    if args.json or args.lookup:
        sys.exit(cli.lookup(args))
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gdk, GLib, Gio
from art import palettes
from engine import Bible
from library import Library

if __name__ == "__main__":
    sys.modules["selah"] = sys.modules[__name__]

from ui import (
    box,
    label,
    button,
    scroll,
    gap,
    describe,
    disclosure,
    Ink,
    COLORS,
    NAMES,
    V,
    tile,
)
from theme import Theme, default_theme

import reading
from studio import Studio, reveal, short
import hardware


class Reader(Theme, Studio):
    def __init__(self, app, path=None, *, window=None, library=None):
        self.bible = Bible()
        self.lib = library or Library(path)
        self.get = self.lib.get
        self.save = self.lib.set
        self.ed = self.get("edition", "BSB")
        if self.ed not in self.bible.editions:
            self.ed = self.bible.editions[0]
        self.window = window or Gtk.ApplicationWindow(
            application=app, title="Selah", default_width=930, default_height=830
        )
        self.window.add_css_class("selah")
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            self.window.get_display(), self.css, 900
        )
        self.apply_style()
        root = Gtk.Overlay()
        self.window.set_child(root)
        main = box(gap=0)
        root.set_child(main)
        self.overture = Gtk.DrawingArea(can_target=False, visible=False)
        root.add_overlay(self.overture)
        self.intro_timer = 0

        self.recall = None

        def interrupt(controller, *args):
            if (
                self.recall
                and controller is navigation
                and not args[2]
                & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK)
            ):
                value = Gdk.keyval_to_unicode(args[0])
                if value and self.recall.type(chr(value)):
                    return True
            if self.overture.get_visible():
                ambient = self.immersed
                self.skip_intro()
                if ambient:
                    if controller is click:
                        click.set_state(Gtk.EventSequenceState.CLAIMED)
                    return True
            return False

        click = Gtk.GestureClick()
        click.set_button(0)
        wheel = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        navigation = Gtk.EventControllerKey()
        for controller, signal in (
            (click, "pressed"),
            (wheel, "scroll"),
            (navigation, "key-pressed"),
        ):
            controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            controller.connect(signal, interrupt)
            self.window.add_controller(controller)
        # Selectable Scripture labels otherwise consume Left/Right as caret keys.
        navigation.connect("key-pressed", self.reading_arrow)
        hardware.top(self, main)
        overlay = Gtk.Overlay(vexpand=True)
        self.mount(main, overlay)
        self.stack = Gtk.Stack(vexpand=True)
        overlay.set_child(self.stack)
        reading.instruments(self, main, overlay)
        self.edge = Gtk.DrawingArea(can_target=False, visible=False)
        overlay.add_overlay(self.edge)
        self.edge.set_draw_func(self.fold)
        self.side = box(style="drawer")
        self.side.set_halign(Gtk.Align.END)
        self.side.set_visible(False)
        self.exit_focus = button(
            "Leave focus · Esc", self.focus, "view-restore-symbolic"
        )
        self.exit_focus.set_halign(Gtk.Align.END)
        self.exit_focus.set_valign(Gtk.Align.START)
        self.exit_focus.set_visible(False)
        overlay.add_overlay(self.exit_focus)
        self.shield = Gtk.Box(visible=False)
        overlay.add_overlay(self.shield)
        self.dismiss = Gtk.GestureClick()
        self.dismiss.connect("released", lambda *_: self.close_panel())
        self.shield.add_controller(self.dismiss)
        self.drawer = Gtk.Revealer(halign=Gtk.Align.END)
        overlay.add_overlay(self.drawer)
        self.drawer.set_child(self.side)

        def finished(widget, _):
            if (
                not self.docked
                and not widget.get_reveal_child()
                and not widget.get_child_revealed()
            ):
                widget.set_child(self.side)

        self.drawer.connect("notify::child-revealed", finished)
        tabs = Gtk.EventControllerKey()
        tabs.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        tabs.connect("key-pressed", self.panel_tab)
        self.side.add_controller(tabs)
        sensor = Gtk.DrawingArea(can_target=False)
        overlay.add_overlay(sensor)
        sensor.connect("resize", lambda _, w, h: self.reflow(w))
        hardware.bottom(self, main)
        self.shield.add_css_class("shield")
        key = Gtk.EventControllerKey()
        key.connect("key-pressed", self.key)
        self.window.add_controller(key)
        self.page = None
        self.focused = False
        self.full = False
        self.draft = None
        self.stack.connect("notify::transition-running", self.prune)
        self.window.connect("close-request", self.close_reader)
        saved_place = self.get("place", None)
        self.place = tuple(saved_place or ["John", 1, 1])
        self.reopen(opening=bool(saved_place or self.get("scene", None)))
        self.theme_watches = []
        self.theme_timer = 0
        self.watch_theme()
        self.window.connect("unrealize", self.stop_watching)
        self.window.connect("unrealize", lambda *_: self.dismiss_pop())

        settings = Gtk.Settings.get_default()
        listener = settings.connect("notify::gtk-enable-animations", self.system_motion)
        self.window.connect(
            "unrealize",
            lambda *_: (
                settings.disconnect(listener)
                if settings.handler_is_connected(listener)
                else None
            ),
        )

    def close_reader(self, *_):
        import sqlite3

        if self.close_panel():
            return True
        try:
            if self.page.get_height() and self.rows[self.place[2]].get_height():
                self.save("viewport", [self.ref(), self.end, *self.anchor()])
        except (OSError, sqlite3.Error):
            # The note was already committed. Do not trap someone over a scroll position.
            pass
        return False

    def reopen(self, opening=False):
        from library import valid_view

        view = self.get("viewport")
        position = self.get("place", ["John", 1, 1])
        if valid_view(view) and view[0] == "|".join([self.ed, *map(str, position)]):
            if self.go(
                *position, opening=opening, end=view[1], anchor=view[2:], returning=True
            ):
                return
        if not self.go(*position, opening=opening, returning=True):
            self.go("John", 1, 1, opening=opening, returning=True)

    def skip_intro(self):
        if self.intro_timer:
            self.overture.remove_tick_callback(self.intro_timer)
            self.intro_timer = 0
        self.immersed = False
        self.overture.set_visible(False)
        self.overture.set_draw_func(None)

    def start_thread(self, name):
        """Begin (or switch to) a Biblical Thread at its first stop."""
        import threads

        if not threads.get(name):
            return False
        self.thread = name
        self.thread_index = 0
        self.go(*threads.parse_ref(threads.get(name)[1][0][0]))
        return True

    def thread_step(self, delta):
        """Step through the active thread's stops; wraps at the ends."""
        import threads

        if not getattr(self, "thread", None):
            return False
        found = threads.get(self.thread)
        if not found:
            return False
        count = len(found[1])
        self.thread_index = (self.thread_index + delta) % count
        self.go(*threads.parse_ref(found[1][self.thread_index][0]))
        return True

    def clear_thread(self):
        self.thread = None
        self.thread_index = 0
        if self.mode == 1:
            self.go(*self.place, end=self.end)

    def ambient(self):
        self.dismiss_pop()
        import plate_renderer

        b, ch, v = self.place
        if plate_renderer.available() and plate_renderer.resolve(b, ch):
            self.play_plate_ambient(b, ch, v)
            return
        self.play_opening("Promise", True)

    def play_plate_ambient(self, book, chapter, verse):
        import plate_renderer
        import time

        self.skip_intro()
        self.immersed = True
        layer = self.overture
        layer.set_opacity(1)
        layer.set_visible(True)
        opened = time.monotonic()
        texts = [text for n, text in self.bible.chapter(self.ed, book, chapter) if n == verse]
        verse_text = texts[0] if texts else ""
        reference = f"{book} {chapter}:{verse} · {self.ed}"

        def paint(_, c, w, h):
            import cairo
            import gi

            gi.require_version("PangoCairo", "1.0")
            from gi.repository import Pango, PangoCairo

            plate_renderer.draw(c, w, h, self.palette, time.monotonic() - opened, book, chapter,
                                motion=self.motion, radius=self.radius)
            from art import rgb, palettes
            layout = PangoCairo.create_layout(c)
            layout.set_width((w - 96) * Pango.SCALE)
            layout.set_wrap(Pango.WrapMode.WORD_CHAR)
            layout.set_alignment(Pango.Alignment.CENTER)
            layout.set_font_description(Pango.FontDescription(f"Noto Serif {max(18, h // 28)}"))
            layout.set_text(verse_text, -1)
            _, lh = layout.get_pixel_size()
            y = h * 0.82 - lh
            light = plate_renderer.is_light(self.palette)
            tones = palettes['Vespers'] if light else self.palette
            base = plate_renderer.LIGHT_PLATES if light else tones[0]
            feather = max(16, h * .055)
            span = lh + 48 + 2 * feather
            scrim = cairo.LinearGradient(0, y-feather, 0, y-feather+span)
            for stop, opacity in ((0,0), (feather/span,.55), (1-feather/span,.55), (1,0)):
                scrim.add_color_stop_rgba(stop, *rgb(base), opacity)
            c.save()
            if light:
                plate_renderer.inset_path(c, w, h, self.radius)
                c.clip()
            c.set_source(scrim)
            c.paint()
            c.restore()
            c.set_source_rgb(*rgb(tones[1]))
            c.save()
            c.translate(48, y)
            PangoCairo.show_layout(c, layout)
            c.restore()
            c.set_font_size(max(14, h // 40))
            c.set_source_rgba(*rgb(tones[2]), 0.9)
            ext = c.text_extents(reference)
            c.move_to((w - ext.x_advance) / 2, y + lh + 34)
            c.show_text(reference)

        layer.set_draw_func(paint)

        def rise(widget, clock):
            if not self.motion:
                self.intro_timer = 0
                self.skip_intro()
                return False
            widget.queue_draw()
            return True

        if self.motion:
            self.intro_timer = layer.add_tick_callback(rise)

    def play_opening(self, kind, ambient=False):
        from art import opening

        self.skip_intro()
        if not ambient and (not self.motion or kind == "Off"):
            return
        self.immersed = ambient
        layer = self.overture
        layer.set_opacity(1)
        layer.set_visible(True)
        elapsed = 0 if self.motion else 4
        last = None
        verses = [""]
        if ambient:
            passages = [
                ("Psalms", 23, 1),
                ("John", 1, 5),
                ("1 John", 4, 19),
                ("Psalms", 119, 105),
            ]
            verses = [
                f"{text}   — {b} {ch}:{v} · {self.ed}"
                for b, ch, v in passages
                for n, text in self.bible.chapter(self.ed, b, ch)
                if n == v
            ] or [""]

        def paint(_, c, w, h):
            opening(
                c,
                w,
                h,
                self.palette,
                elapsed / 3.2,
                kind,
                verses[int(elapsed // 12) % len(verses)],
            )

        layer.set_draw_func(paint)

        def rise(widget, clock):
            nonlocal elapsed, last
            now = clock.get_frame_time()
            if last is not None:
                elapsed += min(0.05, max(0, (now - last) / 1e6))
            last = now
            if (not ambient and elapsed >= 3.8) or not self.motion:
                self.intro_timer = 0
                self.skip_intro()
                return False
            widget.queue_draw()
            if not ambient and elapsed > 3.2:
                fade = (elapsed - 3.2) / 0.6
                widget.set_opacity(1 - fade * fade * (3 - 2 * fade))
            return True

        if self.motion:
            self.intro_timer = layer.add_tick_callback(rise)

    def system_motion(self, *_):
        self.apply_style()
        reading.banner(self, self.get("scene", "Promise"))
        if not self.motion:
            self.skip_intro()
            self.stack.set_transition_duration(0)
            self.drawer.set_transition_duration(0)
            self.banner.queue_draw()
            for n, ink in self.ink.items():
                if ink.timer:
                    ink.paint(self.lib.lookup(self.ref(n))["color"], False)

    def ref(self, n=None):
        b, c, v = self.place
        return f"{self.ed}|{b}|{c}|{n or v}"

    def prune(self, *_):
        if self.stack.get_transition_running():
            return
        child = self.stack.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            if child != self.page:
                self.stack.remove(child)
            child = nxt

    def anchor(self):
        if not self.page or self.page.get_vadjustment().get_value() < 1:
            return (None, 0)
        for n, row in self.rows.items():
            ok, bounds = row.compute_bounds(self.page)
            if ok and bounds.get_y() >= 0:
                return n, bounds.get_y()
        return (None, self.page.get_vadjustment().get_value())

    light_turns = False

    def fold(self, widget, c, w, h):
        import cairo
        from math import sin, pi
        from art import rgb

        t = self.leaf_phase
        lift = sin(pi * t)
        if lift <= 0.001:
            return
        x = w * ((1 - t) ** 3 if self.forward else 1 - (1 - t) ** 3)
        depth = min(62, w * 0.085) * lift
        c.translate(x, 0)
        c.transform(cairo.Matrix(1, 0, -depth * 0.24 / max(1, h), 1, 0, 0))
        g = cairo.LinearGradient(-depth, 0, depth, 0)
        paper = rgb(self.palette[0])
        light = rgb("fff2d5")
        for u, col, a in (
            (0, paper, 0),
            (0.28, paper, 0.75),
            (0.44, light, 0.26),
            (0.49, light, 0.55),
            (0.5, (0, 0, 0), 0.35),
            (1, (0, 0, 0), 0),
        ):
            g.add_color_stop_rgba(u, *col, a * lift)
        c.set_source(g)
        c.rectangle(-depth, 0, 2 * depth, h)
        c.fill()

    def observe_turn(self, stack, clock, page):
        if page != self.page:
            return False
        if not self.motion or not stack.get_transition_running():
            self.edge.set_visible(False)
            return False
        now = clock.get_frame_time()
        if self.edge.get_visible():
            if self.last_frame is None:
                self.leaf_start = now
            self.leaf_phase = min(
                1,
                (now - self.leaf_start)
                / (1000 * max(1, stack.get_transition_duration())),
            )
            self.edge.queue_draw()
        if self.last_frame is not None and now - self.last_frame > 36000:
            self.slow_frames += 1
        self.last_frame = now
        if self.slow_frames >= 3:
            self.light_turns = True
        return not self.light_turns

    def go(
        self,
        b,
        c,
        v=1,
        direction=0,
        opening=False,
        end=None,
        returning=False,
        anchor=None,
    ):
        if b not in self.bible.books(self.ed) or not 1 <= c <= self.bible.chapters(
            self.ed, b
        ):
            return False
        lines = dict(self.bible.chapter(self.ed, b, c))
        if v not in lines or (end is not None and end not in lines):
            return False
        if not self.flush_note():
            return False
        if self.page is None:
            self.trail = []
            self.save_timer = 0
        elif not returning and (self.place != (b, c, v) or self.current_ed != self.ed):
            self.trail.append((self.current_ed, *self.place, self.end, self.anchor()))
            self.trail = self.trail[-80:]
        if self.mode != 1:
            self.switch(1)
        self.current_ed = self.ed
        self.end = end or v
        self.close_panel()
        self.place = (b, c, v)
        self.lines = lines
        self.badge()
        history = self.get("history", [])
        here = self.ref()
        self.lib.set_many(
            {
                "place": list(self.place),
                "edition": self.ed,
                "history": [here] + [x for x in history if x != here][:39],
            }
        )
        self.location.get_child().set_text(f"{b} {c} ▾")
        self.location.set_tooltip_text("Contents — choose a book or chapter · G")
        describe(self.location, f"Choose a passage. Reading {b} {c}")
        describe(
            self.version, "Choose translation. Reading " + NAMES.get(self.ed, self.ed)
        )
        self.version.get_child().set_text(f"{self.ed} ▾")
        self.status.set_text(f"{b} {c}   ·   {self.ed}")
        page = box(gap=0)
        previous = getattr(self, "banner", None)
        self.banner = Gtk.DrawingArea(content_height=144)
        kind = self.get("scene", "Promise")
        self.banner.set_visible(kind not in ("Plain", "Off") and not self.focused)
        page.append(self.banner)
        if opening:
            self.play_opening(kind)
        else:
            self.skip_intro()
        reading.banner(self, kind, previous)
        head = box(gap=3, style="head")
        head.set_visible(not self.focused)
        self.colophon = head
        self.complete_card = self.mark_next = None
        secondary = self.get("parallel", "")
        if secondary == self.ed or secondary not in self.bible.editions:
            secondary = ""
        comparison = dict(self.bible.chapter(secondary, b, c)) if secondary else {}
        self.invite = opening and not self.get("welcomed", False) and not secondary
        if secondary:
            head.append(
                button(
                    f"{self.ed}   /   {secondary}   ·   Change",
                    self.comparison,
                    style="accent",
                )
            )
        elif self.invite:
            self.version.set_tooltip_text("Find your translation · T")
            self.save("welcomed", True)
        paper = box(gap=2, style="paper")
        clamp = Adw.Clamp(
            maximum_size=1220 if secondary else self.get("width", 720),
            tightening_threshold=480,
        )
        title_clamp = Adw.Clamp(
            maximum_size=clamp.get_maximum_size(), tightening_threshold=480
        )
        title_clamp.set_child(head)
        page.append(title_clamp)
        clamp.set_child(paper)
        page.append(clamp)
        if getattr(self, "thread", None) and not self.focused:
            import threads as thread_data

            found = thread_data.get(self.thread)
            if found:
                name, stops = found
                i = min(max(self.thread_index, 0), len(stops) - 1)
                ref, note = stops[i]
                rail = box(False, style="rail")
                rail.append(
                    label(
                        f"THREAD // {name.upper()} [{i + 1}/{len(stops)}] · {ref.upper()} · {note}",
                        "hud",
                    )
                )
                rail.append(
                    button("[", lambda: self.thread_step(-1), style="compact")
                )
                rail.append(
                    button("]", lambda: self.thread_step(1), style="compact")
                )
                rail.append(button("×", self.clear_thread, style="compact"))
                page.append(rail)
        self.rows = {}
        self.numbers = {}
        self.twins = {}
        self.ink = {}
        from typeset import formatting, speech

        headings, poetry = formatting(self.ed, b, c)
        marked = speech(self.ed, b, c, lines) if self.get("red", False) else {}
        show_titles = self.get("headings", True)
        headings = dict(headings)
        reading.opener(self, head, headings.pop(1, None) if show_titles else None)

        def add_line(n, text, prepend=False):
            heading = None
            if show_titles and n in headings:
                heading = label(headings[n], "section")
                heading.set_margin_top(9)
                heading.set_margin_bottom(8)
                if not prepend:
                    paper.append(heading)
            if n in poetry and " ".join(poetry[n].split()) == " ".join(text.split()):
                text = poetry[n]
            row = Gtk.Button()
            row.add_css_class("verse")
            row.connect("clicked", lambda *_: self.select(n))
            line = box(False, 8)
            row.set_child(line)
            number = label(str(n), "number")
            number.set_width_chars(2)
            number.set_valign(Gtk.Align.START)
            line.append(number)
            prose = Ink(text)
            self.ink[n] = prose
            reading.clickable(self, prose.prose, lambda _: n)
            if n in marked:
                self.red_ink(prose, marked[n])
            if secondary:
                duo = box((self.stack.get_width() or self.window.get_width()) < 820, 14)
                duo.set_hexpand(True)
                line.append(duo)
                for code, chunk in [
                    (self.ed, prose),
                    (
                        secondary,
                        label(comparison.get(n, "No matching verse number"), "prose"),
                    ),
                ]:
                    col = box(gap=3)
                    col.append(label(code, "eyebrow"))
                    col.append(chunk)
                    duo.append(col)
                duo.set_homogeneous(duo.get_orientation() != V)
                self.twins[n] = duo
            else:
                line.append(prose)
            self.rows[n] = row
            self.numbers[n] = number
            if prepend:
                paper.prepend(row)
                if heading:
                    paper.prepend(heading)
            else:
                paper.append(row)
            self.decorate(n)

        # Build the requested passage before measuring verses above it.
        at, offset = anchor if anchor is not None else (v, 55)
        if at is not None and at not in lines:
            at, offset = v, 55
        index = list(lines).index(v)
        # On a narrow tile the translations stack. Avoid shaping several screens
        # of invisible text before painting the requested passage.
        parallel_jump = (
            secondary and self.stack.get_width() and index >= 10 and not anchor
        )
        stacked = self.stack.get_width() < 820
        start = index if index >= 10 and not anchor else 0
        before = list(lines.items())[:start]
        pending = list(lines.items())[start:]
        initial = max(
            10, index - start + 8, list(lines).index(at) + 14 if at and anchor else 0
        )
        if parallel_jump:
            # Budget a screen of short verses, adjusting for leading and tile height.
            line = self.get("size", 21) * self.get("spacing", 1.62)
            row_estimate = (1.35 * line + 30) * (2 if stacked else 1)
            initial = max(4, int((self.stack.get_height() - offset) / row_estimate) + 1)
        if anchor and at is None and offset:
            initial = len(lines)

        def fill(count):
            for n, text in pending[:count]:
                add_line(n, text)
            del pending[:count]
            if not pending:
                reading.complete(self, paper)

        self.flowing = (
            self.get("layout", "Reader Flow") == "Reader Flow" and not secondary
        )
        if self.flowing:
            before = []
            pending = []
            reading.paragraphs(
                self, paper, headings if show_titles else {}, poetry, marked
            )
        fill(initial)
        self.scroll_tick = None
        self.page = scroll(page)
        self.stack.add_child(self.page)
        self.page.connect("notify::height", lambda *_: reading.pin_spacer(self))
        self.page.add_tick_callback(lambda *_: reading.pin_spacer(self) or False)
        adjust = self.page.get_vadjustment()
        for event in ("changed", "value-changed"):
            adjust.connect(
                event,
                lambda a: (
                    reading.hud(self)
                    if self.page and a == self.page.get_vadjustment()
                    else None
                ),
            )
        reading.cursor(self)
        if before:
            # Prime the viewport before allocation; GTK clamps the final verse to the foot.
            width = self.stack.get_width() or self.window.get_width()
            if width:
                # Start with the target itself. Even a final verse can be taller
                # than the viewport with large print or stacked translations.
                intro = (
                    head.measure(V, width).minimum
                    + self.banner.measure(V, width).minimum
                )
                height = page.measure(V, width).minimum if not pending else intro
                target_y = intro - offset
                if not pending and height < self.stack.get_height() + intro:
                    original = height
                    while before and height < self.stack.get_height() + intro:
                        add_line(*before.pop(), prepend=True)
                        height = page.measure(V, width).minimum
                    target_y += height - original
                    self.rows = dict(sorted(self.rows.items()))
                adjust.set_upper(height)
                reading.align(self, adjust, target_y)
        if before or pending:
            # One bounded batch per frame. Build toward the nearest unfinished edge.
            batch = 3 if secondary else 6

            def extend(widget, clock):
                nonlocal settling
                if self.lines is not lines or not self.window.get_application():
                    return False
                width = page.get_width()
                if not width:
                    return True
                y = adjust.get_value()
                # A slow first paint can push the glide beyond the fill timer.
                # Keep the last frame clear unless the reader is moving or seeking.
                if not y and not before:
                    if self.stack.get_transition_running():
                        settling = True
                        return True
                    if settling:
                        settling = False
                        return True
                below = adjust.get_upper() - adjust.get_page_size() - y
                if before and (not pending or y <= below):
                    previous = page.measure(V, width).minimum
                    for _ in range(min(batch, len(before))):
                        add_line(*before.pop(), prepend=True)
                    self.rows = dict(sorted(self.rows.items()))
                    height = page.measure(V, width).minimum
                    adjust.set_upper(height)
                    reading.align(self, adjust, y + height - previous)
                else:
                    fill(batch)
                return bool(before or pending)

            def queue_more(*_):
                nonlocal listener
                if listener:
                    adjust.disconnect(listener)
                    listener = None
                    if self.lines is lines:
                        self.page.add_tick_callback(extend)
                return False

            listener = adjust.connect("value-changed", queue_more)
            GLib.timeout_add(
                465 if self.intro_timer else 210 if self.motion else 1, queue_more
            )
        tr = Gtk.StackTransitionType
        mode = (
            self.get("turn", "Glide")
            if self.motion and not self.light_turns
            else "Instant"
        )
        paper_turn = bool(direction and mode == "Glide")
        self.stack.set_transition_duration(
            285 if paper_turn else 165 if self.motion else 0
        )
        self.forward = direction > 0
        self.leaf_phase = 0
        self.edge.set_visible(False)
        effect = (
            (tr.UNDER_LEFT if self.forward else tr.OVER_RIGHT)
            if paper_turn
            else tr.CROSSFADE
        )
        self.stack.set_transition_type(
            tr.NONE if opening or mode == "Instant" else effect
        )
        self.stack.set_visible_child(self.page)
        self.prune()
        settling = self.stack.get_transition_running() and mode != "Instant"
        if settling:
            self.edge.set_visible(paper_turn)
            self.last_frame = None
            self.slow_frames = 0
            self.stack.add_tick_callback(self.observe_turn, self.page)
        if (anchor and (at or offset)) or (not anchor and v != next(iter(lines))):
            target = self.rows[at or v]
            current = self.page
            applied = None

            def jump(*_):
                nonlocal applied
                if current != self.page:
                    return False
                if target.get_height() == 0:
                    return True
                adjust = current.get_vadjustment()
                if applied is not None and adjust.get_value() != applied:
                    return False
                ok, bounds = target.compute_bounds(current)
                if not ok:
                    return False
                y = adjust.get_value() + bounds.get_y() - offset if at else offset
                if self.flowing and not anchor:
                    # Direct jumps name a verse. Saved anchors are row-relative.
                    y += reading.verse_band(target, v)[0]
                # A saved viewport may have been scrolled away from the selection.
                follow = True
                if anchor:
                    ok, row = self.rows[v].compute_bounds(current)
                    top = adjust.get_value() + row.get_y() - y
                    follow = ok and -row.get_height() < top < current.get_height()
                if follow:
                    reading.align(self, adjust, y)
                else:
                    self.progress_origin = (0, 0)
                    adjust.set_value(max(0, y))
                # A narrow layout can settle one frame later. Never override a reader's scroll.
                verify = applied is None and bool(anchor) and at is not None
                applied = adjust.get_value()
                return verify

            current.add_tick_callback(jump)
        return True

    def decorate(self, n):
        if self.flowing:
            return reading.style_flow(self, self.rows[n])
        mark = self.lib.lookup(self.ref(n))
        row = self.rows[n]
        self.ink[n].paint(mark["color"], self.motion)
        b, c, _ = self.place
        details = [f"{b} {c}:{n}", self.ed, self.lines[n]]
        if n in self.twins:
            secondary = self.get("parallel")
            other = self.twins[n].get_last_child().get_last_child()
            details.extend([secondary, other.get_text()])
        if mark["bookmark"]:
            details.append("Bookmarked")
        if mark["note"]:
            details.append("Has a note")
        if mark["color"]:
            details.append(mark["color"] + " highlight")
        describe(row, ". ".join(details))
        if self.place[2] <= n <= self.end:
            row.add_css_class("selected")
        else:
            row.remove_css_class("selected")
        if (
            mark["bookmark"]
            and "◆" not in self.numbers[n].get_text()
            and self.numbers[n].get_mapped()
        ):
            reveal(self, self.numbers[n])
        self.numbers[n].set_text(
            (str(n) if self.get("numbers", True) else "")
            + (" ◆" if mark["bookmark"] else " •" if mark["note"] else "")
        )

    def turn(self, delta, *, last_verse=False):
        b, c, _ = self.place
        books = self.bible.books(self.ed)
        i = books.index(b)
        c += delta
        if c < 1:
            if i == 0:
                return
            b = books[i - 1]
            c = self.bible.chapters(self.ed, b)
        if c > self.bible.chapters(self.ed, b):
            if i + 1 == len(books):
                return
            b = books[i + 1]
            c = 1
        verses = self.bible.chapter(self.ed, b, c)
        if not verses:
            return
        target = verses[-1 if last_verse else 0][0]
        tab = self.active_tab
        if self.go(b, c, target, delta) and tab is not None:
            self.studio(tab)

    def select(self, n):
        tab = self.active_tab
        if not self.flush_note():
            return
        if tab is None and self.close_panel():
            return
        b, c, old = self.place
        last = self.end
        self.place = (b, c, n)
        self.end = n
        self.save("place", list(self.place))
        for k in self.rows:
            if old <= k <= last or k == n:
                self.decorate(k)
        reading.cursor(self, old)
        self.badge()
        if tab is None and not self.lens:
            self.quick()
        elif tab is not None:
            self.studio(tab)

    def highlight(self, name):
        for n in self.lines:
            if self.place[2] <= n <= self.end:
                self.lib.mark(self.ref(n), color=name)
                if n in self.rows:
                    self.decorate(n)

    def citation(self):
        b, c, v = self.place
        span = f"–{self.end}" if self.end != v else ""
        text = " ".join(s for n, s in self.lines.items() if v <= n <= self.end)
        return f"{text}\n— {b} {c}:{v}{span} ({self.ed})"

    def back(self):
        if not self.flush_note():
            return
        resume = getattr(self, "return_search", None)
        if resume and resume[0] == len(self.trail):
            self.return_search = None
            _, edition, scroller, hit, y, live = resume
            if edition == self.ed:
                self.panel("Find" if live else "Results")
                self.side.remove(self.side.get_last_child())
                self.side.append(scroller)
                if hit:
                    hit.grab_focus()
                scroller.get_vadjustment().set_value(y)
                return
        if not self.trail:
            return
        ed, b, c, v, end, anchor = self.trail.pop()
        self.close_panel()
        self.ed = ed
        self.go(b, c, v, end=end, returning=True, anchor=anchor)

    def flush_note(self):
        import sqlite3

        if not self.draft:
            return True
        ref, buf = self.draft
        if not buf.get_modified():
            return True
        try:
            self.lib.mark(ref, note=buf.get_text(*buf.get_bounds(), True))
        except (sqlite3.Error, OSError):
            self.notice.set_visible(True)
            return False
        self.notice.set_visible(False)
        buf.set_modified(False)
        if ref == self.ref():
            self.decorate(self.place[2])
            self.badge()
        return True

    def draft_changed(self, buf):
        if self.save_timer:
            GLib.source_remove(self.save_timer)

        def flush():
            self.save_timer = 0
            if self.draft and self.draft[1] == buf and self.window.get_application():
                self.flush_note()
            return False

        self.save_timer = GLib.timeout_add(300, flush)

    def close_panel(self):
        if not self.flush_note():
            return True  # veto GTK close-request
        if self.save_timer:
            GLib.source_remove(self.save_timer)
            self.save_timer = 0
        self.recall = None
        self.dismiss_pop()
        self.draft = None
        self.editor = None
        if self.docked:
            focus = self.window.get_focus()
            if focus and focus.is_ancestor(self.side):
                self.location.grab_focus()
        if self.building is None:
            self.active_tab = None
            self.wide_tool = False
            self.crumbs = []
            self.current_detail = None
            if self.docked:
                self.side.set_visible(False)
                self.layout_studio()
                self.side.set_visible(True)
        visible = self.side.get_visible()
        self.shield.set_visible(False)
        if visible and self.building is None:
            if (
                self.motion
                and self.drawer.get_child_revealed()
                and self.side.get_mapped()
            ):
                image = Gtk.WidgetPaintable.new(self.side).get_current_image()
                ghost = Gtk.Picture.new_for_paintable(image)
                ghost.set_can_shrink(False)
                self.drawer.set_child(ghost)
            self.drawer.set_transition_duration(155 if self.motion else 0)
            self.drawer.set_reveal_child(False)
        self.side.set_visible(False)
        if self.building != 2:
            self.map_view = None
        while self.side.get_first_child():
            self.side.remove(self.side.get_first_child())
        if visible and self.building is None:
            origin = self.panel_origin
            self.panel_origin = None
            if not (origin and origin.get_mapped() and origin.grab_focus()):
                (self.exit_focus if self.focused else self.location).grab_focus()
        return False

    def reading_arrow(self, ctl, keyval, code, state):
        if keyval not in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            return False
        if state & Gtk.accelerator_get_default_mod_mask():
            return False
        if self.side.get_visible() and self.active_tab is None:
            return False
        focus = self.window.get_focus()
        if isinstance(focus, (Gtk.Text, Gtk.Entry, Gtk.TextView, Gtk.Paned)) or (
            focus and focus.get_ancestor(Gtk.Popover)
        ):
            return False
        move = self.turn if keyval in (Gdk.KEY_Left, Gdk.KEY_Right) else self.step
        move(-1 if keyval in (Gdk.KEY_Left, Gdk.KEY_Up) else 1)
        return True

    def panel_tab(self, ctl, keyval, code, state):
        if self.active_tab is not None and not isinstance(
            self.window.get_focus(), (Gtk.Text, Gtk.Entry, Gtk.TextView)
        ):
            name = Gdk.keyval_name(keyval)
            if state & Gdk.ModifierType.CONTROL_MASK and name in (
                "1",
                "2",
                "3",
                "4",
                "5",
            ):
                self.studio(int(name) - 1)
                return True
        if self.docked:
            return False
        if keyval not in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            return False
        if state & (Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.CONTROL_MASK):
            return False
        reverse = keyval == Gdk.KEY_ISO_Left_Tab or state & Gdk.ModifierType.SHIFT_MASK
        direction = (
            Gtk.DirectionType.TAB_BACKWARD if reverse else Gtk.DirectionType.TAB_FORWARD
        )
        if not self.side.child_focus(direction):
            self.window.set_focus(None)
            self.side.child_focus(direction)
        return True

    def panel(self, title):
        self.skip_intro()
        if self.building_canvas:
            body = box(gap=8)
            self.canvas.append(scroll(body))
            return body
        if self.mode != 1:
            self.switch(1)
        if self.close_panel():
            return box()
        self.side.remove_css_class("shortcuts")
        if not getattr(self, "panel_origin", None):
            self.panel_origin = self.window.get_focus()
        bar = box(False)
        heading = label(title, "title")
        if title == "Reference":
            heading.set_wrap(False)
        bar.append(heading)
        bar.append(gap())
        bar.append(button("Close · Esc", self.close_panel, "window-close-symbolic"))
        self.side.append(bar)
        from art import panel_art

        strip = Gtk.DrawingArea()
        strip.set_content_height(56)
        strip.set_draw_func(
            lambda _, c, w, h, t=title: panel_art(c, w, h, self.palette, t)
        )
        self.side.append(strip)
        body = box(gap=10)
        self.side.append(scroll(body))
        self.tabs(bar, body)
        left = title == "Contents" or title in self.bible.books(self.ed)
        self.drawer.set_halign(Gtk.Align.START if left else Gtk.Align.END)
        self.drawer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_RIGHT
            if left
            else Gtk.RevealerTransitionType.SLIDE_LEFT
        )
        self.drawer.set_transition_duration(
            195 if self.motion and not self.light_turns else 0
        )
        self.side.set_visible(True)
        self.layout_studio()
        if not self.docked and self.drawer.get_child() != self.side:
            self.drawer.set_child(self.side)
        bar.get_last_child().grab_focus()
        return body

    tile = staticmethod(tile)

    def search(self):
        body = self.panel("Find")
        field = Gtk.Entry(placeholder_text="John 3:16  ·  or a phrase")
        body.append(field)
        describe(
            field,
            "Find a passage or phrase in " + self.ed + ", or type a colon for commands",
        )
        results = box()
        body.append(results)
        field.grab_focus()
        commands = {
            "study": ("Study this verse", self.study),
            "parallel": ("Read side by side", self.comparison),
            "translations": ("Choose a translation", self.versions),
            "library": ("My library", self.library),
            "focus": ("Leave focus" if self.focused else "Hide controls", self.focus),
            "theme": ("Settings", self.configure),
            "books": ("Browse books", self.browse),
        }
        commands.update(
            {
                "red": ("Toggle red letters", self.toggle_red),
                "canon": ("Contents", self.browse),
                "shortcuts": ("Keyboard shortcuts", self.shortcuts),
                "study": ("Open Study Studio", lambda: self.studio(0)),
            }
        )
        for name, i in [
            ("words", 0),
            ("links", 1),
            ("atlas", 2),
            ("map", 2),
            ("ref", 3),
            ("dict", 3),
            ("notes", 4),
        ]:
            commands[name] = (name.title(), lambda i=i: self.studio(i))
        hints = dict(
            words="W",
            links="C",
            atlas="M",
            map="M",
            ref="D",
            dict="D",
            notes="N",
            canon="G",
            books="G",
            translations="T",
            focus="F",
            shortcuts="?",
            back="Alt+←",
            study="S",
        )
        commands["back"] = ("Retrace passage", self.back)
        import delights

        commands["constellation"] = (
            "My Bible Map",
            lambda: delights.constellation(self),
        )

        def matches(q):
            key = q[1:].strip().casefold()
            return (
                [key]
                if key in commands
                else [name for name in commands if name.startswith(key)]
            )

        def perform(name):
            if not self.close_panel():
                commands[name][1]()

        def query(*_):
            q = field.get_text().strip()
            while results.get_first_child():
                results.remove(results.get_first_child())
            if not q:
                results.append(
                    button(
                        "Quick commands  ·  :",
                        lambda: field.set_text(":"),
                        style="accent",
                    )
                )
                return
            if q.startswith(":"):
                names = matches(q)
                for name in names:
                    item = button("", lambda name=name: perform(name), style="tile")
                    line = box(False)
                    line.append(label(":" + name, "accent"))
                    line.append(gap())
                    line.append(label(hints.get(name, "↵"), "hud"))
                    item.set_child(line)
                    item.set_tooltip_text(commands[name][0])
                    results.append(item)
                if not names:
                    results.append(
                        label("No command found. Type : to see all commands.", "small")
                    )
                return
            dest = self.bible.passage(self.ed, q)
            if dest:
                self.tile(results, q, "Read in " + self.ed, lambda: self.find(q))
                return
            self.results(q, results)

        def submit(*_):
            q = field.get_text().strip()
            if q.startswith(":"):
                names = matches(q)
                if len(names) == 1:
                    perform(names[0])
            elif q:
                self.find(q)

        field.connect("activate", submit)
        field.connect("changed", query)
        query()

    def results(self, q, body, offset=0):
        mode, hits, more = self.bible.results(self.ed, q, offset=offset)
        if not offset:
            body.append(label(f"{mode}  ·  {self.ed}  ·  {q[:60]}", "small"))
        if not hits:
            body.append(
                label("No match. Try a shorter phrase or check the reference.", "small")
            )
        # A result button must not keep its parent and all sibling rows alive.
        owner = body.weak_ref()
        edition = self.ed

        def read(b, c, v):
            parent = owner()
            if not parent or parent.get_root() != self.window:
                return
            scroller = self.side.get_last_child()
            y = scroller.get_vadjustment().get_value()
            hit = self.window.get_focus()
            if not hit or not hit.is_ancestor(parent):
                hit = None
            live = not isinstance(parent.get_parent(), Gtk.Viewport)
            # Retain the actual results so Back does not replay every query page.
            if self.go(b, c, v):
                self.return_search = (len(self.trail), self.ed, scroller, hit, y, live)

        marker = body.get_first_child()

        def append_batch():
            if body.get_first_child() != marker:
                return False
            if body.get_root() != self.window:
                saved = getattr(self, "return_search", None)
                if not saved or not body.is_ancestor(saved[2]):
                    return False
            for b, c, v, text in hits[:6]:
                self.tile(
                    body,
                    f"{b} {c}:{v}  ·  {edition}",
                    text,
                    lambda b=b, c=c, v=v: read(b, c, v),
                )
            del hits[:6]
            if hits:
                return True
            if more:

                def expand():
                    parent = owner()
                    if (
                        parent
                        and parent.get_root() == self.window
                        and self.ed == edition
                    ):
                        parent.remove(parent.get_last_child())
                        self.results(q, parent, offset + 24)

                body.append(button("Show more matches", expand, style="accent"))
            return False

        if append_batch():
            if isinstance(body.get_parent(), Gtk.Viewport) or offset:
                while append_batch():
                    pass
            else:
                GLib.timeout_add(48, append_batch)

    def find(self, q):
        q = q.strip()
        dest = self.bible.passage(self.ed, q)
        if dest and self.go(*dest[:3], end=dest[3]):
            return
        self.results(q, self.panel("Results"))

    def toggle_red(self):
        self.save("red", not self.get("red", False))
        self.go(*self.place, end=self.end, anchor=self.anchor())

    def toggle_echoes(self):
        self.save("echoes", not self.get("echoes", True))
        if self.mode == 1:
            self.go(*self.place, end=self.end, anchor=self.anchor())

    def versions(self, blind=False):
        from guides import recommendations

        recommendations(self, blind)

    def parallel(self, ed):
        if ed == self.ed:
            ed = ""
        self.save("parallel", ed)
        self.go(*self.place, end=self.end, anchor=self.anchor())

    def comparison(self):
        body = self.panel("Read in parallel")
        body.append(
            label("Matched by verse number. Wording and numbering may differ.", "small")
        )
        body.append(
            button("Single translation", lambda: self.parallel(""), style="tile")
        )
        for ed in self.bible.editions:
            if ed != self.ed:
                body.append(
                    button(
                        NAMES.get(ed, ed), lambda ed=ed: self.parallel(ed), style="tile"
                    )
                )

    def study(self):
        if self.close_panel():
            return
        b, c, v = self.place
        ref = self.ref()
        mark = self.lib.lookup(ref)
        body = self.panel(f"{b} {c}:{v}" + (f"–{self.end}" if self.end > v else ""))
        body.append(label(self.citation().rsplit("\n—", 1)[0]))
        shortcuts = box(False, 4)
        shortcuts.set_homogeneous(True)
        body.append(shortcuts)

        def jump(target):
            widget = target()
            scroller = self.side.get_last_child()
            if not widget or not widget.get_mapped():
                return
            widget.grab_focus()
            ok, bounds = widget.compute_bounds(scroller.get_child().get_child())
            if ok:
                scroller.get_vadjustment().set_value(max(0, bounds.get_y() - 8))

        study_start = label("STUDY THIS PASSAGE", "eyebrow", True)
        study_start.set_focusable(True)
        shortcuts.append(
            button(
                "Study",
                lambda target=study_start.weak_ref(): jump(target),
                style="tile",
            )
        )
        actions = box(False)
        body.append(actions)
        actions.append(
            button(
                "Copy with reference",
                lambda: self.window.get_clipboard().set(self.citation()),
                style="tile",
            )
        )
        if self.end < max(self.lines):

            def extend():
                self.end = min(k for k in self.lines if k > self.end)
                if self.end in self.rows:
                    self.decorate(self.end)
                if self.active_tab == 4:
                    self.studio(4)
                else:
                    self.study()

            actions.append(button("+ Verse", extend, style="tile"))
        chips = box(False, 3)
        body.append(chips)

        def mark_page(name):
            if self.active_tab == 4:
                self.highlight(name)
            elif not self.close_panel():
                self.highlight(name)

        for name in COLORS:
            chips.append(
                button(name, lambda name=name: mark_page(name), style="chip" + name)
            )
        body.append(button("Clear highlight", lambda: self.highlight("")))

        def toggle():
            self.lib.mark(ref, bookmark=not mark["bookmark"])
            self.decorate(v)
            if self.active_tab == 4:
                self.studio(4)
            else:
                self.study()

        saved = box(False)
        body.append(saved)
        saved.append(
            button(
                "Remove bookmark" if mark["bookmark"] else "Bookmark verse",
                toggle,
                style="tile",
            )
        )
        saved.append(button("Collections", lambda: self.shelves(True), style="tile"))
        body.append(label(f"REFLECTION // {c}:{v}  ·  autosaves · #tags", "hud"))
        edit = self.editor = Gtk.TextView(
            wrap_mode=Gtk.WrapMode.WORD_CHAR,
            height_request=92,
            top_margin=10,
            left_margin=10,
            right_margin=10,
            bottom_margin=10,
        )
        self.notice = label(
            "Not saved. Your note is still here. Check storage or copy the text, then choose Done to retry.",
            "accent",
        )
        self.notice.set_visible(False)
        self.side.insert_child_after(self.notice, self.side.get_first_child())
        describe(edit, f"Reflection on {b} {c}:{v}, {self.ed}. Saves automatically.")
        buf = edit.get_buffer()
        buf.set_text(mark["note"])
        buf.set_modified(False)
        body.append(edit)
        self.draft = (ref, buf)
        buf.connect("changed", self.draft_changed)
        shortcuts.prepend(
            button("Note", lambda target=edit.weak_ref(): jump(target), style="tile")
        )
        body.append(button("Done", self.close_panel, style="accent"))
        import delights

        play = box(False)
        play.append(button("Export Card", lambda: delights.export(self)))
        play.append(button("Selah Pause", lambda: delights.practice(self)))
        body.append(play)
        if self.active_tab == 4:
            # The editor comes first in Notes. Tools already live on the tab strip.
            body.remove(shortcuts)
            body.reorder_child_after(edit, None)
            reflection = saved.get_next_sibling()
            body.reorder_child_after(reflection, None)
            body.reorder_child_after(saved, edit)
        else:
            body.append(study_start)
            self.tile(
                body,
                "Original words",
                "Explore the language and meaning of each word.",
                lambda: self.studio(0),
            )
            self.tile(
                body,
                "Places & journeys",
                "Follow the passage on an offline map.",
                lambda: self.studio(2),
            )
            self.tile(
                body,
                "Dictionary & commentary",
                "Look up a name or read historical commentary.",
                lambda: self.studio(3),
            )
            self.tile(
                body,
                "Read side by side",
                "Follow this chapter in two translations.",
                self.comparison,
            )

        def compare(widget, _):
            if not widget.get_expanded() or widget.get_child():
                return
            panel = box(gap=7)
            widget.set_child(panel)
            panel.append(label(f"{b} {c}:{v} · Changes from {self.ed}", "hud"))
            for ed in self.bible.editions:
                if ed == self.ed:
                    continue
                panel.append(label(ed, "accent"))
                import lens

                value = dict(self.bible.chapter(ed, b, c)).get(v)
                panel.append(
                    lens.comparison(self, value)
                    if value
                    else label("Not numbered here")
                )

        versions = disclosure(
            "Translation Prism" if self.active_tab == 4 else "Compare translations"
        )
        versions.connect("notify::expanded", compare)
        body.append(versions)
        if self.active_tab == 4:
            body.reorder_child_after(versions, saved)
            versions.set_expanded(True)
            body.append(button("Parallel reading", self.comparison, style="compact"))
            return
        try:
            import study
        except ImportError:
            return
        import sqlite3

        try:
            original = study.original(b, c, v)
            refs = study.references(b, c, v)
        except sqlite3.Error:
            body.append(
                label("Study index unavailable. Your notes are still available.")
            )
            return
        if original:
            source, _, text = original.partition("\n")
            rtl = source.startswith("WLC")
            body.append(label("ORIGINAL LANGUAGE", "eyebrow"))
            body.append(label(source, "small"))
            script = label(text, "source-text")
            script.set_direction(
                Gtk.TextDirection.RTL if rtl else Gtk.TextDirection.LTR
            )
            # GTK mirrors logical start in RTL; forcing xalign=1 leaves a ragged right edge.
            script.set_xalign(0)
            script.set_selectable(True)
            body.append(script)
        if refs:
            related = label("RELATED PASSAGES", "eyebrow")
            related.set_focusable(True)
            self.tile(
                body,
                "Related Scripture",
                "See where else this passage connects.",
                lambda target=related.weak_ref(): jump(target),
            )
            body.reorder_child_after(body.get_last_child(), versions.get_prev_sibling())
            body.append(related)

            def preview(parent, q):
                book, chapter, start, end = self.bible.passage(self.ed, q)
                text = " ".join(
                    t
                    for n, t in self.bible.chapter(self.ed, book, chapter)
                    if start <= n <= end
                )
                self.tile(
                    parent,
                    q,
                    text[:170] + ("…" if len(text) > 170 else ""),
                    lambda: self.find(q),
                )

            def expand(widget, _, ref2):
                if not widget.get_expanded() or widget.get_child():
                    return
                panel = box(gap=5)
                widget.set_child(panel)
                spans = study.sections(self.bible, self.ed, ref2)
                if not spans:
                    panel.append(label("Range not available in " + self.ed, "small"))
                for part in spans:
                    preview(panel, part)

            for ref2 in refs[:18]:
                if ref2.count(":") > 1:
                    link = disclosure(ref2)
                    link.connect("notify::expanded", expand, ref2)
                    body.append(link)
                elif self.bible.passage(self.ed, ref2):
                    preview(body, ref2)
                else:
                    body.append(label(ref2 + " · Not available in " + self.ed, "small"))

    def jump_ref(self, r):
        ed, b, c, v = r.split("|")
        if self.close_panel():
            return
        old = self.ed
        if ed in self.bible.editions:
            self.ed = ed
            if self.go(b, int(c), int(v)):
                return
        self.ed = old
        self.panel("Unavailable").append(
            label("This edition or verse is not installed.")
        )

    def snapshot(self):
        folder = self.lib.path.parent / "backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        name = folder / (
            time.strftime("%Y-%m-%d %H-%M-%S")
            + f"-{time.time_ns() % 1000000000:09}.sqlite3"
        )
        self.lib.backup(name)
        return name

    def recover(self, path):
        import sqlite3

        if self.close_panel():
            return
        try:
            self.snapshot()
            self.lib.restore(path)
        except (ValueError, OSError, sqlite3.Error):
            self.panel("Restore failed").append(
                label("Check the backup and free space. Your current library was kept.")
            )
            return
        self.trail = []
        self.return_search = None
        self.apply_style()
        self.ed = self.get("edition", "BSB")
        if self.ed not in self.bible.editions:
            self.ed = "BSB"
        self.reopen()

    def snapshots(self):
        import sqlite3

        body = self.panel("Backups")
        folder = self.lib.path.parent / "backups"
        body.append(
            label(
                "Stored only on this computer. A new safety copy is made before every restore."
            )
        )

        def create():
            try:
                self.snapshot()
                self.snapshots()
            except (OSError, sqlite3.Error):
                body.prepend(
                    label("Could not save. Check storage space and permissions.")
                )

        body.append(button("Save a backup now", create, style="tile"))

        def confirm(path):
            p = self.panel("Restore library?")
            p.append(
                label(
                    "Replace notes, bookmarks and preferences with the copy from "
                    + path.stem[:19]
                    + "?"
                )
            )
            p.append(button("Cancel", self.snapshots, style="tile"))
            p.append(button("Make safety copy and restore", lambda: self.recover(path)))

        for f in sorted(folder.glob("*.sqlite3"), reverse=True):
            if not f.is_symlink():
                body.append(
                    button(f.stem[:19], lambda path=f: confirm(path), style="tile")
                )

    def shelves(self, editing=False, selected=None):
        import sqlite3

        if self.close_panel():
            return
        body = self.panel(selected or "Collections")
        groups = self.lib.collections()
        ref = self.ref()
        if selected:
            body.append(button("← All collections", self.shelves, style="accent"))
            import delights

            if groups.get(selected):
                body.append(
                    button(
                        "Practice collection",
                        lambda: delights.practice(self, groups[selected]),
                    )
                )
            for key in groups.get(selected, []):
                ed, b, c, v = key.split("|")
                note = self.lib.lookup(key)["note"]
                self.tile(
                    body,
                    f"{b} {c}:{v}  ·  {ed}",
                    note[:140],
                    lambda key=key: self.jump_ref(key),
                )
            return

        def change(name, add):
            try:
                self.lib.collect(ref, name, add)
            except ValueError:
                warning.set_text("Use a name with 1–60 printable characters.")
                return
            except (OSError, sqlite3.Error):
                warning.set_text("Could not save. Check storage and retry.")
                return
            self.decorate(self.place[2])
            self.shelves(True)

        if editing:
            b, c, v = self.place
            body.append(label(f"{b} {c}:{v}  ·  {self.ed}", "accent"))
            body.append(
                label(
                    "Choose one or more collections. Adding a verse also bookmarks it.",
                    "small",
                )
            )
            field = Gtk.Entry(placeholder_text="New collection name", max_length=60)
            describe(field, "New collection name")
            body.append(field)
            field.connect("activate", lambda *_: change(field.get_text(), True))
            body.append(
                button(
                    "Create and add",
                    lambda: change(field.get_text(), True),
                    style="tile",
                )
            )
            warning = label("", "accent")
            body.append(warning)
        elif not groups:
            body.append(label("Select a verse and choose Collections to save it here."))
        for name, items in sorted(groups.items(), key=lambda pair: pair[0].casefold()):
            if editing:
                add = ref not in items
                body.append(
                    button(
                        ("Add to " if add else "Remove from ") + name,
                        lambda n=name, a=add: change(n, a),
                        style="tile",
                    )
                )
            else:
                self.tile(
                    body,
                    name,
                    str(len(items)) + " saved",
                    lambda n=name: self.shelves(False, n),
                )
        body.append(
            button(
                "Back to verse" if editing else "My library",
                self.study if editing else self.library,
                style="accent",
            )
        )

    def library(self):
        import delights

        body = self.panel("My library")
        body.append(
            button("My Bible Map", lambda: delights.constellation(self), style="accent")
        )
        books = [item["ref"] for item in self.lib.entries() if item["bookmark"]]
        if books:
            body.append(
                button("Practice bookmarks", lambda: delights.practice(self, books))
            )
        body.append(button("Collections", self.shelves, style="tile"))
        body.append(button("Back up or restore", self.snapshots, style="accent"))

        def export():
            import sqlite3, tempfile

            folder = Path.home() / "Documents" / "Selah"
            try:
                folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                stamp = Path(time.strftime("Selah-%Y%m%d-%H%M%S.md")).stem
                with tempfile.TemporaryDirectory(dir=folder) as scratch:
                    ready = Path(scratch) / "library.md"
                    self.lib.export(ready)
                    # Publish the complete file only if the name is still free.
                    for n in range(1000):
                        name = folder / (stamp + ("" if not n else f"-{n + 1}") + ".md")
                        try:
                            name.hardlink_to(ready)
                            break
                        except FileExistsError:
                            continue
                    else:
                        raise FileExistsError
            except (OSError, ValueError, sqlite3.Error):
                body.prepend(
                    label(
                        "Could not export. Check free space and permissions in Documents. Your library is unchanged.",
                        "small",
                    )
                )
                return
            body.prepend(label("Saved to " + str(name), "small"))

        from guides import plans

        actions = box(False)
        body.append(actions)
        actions.append(button("Reading plans", lambda: plans(self), style="tile"))
        actions.append(button("Parallel reading", self.comparison, style="tile"))
        body.append(button("Export Markdown", export, style="accent"))
        hint = "Search notes, references, #tags and colors"
        query = Gtk.Entry(placeholder_text="Search notes or #tags", tooltip_text=hint)
        describe(query, hint)
        body.append(query)
        matches = box()
        body.append(matches)
        entries = self.lib.entries()

        def refresh(*_):
            while matches.get_first_child():
                matches.remove(matches.get_first_child())
            term = query.get_text().casefold().strip()
            for item in entries:
                r = item["ref"]
                text = " ".join(
                    [
                        r.replace("|", " "),
                        item["note"],
                        item["color"],
                        "bookmark" if item["bookmark"] else "",
                    ]
                )
                if term in text.casefold():
                    self.tile(
                        matches,
                        r.replace("|", "  "),
                        item["note"] or item["color"] or "Bookmark",
                        lambda r=r: self.jump_ref(r),
                    )
            if not matches.get_first_child():
                matches.append(
                    label("No matches yet. Select a verse to save it here.", "small")
                )

        query.connect("changed", refresh)
        refresh()
        body.append(label("RECENT", "eyebrow"))
        for r in self.get("history", []):
            body.append(button(r.replace("|", "  "), lambda r=r: self.jump_ref(r)))

    def configure(self, section=None):
        body = self.panel(section or "Settings")
        body.add_css_class("settings")
        if not section:
            for title, detail in [
                ("Opening & motion", "Choose an opening and page turn"),
                ("Reading comfort", "Paper, typeface, size and spacing"),
                ("Scripture layout", "Verse numbers, headings and red letters"),
                ("Keyboard", "Shortcuts and navigation"),
            ]:
                self.tile(
                    body, title, detail, lambda title=title: self.configure(title)
                )
            return
        body.append(button("← Back to Settings", self.configure, style="accent"))

        def change(key, value):
            if key == "scene":
                self.save(key, value)
                preview.set_visible_child_name(value)
                self.banner.set_visible(
                    value not in ("Plain", "Off") and not self.focused
                )
                reading.banner(self, value)
                for ref in choices:
                    item = ref()
                    item.get_child().set_text(
                        ("✓ " if item.option == value else "") + item.option
                    )
                return
            anchor = self.anchor()
            y = self.side.get_last_child().get_vadjustment().get_value()
            self.save(key, value)
            self.apply_style()
            self.go(*self.place, end=self.end, anchor=anchor)
            self.configure(section)
            drawer = self.side.get_last_child()

            def resume(*_):
                if drawer.get_height() == 0:
                    return drawer.get_mapped()
                drawer.get_vadjustment().set_value(y)
                return False

            drawer.add_tick_callback(resume)

        def options(title, key, values, default):
            heading = label(title, "eyebrow")
            heading.add_css_class("settings-head")
            body.append(heading)
            flow = Gtk.FlowBox(
                selection_mode=Gtk.SelectionMode.NONE,
                min_children_per_line=1,
                max_children_per_line=3,
            )
            for value in values:
                name = ("On" if value else "Off") if type(value) == bool else str(value)
                flow.append(
                    button(
                        ("✓ " if self.get(key, default) == value else "") + name,
                        lambda value=value: change(key, value),
                        style="tile",
                    )
                )
            body.append(flow)

        if section == "Opening & motion":
            from art import opening

            preview = Gtk.Stack(
                transition_type=Gtk.StackTransitionType.CROSSFADE,
                transition_duration=260 if self.motion else 0,
            )
            body.append(preview)
            choices = []
            active = self.get("scene", "Promise")
            for name in (
                "Promise",
                "Dawn",
                "Moonrise",
                "Promise · Night",
                "Plain",
                "Off",
            ):
                if name == "Off":
                    sample = label("Straight to Scripture", "title", True)
                else:
                    sample = Gtk.DrawingArea(content_height=155)
                    sample.set_draw_func(
                        lambda _, c, w, h, k=name: opening(c, w, h, self.palette, 1, k)
                    )
                preview.add_named(sample, name)
                if len(choices) % 2 == 0:
                    pair = box(False)
                    pair.set_homogeneous(True)
                    body.append(pair)
                item = button(
                    ("✓ " if name == active else "") + name,
                    lambda k=name: change("scene", k),
                    style="tile",
                )
                item.option = name
                pair.append(item)
                choices.append(item.weak_ref())
            preview.set_visible_child_name(active)
            body.append(
                button(
                    "Replay opening",
                    lambda: self.go(
                        *self.place, opening=True, end=self.end, anchor=self.anchor()
                    ),
                    style="accent",
                )
            )
            options("MOTION", "motion", [True, False], True)
            options("PAGE TURN", "turn", ["Glide", "Fade", "Instant"], "Glide")
            return
        if section == "Reading comfort":
            options(
                "LAYOUT", "layout", ["Reader Flow", "Verse by verse"], "Reader Flow"
            )
            options(
                "READING SCROLL",
                "reading_scroll",
                ["Centered", "Keep in view"],
                "Centered",
            )
            body.append(
                label(
                    "Centered holds the verse on the reading line. Keep in view scrolls only near the edges.",
                    "small",
                )
            )
            body.append(label("Parallel editions always use verse rows.", "small"))
            options("PAPER", "theme", list(palettes) + ["Omarchy"], default_theme())
            options(
                "TYPEFACE",
                "font",
                ["Noto Serif", "Liberation Serif", "Adwaita Sans"],
                "Noto Serif",
            )
            options("SIZE", "size", [16, 18, 21, 24, 28, 34], 21)
            options("LINE SPACING", "spacing", [1.35, 1.62, 1.9], 1.62)
            options("WIDTH", "width", [560, 720, 890], 720)
            return
        if section == "Scripture layout":
            options("VERSE NUMBERS", "numbers", [True, False], True)
            options("SECTION TITLES", "headings", [True, False], True)
            options("RED LETTERS", "red", [True, False], False)
            body.append(
                label(
                    "WEB and KJV only. Where the edition marks Jesus’ words and the text matches, Selah uses red ink. Other text stays unchanged.",
                    "small",
                )
            )
            return
        body.append(
            button("Return to previous passage  ·  Alt + ←", self.back, style="tile")
        )
        body.append(
            label(
                "/  Find     ← / →  Chapters     F  Focus\nS  Study     B  Bookmark     T  Translation\nEsc  Return     F11  Full screen",
                "small",
            )
        )

    def reflow(self, width):
        width = self.window.get_width() or width
        hardware.adapt(self, width)
        narrow = width < 820
        for duo in self.twins.values():
            duo.set_orientation(V if narrow else Gtk.Orientation.HORIZONTAL)
            duo.set_homogeneous(not narrow)
        if self.side.get_visible():
            GLib.idle_add(self.layout_studio)
        if hasattr(self, "cursor"):
            self.cursor.queue_draw()

    def focus(self):
        if self.close_panel():
            return
        current = self.window.get_focus()
        reading = current and current.is_ancestor(self.page)
        if not self.focused:
            self.focus_origin = None if reading else current
        self.focused = not self.focused
        self.lens = False
        self.exit_focus.set_visible(self.focused)
        self.exit_focus.set_opacity(0)
        self.colophon.set_visible(not self.focused)
        if self.complete_card:
            self.complete_card.set_visible(not self.focused)
        self.progress.set_visible(not self.focused)
        self.cursor.set_visible(not self.focused)
        reveal(self, self.page)
        hardware.dissolve(self)
        self.banner.set_visible(
            not self.focused and self.get("scene", "Promise") not in ("Plain", "Off")
        )
        if not reading:
            target = (
                self.exit_focus if self.focused else self.focus_origin or self.location
            )
            target.grab_focus()
        if not self.focused:
            self.focus_origin = None

    def shortcuts(self):
        if self.side.has_css_class("shortcuts") and self.side.get_visible():
            self.close_panel()
            return
        body = self.panel("Shortcuts")
        self.side.add_css_class("shortcuts")
        for title, help in [
            (
                "Reading",
                "↓ / ↑ or J / K   Next / previous verse\nSpace / Shift+Space   Page   ·   + / −   Type size\nF   Focus   ·   B   Bookmark",
            ),
            (
                "Navigation",
                "G or Ctrl+P   Contents   ·   /   Search\n← / → or H / L   Previous / next chapter\nAlt+←   Back   ·   T   Editions",
            ),
            (
                "Study",
                "S   Study Rack   ·   W   Words   ·   C   Links\nM   Atlas   ·   D   Reference   ·   N   Notes\nInside rack: W / L / M / R / N   or   Ctrl+1–5",
            ),
            (
                "Explore",
                "1   TEXT   ·   2   PLOT   ·   3   HARP   ·   4   SKY\nO   Ambient Promise\n/ or Ctrl+K   Search or run a command\nV   Reading layout   ·   X   Word lens",
            ),
            (
                "Window",
                "?   This guide   ·   Esc   Close   ·   F11   Full screen   ·   Ctrl+Q   Quit",
            ),
        ]:
            body.append(label(title.upper(), "eyebrow"))
            body.append(label(help, "hud"))

    def step(self, d):
        if not self.flush_note():
            return
        self.dismiss_pop()
        b, c, v = self.place
        order = list(self.lines)
        idx = order.index(v) + d
        if not 0 <= idx < len(order):
            return self.turn(d, last_verse=d < 0)
        n = order[idx]
        tab = getattr(self, "active_tab", None)
        if n not in self.rows:
            self.go(b, c, n)
        else:
            last = self.end
            self.place = (b, c, n)
            self.end = n
            self.save("place", list(self.place))
            for k in self.rows:
                if v <= k <= last or k == n:
                    self.decorate(k)
            self.scroll_to_verse(n)
        reading.cursor(self, v)
        self.badge()
        if tab is not None:
            self.studio(tab)

    def scroll_to_verse(self, n):
        """Place verse n on the optical line, or nudge it only when it leaves the band."""
        row = self.rows.get(n)
        page = self.page
        if row is None or page is None or not row.get_height():
            return
        ok, rect = row.compute_bounds(page)
        if not ok:
            return
        a = page.get_vadjustment()
        top = rect.get_y()
        extent = rect.get_height()
        if self.flowing and n in getattr(row, "spans", {}):
            offset, extent = reading.verse_band(row, n)
            top += offset
        height = a.get_page_size()
        if height <= 1:
            return
        abs_top = a.get_value() + top
        if self.get("reading_scroll", "Centered") == "Keep in view":
            if top < height * 0.20:
                goal = abs_top - height * 0.20
            elif top + extent > height * 0.75:
                goal = (
                    abs_top - height * 0.20
                    if extent > height * 0.55
                    else abs_top + extent - height * 0.75
                )
            else:
                return
        elif extent > height * 0.45:
            goal = abs_top - height * 0.22
        else:
            goal = abs_top + extent / 2 - height * 0.40
        if abs(goal - a.get_value()) >= 0.5:
            self.glide(goal, follow_verse=True)

    def nearest_verse(self, scroll_y):
        """Verse whose midpoint sits closest to the optical line at scroll_y."""
        page = self.page
        if page is None or not self.rows:
            return self.place[2]
        a = page.get_vadjustment()
        optical = a.get_page_size() * 0.40
        best, best_d = self.place[2], None
        for n, row in self.rows.items():
            if not row.get_height():
                continue
            ok, rect = row.compute_bounds(page)
            if not ok:
                continue
            top = a.get_value() + rect.get_y()
            extent = rect.get_height()
            if self.flowing and n in getattr(row, "spans", {}):
                offset, extent = reading.verse_band(row, n)
                top += offset
            dist = abs(top + extent / 2 - scroll_y - optical)
            if best_d is None or dist < best_d:
                best, best_d = n, dist
        return best

    def adopt_verse(self, n):
        """Select n without scrolling. Page scrolls call this for the optical line."""
        if n not in self.lines or (n == self.place[2] and self.end == n):
            return
        b, c, v = self.place
        tab = getattr(self, "active_tab", None)
        last = self.end
        self.place = (b, c, n)
        self.end = n
        self.save("place", list(self.place))
        for k in self.rows:
            if v <= k <= last or k == n:
                self.decorate(k)
        reading.cursor(self, v)
        self.badge()
        if tab is not None:
            self.studio(tab)

    def _place_scroll(self, adjustment, y):
        if self.scroll_follow:
            reading.align(self, adjustment, y)
        else:
            upper = max(0, adjustment.get_upper() - adjustment.get_page_size())
            adjustment.set_value(min(max(0, y), upper))

    def glide(self, goal, *, follow_verse=False):
        """Retarget one spring. Rapid taps update the goal; they do not restart."""
        if not self.page:
            return
        a = self.page.get_vadjustment()
        upper = max(0, a.get_upper() - a.get_page_size())
        self.scroll_goal = min(max(0, goal), upper)
        self.scroll_follow = follow_verse
        if not self.motion:
            self._place_scroll(a, self.scroll_goal)
            return
        if getattr(self, "scroll_tick", None) is not None:
            return
        self.scroll_clock = None
        page = self.page

        def advance(widget, clock):
            if widget is not self.page:
                return False
            adjust = widget.get_vadjustment()
            now = clock.get_frame_time()
            prev = self.scroll_clock or now
            self.scroll_clock = now
            dt = (now - prev) / 1_000_000
            if dt <= 0 or dt > 0.05:
                dt = 1 / 60
            limit = max(0, adjust.get_upper() - adjust.get_page_size())
            self.scroll_goal = min(max(0, self.scroll_goal), limit)
            y = adjust.get_value()
            if not self.motion or abs(self.scroll_goal - y) < 0.5:
                self._place_scroll(adjust, self.scroll_goal)
                self.scroll_tick = None
                return False
            y += (self.scroll_goal - y) * (1 - math.exp(-dt * 14))
            self._place_scroll(adjust, y)
            return True

        self.scroll_tick = page.add_tick_callback(advance)

    def key(self, ctl, keyval, code, state):
        key = Gdk.keyval_name(keyval) or ""
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if self.omni and key == "Escape":
            self.close_omni()
            return True
        if not isinstance(self.window.get_focus(), (Gtk.Entry, Gtk.Text, Gtk.TextView)):
            if key.lower() == "o" and not ctrl:
                self.ambient()
                return True
            if self.active_tab == 0 and key.lower() == "p" and not ctrl:
                code = getattr(self, "word_code", "")
                if code:
                    import roots

                    self.close_panel()
                    self.switch(4, projection=roots.projection(code), projection_code=code)
                    return True
            if getattr(self, "projection", None) is not None and key == "Escape":
                self.switch(4)
                return True
            if (
                self.mode == 1
                and not ctrl
                and key in ("bracketleft", "bracketright")
                and getattr(self, "thread", None)
            ):
                self.thread_step(1 if key == "bracketright" else -1)
                return True
            if key in ("1", "2", "3", "4") and not ctrl:
                self.switch(int(key))
                return True
            if key == "slash" or ctrl and key.lower() == "k":
                self.palette_search()
                return True
            if self.mode != 1 and key == "Escape":
                self.switch(1)
                return True
            if self.mode != 1 and key.lower() in ("f", "s", "w", "m", "d", "n", "c"):
                self.switch(1)
        if ctrl and key.lower() == "q":
            self.window.close()
            return True
        if self.active_tab is not None and (
            (
                key == "BackSpace"
                and not isinstance(
                    self.window.get_focus(), (Gtk.Text, Gtk.Entry, Gtk.TextView)
                )
            )
            or (key == "Left" and state & Gdk.ModifierType.ALT_MASK)
        ):
            self.studio_back()
            return True
        if key == "Left" and state & Gdk.ModifierType.ALT_MASK:
            self.back()
            return True
        if (
            (self.active_tab == 2 or self.mode == 2)
            and key in ("plus", "minus", "equal", "KP_Add", "KP_Subtract")
            and not ctrl
            and not isinstance(self.window.get_focus(), (Gtk.Text, Gtk.Entry))
            and getattr(self, "map_view", None)
        ):
            self.map_view.change(0.75 if key in ("minus", "KP_Subtract") else 4 / 3)
            return True
        if key == "Escape":
            if self.pop:
                self.dismiss_pop()
            elif self.side.get_visible():
                self.close_panel()
            elif self.focused:
                self.focus()
            elif self.full:
                self.full = False
                self.window.unfullscreen()
            return True
        if isinstance(self.window.get_focus(), (Gtk.Text, Gtk.Entry, Gtk.TextView)):
            return False
        if not ctrl and key.lower() == "x":
            self.toggle_lens()
            return True
        if not ctrl and key.lower() == "w" and getattr(self.pop, "deep", None):
            self.pop.deep()
            return True
        if self.active_tab is not None and not ctrl and key.lower() in tuple("wlmrn"):
            self.studio("wlmrn".index(key.lower()))
            return True
        if key == "F11":
            self.full = not self.full
            (self.window.fullscreen if self.full else self.window.unfullscreen)()
            return True
        if key in ("plus", "minus", "equal", "KP_Add", "KP_Subtract"):
            sizes = [16, 18, 21, 24, 28, 34]
            i = sizes.index(self.get("size", 21))
            self.save(
                "size",
                sizes[
                    max(0, min(5, i + (-1 if key in ("minus", "KP_Subtract") else 1)))
                ],
            )
            self.apply_style()
            return True
        if self.page and (key == "space" or ctrl and key.lower() in ("d", "u")):
            a = self.page.get_vadjustment()
            up = key.lower() == "u" or (
                key == "space" and state & Gdk.ModifierType.SHIFT_MASK
            )
            upper = max(0, a.get_upper() - a.get_page_size())
            goal = min(
                max(0, a.get_value() + a.get_page_size() * (-0.5 if up else 0.5)),
                upper,
            )
            if self.mode == 1 and self.rows:
                self.adopt_verse(self.nearest_verse(goal))
            self.glide(goal)
            return True
        if ctrl:
            if key in ("k", "g", "f"):
                self.search()
                return True
            if key == "p":
                self.browse()
                return True
            return False
        if key == "Q":
            self.window.close()
            return True
        if (
            key in ("Return", "KP_Enter")
            and self.flowing
            and self.window.get_focus() in self.rows.values()
        ):
            row = self.window.get_focus()
            idx = row.get_selection_bounds()[1]
            at = len(row.get_text()[:idx].encode())
            self.select(max(n for n, (start, *_) in row.spans.items() if start <= at))
            return True

        def bookmark():
            self.lib.mark(
                self.ref(), bookmark=not self.lib.lookup(self.ref())["bookmark"]
            )
            self.decorate(self.place[2])

        key = key.lower()
        if key in ("w", "c", "m", "d", "n"):
            self.studio("wcmdn".index(key))
            return True
        actions = {
            "v": lambda: reading.toggle_layout(self),
            "question": self.shortcuts,
            "g": self.browse,
            "f": self.focus,
            "s": self.toggle_studio,
            "t": self.versions,
            "slash": self.search,
            "b": bookmark,
            "h": lambda: self.turn(-1),
            "l": lambda: self.turn(1),
            "j": lambda: self.step(1),
            "k": lambda: self.step(-1),
        }
        if key in ("left", "right", "up", "down"):
            return self.reading_arrow(ctl, keyval, code, state)
        if key in actions:
            actions[key]()
            return True
        return False


if __name__ == "__main__":
    sys.exit(cli.launch(Gtk, Gio))
