"""Verse tools share one surface, selection and navigation history."""

import sqlite3
from ui import Gtk, Gdk, GLib, box, button, label, describe, COLORS
from engine import BOOKS, CODES
from art import spectrum

TABS = ("Words", "Links", "Atlas", "Ref", "Notes")
GENRES = (
    ("Law", 5),
    ("History", 12),
    ("Wisdom & poetry", 5),
    ("Major prophets", 5),
    ("Minor prophets", 12),
    ("Gospels", 4),
    ("Acts", 1),
    ("Pauline letters", 13),
    ("General letters", 8),
    ("Revelation", 1),
)


def short(book):
    return "JHN" if book == "John" else CODES[BOOKS.index(book)]


def animate(reader, widget, ms, apply):
    if not reader.motion:
        apply(1)
        return
    start = None

    def tick(_, clock):
        nonlocal start
        start = start or clock.get_frame_time()
        t = (
            min(1, (clock.get_frame_time() - start) / (ms * 1000))
            if reader.motion
            else 1
        )
        apply(t)
        return t < 1

    from motion import on_frames

    apply(0)
    on_frames(widget, tick)


def reveal(reader, widget):
    animate(reader, widget, 150, lambda t: widget.set_opacity(1 - 0.54 * (1 - t) ** 3))


def clear(widget):
    while widget.get_first_child():
        widget.remove(widget.get_first_child())


def flow(count=5):
    return Gtk.FlowBox(
        selection_mode=Gtk.SelectionMode.NONE,
        min_children_per_line=1,
        max_children_per_line=count,
        homogeneous=True,
    )


class Studio:
    active_tab = None
    building = None
    docked = False
    pop = None
    wide_tool = False

    lens = False

    def toggle_lens(self):
        import lens

        lens.toggle(self)

    mode = 1
    building_canvas = False
    omni = None

    def palette_search(self):
        import omnibar

        omnibar.show(self)

    def switch(self, index, **options):
        import cartography, links_viz, delights
        from motion import spring

        if self.omni:
            self.close_omni()
        if self.close_panel():
            return
        if self.focused and index != 1:
            self.focus()
        if index != 4 and getattr(self, "projection", None) is not None:
            self.projection = None
            self.projection_code = ""
        self.mode = index
        clear(self.canvas)
        self.canvas.set_visible(index != 1)
        self.split.set_visible(index == 1)
        import hardware

        hardware.adapt(self, self.window.get_width())
        for i, btn in enumerate(self.modes, 1):
            (btn.add_css_class if index == i else btn.remove_css_class)("current")
        if index == 1:
            (self.exit_focus if self.focused else self.location).grab_focus()
            return
        self.building_canvas = True
        try:
            if index == 2:
                cartography.show(self, large=True, **options)
            elif index == 3:
                links_viz.show(self, True, **options)
            else:
                self.projection = options.get("projection")
                self.projection_code = options.get("projection_code", "")
                delights.constellation(self, **options)
        finally:
            self.building_canvas = False
        spring(self, self.canvas, lambda t: self.canvas.set_opacity(0.72 + 0.28 * t))

    def mount(self, main, overlay):
        self.canvas = box(gap=0)
        self.canvas.set_vexpand(True)
        self.canvas.set_visible(False)
        main.append(self.canvas)
        self.split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True)
        main.append(self.split)
        self.split.set_start_child(overlay)
        self.split.set_shrink_start_child(False)
        self.split.set_shrink_end_child(False)
        self.split.set_resize_end_child(False)
        self.dock_width = 416
        self.crumbs = []

    def layout_studio(self):
        width = self.window.get_width() or 620
        dock = self.active_tab is not None and width >= 960 and not self.wide_tool
        if dock != self.docked:
            current = self.window.get_focus()
            if current and current.is_ancestor(self.side):
                self.window.set_focus(None)
            self.docked = dock
            if dock:
                self.drawer.set_reveal_child(False)
                self.drawer.set_child(None)
                self.side.set_halign(Gtk.Align.FILL)
                self.split.set_end_child(self.side)
                self.split.set_position(max(440, width - self.dock_width))
            else:
                if self.side.get_width() > 0:
                    self.dock_width = max(356, self.side.get_width() + 36)
                self.split.set_end_child(None)
                self.side.set_halign(Gtk.Align.END)
                self.drawer.set_child(self.side)
        self.side.set_size_request(
            350
            if dock
            else width
            if self.wide_tool
            else min(374, max(240, width - 40)),
            -1,
        )
        if self.side.get_visible():
            self.shield.set_visible(not dock)
            self.drawer.set_reveal_child(not dock)
        return False

    def toggle_studio(self):
        if self.active_tab is not None:
            self.close_panel()
        else:
            self.studio(getattr(self, "last_tab", 0))

    def studio(self, index, detail=None, back=False, wide=False):
        if not self.flush_note():
            return
        if not back:
            self.crumbs = []
            self.current_detail = detail
        self.building = index
        self.last_tab = index
        self.wide_tool = wide
        import words, atlas, reference, links_viz

        try:
            (
                detail
                or (
                    lambda: words.show(self),
                    lambda: links_viz.show(self),
                    lambda: atlas.show(self),
                    lambda: reference.show(self),
                    self.study,
                )[index]
            )()
        except (sqlite3.Error, OSError):
            self.panel(TABS[index]).append(
                label(
                    "This study pack is unavailable. Scripture and notes remain local."
                )
            )
        finally:
            self.building = None

    def drill(self, index, detail, wide=False):
        if not self.flush_note():
            return
        self.crumbs.append(
            (
                index,
                getattr(self, "current_detail", None),
                self.wide_tool,
                self.side.get_last_child().get_vadjustment().get_value(),
            )
        )
        self.current_detail = detail
        self.studio(index, detail, True, wide)

    def studio_back(self):
        if not self.flush_note():
            return
        if not self.crumbs:
            return self.close_panel()
        index, detail, wide, y = self.crumbs.pop()
        self.current_detail = detail
        self.studio(index, detail, True, wide)
        self.side.get_last_child().add_tick_callback(
            lambda w, _: bool(w.get_vadjustment().set_value(y))
        )

    def tabs(self, bar, body):
        self.active_tab = self.building
        if self.active_tab is None:
            return
        if self.crumbs:
            bar.prepend(button("← Back", self.studio_back, style="compact"))
        titles = (
            "Berean interlinear · source order, not a word alignment to other editions. Strong’s headwords; pronunciations are reading aids, not reconstructed ancient speech.",
            "OpenBible.info · ranked cross-references, CC BY 4.0. Connections are suggestions, not claims of fulfillment.",
            "OpenBible.info · CC BY 4.0. Selected historical associations, simplified confidence. Hollow dots are disputed. Natural Earth geography. Lines show narrative sequence, not historical roads.",
            "Easton’s Bible Dictionary (1897) and Matthew Henry’s Concise Commentary. Historical views, not Scripture. KJV numbering; passages may share commentary. Chapter excerpts use KJV phrase matches when no verse-specific note is indexed.",
            "Notes are private on this device. Comparisons use verse numbers, never substituted text.",
        )
        info = Gtk.MenuButton(label="[i]", tooltip_text="Sources and context")
        describe(info, "Sources and context")
        tip = Gtk.Popover()
        copy = label(titles[self.active_tab])
        copy.set_max_width_chars(33)
        tip.set_child(copy)
        info.set_popover(tip)
        bar.insert_child_after(info, bar.get_last_child().get_prev_sibling())
        strip = self.rack = box(False, 0, "rack")
        strip.set_homogeneous(True)
        self.side.insert_child_after(strip, bar)
        for i, name in enumerate(TABS):
            key = "WLMRN"[i]
            title = "PLOT" if i == 2 else name.upper()
            tab = button(f"{key}:{title}", lambda i=i: self.studio(i), style="compact")
            tab.get_child().set_wrap(False)
            describe(tab, name)
            tab.set_tooltip_text(f"{name} · {key}")
            if i == self.active_tab:
                tab.add_css_class("current")
            strip.append(tab)
        from motion import spring
        from art import rgb

        rail = Gtk.DrawingArea(content_height=2, can_target=False)
        self.side.insert_child_after(rail, strip)
        dest = self.active_tab
        origin = getattr(self, "tab_position", dest)

        def paint(_, ctx, w, h):
            cell = w / len(TABS)
            ctx.set_source_rgb(*rgb(self.surfaces["accent"]))
            ctx.rectangle(cell * self.tab_position + 3, 0, cell - 6, h)
            ctx.fill()

        def slide(t):
            self.tab_position = origin + (dest - origin) * t
            rail.queue_draw()

        rail.set_draw_func(paint)
        if origin == dest:
            slide(1)
        else:
            spring(self, rail, slide)
        reveal(self, body)

    def dismiss_pop(self):
        if self.pop:
            pop = self.pop
            self.pop = None
            pop.popdown()
            if pop.get_parent():
                pop.unparent()

    def quick(self):
        self.dismiss_pop()
        v = self.place[2]
        row = self.rows[v]
        pop = self.pop = Gtk.Popover()
        pop.set_parent(row)
        content = box(False, 4)
        pop.set_child(content)
        content.add_css_class("quick")

        def close(p):
            if self.pop is p:
                self.pop = None
            if p.get_parent():
                # Move focus before detaching a focused child; otherwise GTK
                # tries to restore it through an already unparented popover.
                focus = self.window.get_focus()
                if focus and focus.is_ancestor(p):
                    self.location.grab_focus()
                p.unparent()

        pop.connect("closed", close)

        def action(callback):
            def run():
                self.dismiss_pop()
                callback()

            return run

        nibs = box(False, 9)
        content.append(nibs)
        for name in COLORS:
            nib = button("", action(lambda n=name: self.highlight(n)), style="nib")
            nib.add_css_class("chip" + name)
            describe(nib, name)
            nib.set_tooltip_text(name)
            nibs.append(nib)
        nibs.append(
            button("Clear", action(lambda: self.highlight("")), style="compact")
        )
        controls = box(False)
        content.append(controls)

        def bookmark():
            self.lib.mark(
                self.ref(), bookmark=not self.lib.lookup(self.ref())["bookmark"]
            )
            self.decorate(v)

        controls.append(
            button(
                "Unmark" if self.lib.lookup(self.ref())["bookmark"] else "Bookmark",
                action(bookmark),
                style="compact",
            )
        )
        controls.append(
            button(
                "Copy",
                action(lambda: self.window.get_clipboard().set(self.citation())),
                style="compact",
            )
        )

        def extend():
            self.end = min(n for n in self.lines if n > self.end)
            if self.end in self.rows:
                self.decorate(self.end)
            self.quick()

        if self.end < max(self.lines):
            controls.append(button("+ Verse", action(extend), style="compact"))
        lower = box(False)
        content.append(lower)

        def note():
            self.studio(4)
            if self.draft:
                self.editor.grab_focus()

        lower.append(button("Note", action(note), style="compact"))
        lower.append(button("Study →", action(lambda: self.studio(0)), style="accent"))
        import delights

        extra = box()
        overflow = Gtk.MenuButton(label="⋯")
        overflow.set_tooltip_text("Card and Practice")
        menu = Gtk.Popover()
        menu.set_child(extra)
        overflow.set_popover(menu)
        content.append(overflow)
        if self.window.get_width() < 600:
            content.set_orientation(Gtk.Orientation.VERTICAL)
        extra.append(
            button(
                "Export Card", action(lambda: delights.export(self)), style="compact"
            )
        )
        extra.append(
            button("Practice", action(lambda: delights.practice(self)), style="compact")
        )
        keys = Gtk.EventControllerKey()

        def shortcut(_, key, code, state):
            from ui import Gdk

            if Gdk.keyval_name(key) in ("s", "S", "w", "W"):
                self.dismiss_pop()
                self.studio(0)
                return True
            return False

        keys.connect("key-pressed", shortcut)
        pop.add_controller(keys)
        from motion import spring

        # Open above the row when it sits in the lower part of the window,
        # below it otherwise — never clipped off the bottom or hidden
        # under the top toolbar.
        ok, bounds = row.compute_bounds(self.window)
        if ok and bounds.get_y() + bounds.get_height() / 2 > self.window.get_height() * 0.6:
            pop.set_position(Gtk.PositionType.TOP)
        else:
            pop.set_position(Gtk.PositionType.BOTTOM)
        pop.popup()
        spring(self, content, lambda t: content.set_opacity(0.5 + 0.5 * t))

    def badge(self):
        import atlas, study

        b, c, v = self.place
        try:
            marked = (
                self.lib.lookup(self.ref())["note"]
                or study.references(b, c, v)
                or atlas.match(b, c, v)
            )
        except sqlite3.Error:
            marked = False
        self.study_button.set_tooltip_text(
            "Study · S · Notes or study links available" if marked else "Study · S"
        )

    def browse(self):
        if not self.flush_note():
            return
        body = self.panel("Contents")
        self.canon_tiles = {}
        self.chapter_tiles = {}
        field = self.filter = Gtk.Entry(placeholder_text="Book or passage · rom 8")
        body.append(field)
        matrix = box(gap=4)
        body.append(matrix)
        marked = {
            x["ref"].split("|")[1]
            for x in self.lib.entries()
            if x["note"] or x["bookmark"]
        }

        # Shared Contents navigation state: remembered target column for
        # consecutive Up/Down moves, current view, and the chapters
        # back button (for Up from row 0 / Down from the back button).
        nav_state = {"desired_x": None, "view": "books", "back": None}
        self._contents_back_button = None

        def _on_field(widget):
            """True when focus is the search entry or inside it (GTK4
            focuses the entry's inner Gtk.Text, not the Entry itself)."""
            while widget is not None:
                if widget is field:
                    return True
                widget = widget.get_parent()
            return False

        def _ensure_visible(tile):
            """Scroll the Contents ScrolledWindow so `tile` is in view."""
            try:
                scrolled = self.side.get_last_child()
                if not isinstance(scrolled, Gtk.ScrolledWindow):
                    return
                ok, rect = tile.compute_bounds(scrolled)
                if not ok:
                    return
                adj = scrolled.get_vadjustment()
                y, h = rect.get_y(), rect.get_height()
                page = adj.get_page_size()
                if y < adj.get_value():
                    target = max(adj.get_lower(), y)
                elif y + h > adj.get_value() + page:
                    target = min(adj.get_upper() - page, y + h - page)
                else:
                    return
                start = adj.get_value()
                try:
                    animate(self, scrolled, 150, lambda t: adj.set_value(start + (target - start) * t))
                except Exception:
                    adj.set_value(target)
            except Exception:
                return

        def _focus_tile(tile):
            tile.grab_focus()
            _ensure_visible(tile)

        def _visual_rows(tiles):
            """Group tiles into visual rows by compute_bounds(matrix).

            Returns rows (each sorted by cx) as (tile, cx, cy, h) tuples,
            or None when bounds are unavailable (unmapped/headless).
            """
            entries = []
            for tile in tiles:
                try:
                    ok, rect = tile.compute_bounds(matrix)
                except Exception:
                    return None
                if not ok:
                    return None
                entries.append(
                    (
                        tile,
                        rect.get_x() + rect.get_width() / 2,
                        rect.get_y() + rect.get_height() / 2,
                        rect.get_height(),
                    )
                )
            rows = []
            for entry in sorted(entries, key=lambda e: (e[2], e[1])):
                if rows and abs(entry[2] - rows[-1][0][2]) <= max(8.0, entry[3] * 0.6):
                    rows[-1].append(entry)
                else:
                    rows.append([entry])
            for row in rows:
                row.sort(key=lambda e: e[1])
            return rows

        def _fallback_rows(tiles, cols):
            return [
                [(tile, float(i % cols), float(i // cols), 1.0) for i, tile in enumerate(tiles[start : start + cols])]
                for start in range(0, len(tiles), cols)
            ]

        def _rows_for(tiles):
            rows = _visual_rows(tiles)
            if rows is not None:
                return rows
            # Fallback only when geometry is unavailable: 3 cols Books,
            # 7 cols Chapters (the flow() max_children_per_line values).
            return _fallback_rows(tiles, 7 if nav_state["view"] == "chapters" else 3)

        def on_contents_key(_ctl, keyval, _code, _state):
            # h/j/k/l mirror the arrows, but only when the search field
            # is not focused (typing "rom 8" must be unaffected).
            # Arrow keys always work, from the field and from tiles.
            if keyval in (Gdk.KEY_h, Gdk.KEY_H):
                if _on_field(self.window.get_focus()):
                    return False
                keyval = Gdk.KEY_Left
            elif keyval in (Gdk.KEY_j, Gdk.KEY_J):
                if _on_field(self.window.get_focus()):
                    return False
                keyval = Gdk.KEY_Down
            elif keyval in (Gdk.KEY_k, Gdk.KEY_K):
                if _on_field(self.window.get_focus()):
                    return False
                keyval = Gdk.KEY_Up
            elif keyval in (Gdk.KEY_l, Gdk.KEY_L):
                if _on_field(self.window.get_focus()):
                    return False
                keyval = Gdk.KEY_Right
            elif keyval == Gdk.KEY_BackSpace:
                if _on_field(self.window.get_focus()):
                    return False
                if nav_state["view"] == "chapters":
                    render()
                    return True
                return False
            if keyval not in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right):
                return False
            if nav_state["view"] == "chapters" and self.chapter_tiles:
                tiles = list(self.chapter_tiles.values())
            elif self.canon_tiles:
                tiles = list(self.canon_tiles.values())
            else:
                return False
            focus = self.window.get_focus()
            # Entry: Down enters row 0; other arrows do nothing here.
            if _on_field(focus):
                if keyval == Gdk.KEY_Down:
                    _focus_tile(tiles[0])
                    return True
                return False
            # Chapters back button: Down returns to row 0.
            if nav_state["back"] is not None and focus is nav_state["back"]:
                if keyval == Gdk.KEY_Down:
                    _focus_tile(tiles[0])
                    return True
                return False
            if focus not in tiles:
                return False
            if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
                nav_state["desired_x"] = None
                idx = tiles.index(focus) + (-1 if keyval == Gdk.KEY_Left else 1)
                if 0 <= idx < len(tiles):
                    _focus_tile(tiles[idx])
                return True
            # Up/Down: geometry-aware visual rows, remembering desired_x
            # across consecutive vertical moves.
            rows = _rows_for(tiles)
            row_idx = next(
                (r for r, row in enumerate(rows) if any(e[0] is focus for e in row)),
                None,
            )
            if row_idx is None:
                return False
            if nav_state["desired_x"] is None:
                nav_state["desired_x"] = next(e[1] for e in rows[row_idx] if e[0] is focus)
            target_row = row_idx + (1 if keyval == Gdk.KEY_Down else -1)
            if 0 <= target_row < len(rows):
                pick = min(rows[target_row], key=lambda e: abs(e[1] - nav_state["desired_x"]))
                _focus_tile(pick[0])
            elif keyval == Gdk.KEY_Up and row_idx == 0:
                # Up from row 0 leaves the grid: search entry (Books)
                # or the "← All books" button (Chapters).
                nav_state["desired_x"] = None
                (nav_state["back"] or field).grab_focus()
            # Down from the last row: stay put (consume the key).
            return True

        def nav(item):
            # Attach to the tile itself: a controller on an ancestor does
            # not reliably fire once focus is on a tile inside the grids.
            ctl = Gtk.EventControllerKey.new()
            ctl.connect("key-pressed", on_contents_key)
            item.add_controller(ctl)
            item._contents_key = ctl
            return item

        def chapters(book):
            clear(matrix)
            nav_state["view"] = "chapters"
            nav_state["desired_x"] = None
            self.canon_tiles = {}
            head = box(False, 6)
            back = nav(button("← All books", render, style="accent"))
            nav_state["back"] = back
            self._contents_back_button = back
            head.append(back)
            title = label(book, "title")
            title.set_hexpand(True)
            head.append(title)
            idx = BOOKS.index(book)
            if idx > 0:
                prev_book = BOOKS[idx - 1]
                head.append(
                    nav(
                        button(
                            f"← {prev_book}",
                            lambda: chapters(prev_book),
                            style="compact",
                        )
                    )
                )
            if idx + 1 < len(BOOKS):
                next_book = BOOKS[idx + 1]
                head.append(
                    nav(
                        button(
                            f"{next_book} →",
                            lambda: chapters(next_book),
                            style="compact",
                        )
                    )
                )
            matrix.append(head)
            grid = flow(7)
            matrix.append(grid)
            self.chapter_tiles = {}
            for c in range(1, self.bible.chapters(self.ed, book) + 1):
                item = nav(button(str(c), lambda c=c: self.go(book, c), style="compact"))
                self.chapter_tiles[c] = item
                if (book, c) == self.place[:2]:
                    item.add_css_class("current")
                item.set_tooltip_text(
                    f"{book} {c} · {len(self.bible.chapter(self.ed, book, c))} verses"
                )
                grid.append(item)
            reveal(self, matrix)
            self.side.get_last_child().get_vadjustment().set_value(0)
            if self.chapter_tiles:
                self.chapter_tiles[1].grab_focus()

        def render(*_):
            clear(matrix)
            nav_state["view"] = "books"
            nav_state["desired_x"] = None
            nav_state["back"] = None
            self._contents_back_button = None
            self.canon_tiles = {}
            self.chapter_tiles = {}
            import plate_renderer

            peek = Gtk.DrawingArea(content_height=64)
            # Always reserve the 64px slot: toggling visibility on hover
            # shifted every tile below it and made books unclickable.
            _peek = [""]

            def draw(_, c, w, h):
                if _peek[0] and plate_renderer.resolve(_peek[0], 1):
                    plate_renderer.draw(c, w, h, self.palette, 1, _peek[0], 1, motion=False)

            peek.set_draw_func(draw)
            matrix.append(peek)

            def show(b):
                _peek[0] = b
                peek.queue_draw()

            def hide():
                _peek[0] = ""
                peek.queue_draw()
            matrix.append(label("CHOOSE A BOOK", "eyebrow"))
            q = field.get_text().strip().lower()
            dest = self.bible.passage(self.ed, q)
            start = 0
            if dest:
                matrix.append(
                    button(
                        f"Open {dest[0]} {dest[1]}:{dest[2]} ↵",
                        lambda: self.find(q),
                        style="accent",
                    )
                )
            for group, (name, count) in enumerate(GENRES):
                books = [
                    b
                    for b in BOOKS[start : start + count]
                    if not q or q in b.lower() or q in short(b).lower()
                ]
                start += count
                if not books:
                    continue
                heading = label("", "hud")
                heading.set_markup(
                    f'<span foreground="#{spectrum(self.palette)[group % 7]}">◆</span>  {GLib.markup_escape_text(name)}'
                )
                matrix.append(heading)
                grid = flow(3)
                matrix.append(grid)
                for b in books:
                    item = nav(
                        button(
                            b + ("·" if b in marked else ""),
                            lambda b=b: chapters(b),
                            style="compact",
                        )
                    )
                    item.add_css_class("hud")
                    describe(item, b)
                    item.set_tooltip_text(b)
                    from theme import legible

                    color = legible(spectrum(self.palette)[group % 7], self.palette)
                    item.get_child().set_markup(
                        f'<span foreground="#{color}">{item.get_child().get_text()}</span>'
                    )
                    if b == self.place[0]:
                        item.add_css_class("current")
                    motion = Gtk.EventControllerMotion.new()
                    motion.connect("enter", lambda *_a, b=b: show(b))
                    motion.connect("leave", lambda *_a: hide())
                    item.add_controller(motion)
                    focus = Gtk.EventControllerFocus.new()
                    focus.connect("enter", lambda *_a, b=b: show(b))
                    focus.connect("leave", lambda *_a: hide())
                    item.add_controller(focus)
                    self.canon_tiles[b] = item
                    grid.append(item)

        def submit(*_):
            q = field.get_text().strip()
            if q and self.bible.passage(self.ed, q):
                self.find(q)
            elif self.canon_tiles:
                # Enter navigates to the first visible book, even when the
                # filter leaves several matches.
                chapters(next(iter(self.canon_tiles)))
            elif self.chapter_tiles:
                self.go(self.place[0], next(iter(self.chapter_tiles)))
            elif q:
                self.find(q)

        nav(field)
        field.connect("changed", render)
        field.connect("activate", submit)
        render()
        field.grab_focus()
        reveal(self, matrix)
