from selah import Reader, Gtk, GLib, Gio
import tempfile, unittest
from pathlib import Path


def settle(n=380):
    loop = GLib.MainLoop()
    GLib.timeout_add(n, loop.quit)
    loop.run()


def _focus_in(reader, widget):
    """True if window focus is `widget` or inside it (GTK4 focuses an
    entry's inner Gtk.Text, not the Entry itself)."""
    w = reader.window.get_focus()
    while w is not None:
        if w is widget:
            return True
        w = w.get_parent()
    return False


class Experience(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = Gtk.Application(
            application_id="org.selah.ExperienceTest." + self._testMethodName,
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.app.register(None)
        from library import Library

        path = str(Path(self.tmp.name) / "fixture.db")
        # Preserve coverage of the original row layout; Pages exercises fresh profiles.
        if not getattr(self, "fresh", False):
            lib = Library(path)
            lib.set("layout", "Verse by verse")
            lib.set("place", ["John", 1, 1])  # Returning reader; fresh launch in test_soak.
            lib.close()
        self.r = r = Reader(self.app, path)
        r.window.present()
        settle(100)
        self.addCleanup(r.lib.close)
        self.addCleanup(r.bible.db.close)
        self.addCleanup(r.window.destroy)

    def test_semantic_palette(self):
        from theme import semantics, adapt
        from art import contrast, spectrum

        colors = (
            semantics(Path("/usr/share/omarchy/themes/tokyo-night/colors.toml"))
            if Path("/usr/share/omarchy/themes/tokyo-night/colors.toml").exists()
            else semantics(
                None,
                {
                    "mode": "dark",
                    "background": "#1a1b26",
                    "foreground": "#a9b1d6",
                    "bright_blue": "#7da6ff",
                    "red": "#f7768e",
                },
            )
        )
        self.assertEqual(colors["bright_blue"], "7da6ff")
        p = adapt(colors)
        self.assertEqual(len(spectrum(p)), 7)
        self.assertGreaterEqual(contrast(p[0], p[3]), 4.5)

    def test_studio_and_canon(self):
        r = self.r
        r.find("John 3:16")
        settle()
        r.select(16)
        self.assertTrue(r.pop.get_visible())
        r.studio(0)
        r.step(1)
        self.assertEqual((r.active_tab, r.place), (0, ("John", 3, 17)))
        for tab in range(1, 5):
            r.studio(tab)
            self.assertEqual(r.active_tab, tab)
        r.browse()
        self.assertEqual(len(r.canon_tiles), 66)
        r.canon_tiles["Revelation"].emit("clicked")
        r.chapter_tiles[21].emit("clicked")
        self.assertEqual(r.place, ("Revelation", 21, 1))
        r.browse()
        r.filter.set_text("rom 8")
        r.filter.emit("activate")
        self.assertEqual(r.place, ("Romans", 8, 1))

    def _press(self, widget, keyval):
        ctl = getattr(widget, "_contents_key", None)
        if ctl is None:
            return False
        ctl.emit("key-pressed", keyval, 0, 0)
        return True

    def test_contents_arrow_keys_move_between_tiles(self):
        import gi

        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk

        r = self.r
        r.browse()
        settle(100)
        field = r.filter
        field.grab_focus()
        self.assertTrue(self._press(field, Gdk.KEY_Down))
        self.assertIs(r.window.get_focus(), r.canon_tiles["Genesis"])
        # Right moves horizontally; Down moves down a visual row.
        self._press(r.canon_tiles["Genesis"], Gdk.KEY_Right)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Exodus"])
        self._press(r.canon_tiles["Exodus"], Gdk.KEY_Left)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Genesis"])
        self._press(r.canon_tiles["Genesis"], Gdk.KEY_Down)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Numbers"])
        # Second Down crosses the genre heading to the next visual row.
        self._press(r.canon_tiles["Numbers"], Gdk.KEY_Down)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Joshua"])
        # Up returns through the rows, then from row 0 to the search entry.
        self._press(r.canon_tiles["Joshua"], Gdk.KEY_Up)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Numbers"])
        self._press(r.canon_tiles["Numbers"], Gdk.KEY_Up)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Genesis"])
        self._press(r.canon_tiles["Genesis"], Gdk.KEY_Up)
        # Focus returns to the search entry (GTK4 reports its inner
        # Gtk.Text as window focus, so walk the parent chain).
        self.assertTrue(_focus_in(r, r.filter))
        # Enter on the focused tile drills into its chapters and lands on 1.
        r.canon_tiles["Genesis"].emit("clicked")
        settle(100)
        self.assertEqual(len(r.chapter_tiles), 50)
        self.assertIs(r.window.get_focus(), r.chapter_tiles[1])
        self._press(r.chapter_tiles[1], Gdk.KEY_Right)
        self.assertIs(r.window.get_focus(), r.chapter_tiles[2])
        self._press(r.chapter_tiles[2], Gdk.KEY_Left)
        self.assertIs(r.window.get_focus(), r.chapter_tiles[1])
        self._press(r.chapter_tiles[1], Gdk.KEY_Down)
        # Down from 1 lands on the chapter visually below it, not on 2.
        below = r.window.get_focus()
        self.assertIsNot(below, r.chapter_tiles[2])
        self.assertIn(below, r.chapter_tiles.values())
        self.assertGreater(next(c for c, t in r.chapter_tiles.items() if t is below), 1)
        # Up from row 0 focuses "← All books"; Down returns to row 0.
        r.chapter_tiles[1].grab_focus()
        self._press(r.chapter_tiles[1], Gdk.KEY_Up)
        self.assertIs(r.window.get_focus(), r._contents_back_button)
        self._press(r._contents_back_button, Gdk.KEY_Down)
        self.assertIs(r.window.get_focus(), r.chapter_tiles[1])

    def test_contents_desired_x_restores_column(self):
        import gi

        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk

        r = self.r
        r.browse()
        settle(100)
        r.canon_tiles["Leviticus"].grab_focus()
        self.assertIs(r.window.get_focus(), r.canon_tiles["Leviticus"])
        # Shorter next row (Numbers, Deuteronomy): closest column wins.
        self._press(r.canon_tiles["Leviticus"], Gdk.KEY_Down)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Deuteronomy"])
        # The remembered column is restored on the following row.
        self._press(r.canon_tiles["Deuteronomy"], Gdk.KEY_Down)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Ruth"])

    def test_contents_hjkl_and_backspace(self):
        import gi

        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk

        r = self.r
        r.browse()
        settle(100)
        # h/j/k/l mirror the arrows when the field is not focused.
        r.canon_tiles["Genesis"].grab_focus()
        self._press(r.canon_tiles["Genesis"], Gdk.KEY_l)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Exodus"])
        self._press(r.canon_tiles["Exodus"], Gdk.KEY_h)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Genesis"])
        self._press(r.canon_tiles["Genesis"], Gdk.KEY_j)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Numbers"])
        self._press(r.canon_tiles["Numbers"], Gdk.KEY_k)
        self.assertIs(r.window.get_focus(), r.canon_tiles["Genesis"])
        # h/j/k/l are ignored while typing in the search field: focus
        # stays in the entry and its text is untouched.
        r.filter.grab_focus()
        self._press(r.filter, Gdk.KEY_j)
        self.assertTrue(_focus_in(r, r.filter))
        self.assertEqual(r.filter.get_text(), "")
        # Backspace in Chapters returns to the Books view.
        r.canon_tiles["Genesis"].emit("clicked")
        settle(100)
        self.assertEqual(len(r.chapter_tiles), 50)
        self.assertTrue(self._press(r.chapter_tiles[1], Gdk.KEY_BackSpace))
        self.assertEqual(len(r.canon_tiles), 66)
        self.assertEqual(r.chapter_tiles, {})

    def test_contents_peek_reserves_slot_and_tiles_focus(self):
        r = self.r
        r.browse()
        settle(100)
        self.assertEqual(len(r.canon_tiles), 66)
        # The 64px peek slot stays in the layout (always visible) so the
        # tiles below never shift when a plate loads.
        body = r.side.get_last_child().get_child().get_child()
        peek = next(
            w for w in [body] + [c for child in body for c in list(child)] if isinstance(w, Gtk.DrawingArea)
        )
        self.assertTrue(peek.get_visible())
        self.assertEqual(peek.get_content_height(), 64)
        # Tiles take keyboard focus, so arrow keys + Enter drill down.
        tile = r.canon_tiles["Genesis"]
        tile.grab_focus()
        self.assertIs(r.window.get_focus(), tile)

    def test_flow_and_reduced_motion(self):
        r = self.r
        r.save("layout", "Reader Flow")
        r.save("motion", False)
        r.apply_style()
        r.go("John", 3, 16)
        settle()
        self.assertTrue(r.flowing)
        self.assertLess(len(set(r.rows.values())), len(r.lines))
        self.assertTrue(r.rows[16].get_selectable())
        r.step(1)
        self.assertEqual(r.place[2], 17)
        r.highlight("Gold")
        self.assertEqual(r.lib.lookup(r.ref())["color"], "Gold")
        r.focus()
        self.assertFalse(r.progress.get_visible())
        self.assertFalse(r.banner.get_visible())

    def test_atlas_browse_all_sites(self):
        import atlas

        r = self.r
        r.go("Genesis", 4, 21)
        r.studio(2)
        settle()
        body = r.side.get_last_child().get_child().get_child()
        field = next(w for w in body if isinstance(w, Gtk.Entry))
        grid = field.get_next_sibling()
        names = [atlas.clean(n) for n in sorted(p["name"] for p in atlas.sites())]

        def shown():
            return [
                w.get_child().get_child().get_text()
                for w in grid
                if w.get_child_visible()
            ]

        self.assertEqual(len(shown()), len(names))
        self.assertEqual(shown(), names)
        field.set_text("A")
        self.assertEqual(shown(), [n for n in names if "a" in n.casefold()])
        field.set_text("")
        self.assertEqual(shown(), names)
        grid.get_last_child().get_child().emit("clicked")
        self.assertEqual(r.map_view.active, names[-1])

    def test_chapter_arrows(self):
        from gi.repository import Gdk

        r = self.r
        r.go("Genesis", 4, 21)
        r.studio(2)
        self.assertFalse(r.key(None, Gdk.KEY_Right, 0, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(r.place, ("Genesis", 4, 21))
        for key, chapter in [(Gdk.KEY_Right, 5), (Gdk.KEY_Left, 4)]:
            self.assertTrue(r.key(None, key, 0, Gdk.ModifierType(0)))
            self.assertEqual(r.place, ("Genesis", chapter, 1))
            self.assertEqual(r.active_tab, 2)

    def test_step_across_chapters(self):
        r = self.r
        r.go("Genesis", 4, 1)
        r.step(-1)
        self.assertEqual(r.place, ("Genesis", 3, 24))
        r.step(1)
        self.assertEqual(r.place, ("Genesis", 4, 1))
        r.go("Genesis", 50, 26)
        r.step(1)
        self.assertEqual(r.place, ("Exodus", 1, 1))
        r.step(-1)
        self.assertEqual(r.place, ("Genesis", 50, 26))
        for place, direction in [(("Genesis", 1, 1), -1), (("Revelation", 22, 21), 1)]:
            r.go(*place)
            r.step(direction)
            self.assertEqual(r.place, place)

    def test_geography_and_route(self):
        import atlas, cairo

        self.assertGreaterEqual(len(atlas.sites()), 100)
        self.assertEqual(
            set(atlas.geography()["waters"]), {"Sea of Galilee", "Dead Sea", "Jordan"}
        )
        for stops in atlas.voyages.values():
            for name, q in stops:
                self.assertIn(
                    name,
                    [p["name"] for p in atlas.match(*self.r.bible.resolve("BSB", q))],
                )
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 340, 300))
        ctx.move_to(13, 21)
        ctx.show_text("N ↑")
        atlas.trace(ctx, [(66, 92), (102, 110)], 1)
        self.assertEqual(list(ctx.copy_path())[0][1], (66, 92))
        r = self.r
        r.go("Genesis", 37, 14)
        r.studio(2)
        settle()
        self.assertEqual(r.map_view.route, "Joseph to Dothan")
        r.map_view.advance(1)
        self.assertEqual(r.place, ("Genesis", 37, 17))

    def test_study_links_and_terms(self):
        import links_viz, reference

        r = self.r
        r.go("Genesis", 37, 14)
        self.assertTrue(
            {"ISRAEL", "JOSEPH", "HEBRON", "SHECHEM"} <= set(reference.terms(r))
        )
        r.go("John", 3, 16)
        self.assertGreater(len(links_viz.links(r)), 10)

    def test_constellation_card_and_practice(self):
        import delights, guides

        r = self.r
        r.go("John", 3, 16, end=17)
        r.lib.mark(r.ref(), bookmark=True, note="private fixture", color="Sky")
        delights.toggle_read(r)
        cells = delights.chapters(r)
        self.assertEqual(len(cells), 1189)
        self.assertTrue(cells["John", 3]["read"])
        self.assertEqual(cells["John", 3]["color"], "Sky")
        for name in guides.themes:
            for q in guides.plan(r.bible, r.ed, name):
                self.assertTrue(r.bible.passage(r.ed, q), q)
        self.assertNotIn("private fixture", delights.ascii_card(r.citation()))
        self.assertIn("John 3:16", delights.ascii_card(r.citation()))
        self.assertNotIn("world", delights.mask(r.lines[16], 3))
        data = delights.png(r, True)
        self.assertTrue(data.startswith(b"\x89PNG"))
        folder = Path(self.tmp.name) / "pics"
        file = delights.save_png(data, folder)
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(file, delights.save_png(data, folder))
        delights.practice(r)
        delights.constellation(r)
        settle()
        self.assertEqual(r.mode, 4)
        self.assertTrue(r.canvas.get_visible())

    def test_lookup(self):
        import subprocess, sys, json

        cmd = [sys.executable, str(Path(__file__).with_name("selah.py")), "--json"]
        out = subprocess.check_output(cmd + ["Romans 8:28"])
        record = json.loads(out)
        self.assertEqual(
            record["verses"][0]["text"],
            dict(self.r.bible.chapter("BSB", "Romans", 8))[28],
        )
        self.assertNotEqual(
            subprocess.run(cmd + ["John 3:99"], capture_output=True).returncode, 0
        )

    def test_verse_keys(self):
        from gi.repository import Gdk

        r = self.r
        r.find("John 3:16")
        r.step(1)
        self.assertEqual(r.place, ("John", 3, 17))
        r.step(-1)
        self.assertEqual(r.place, ("John", 3, 16))
        r.window.set_focus(None)
        self.assertTrue(r.key(None, Gdk.KEY_j, 0, Gdk.ModifierType(0)))
        self.assertEqual(r.place, ("John", 3, 17))
        self.assertTrue(r.key(None, Gdk.KEY_k, 0, Gdk.ModifierType(0)))
        self.assertEqual(r.place, ("John", 3, 16))
        self.assertTrue(r.key(None, Gdk.KEY_Down, 0, Gdk.ModifierType(0)))
        self.assertEqual(r.place, ("John", 3, 17))
        self.assertTrue(r.key(None, Gdk.KEY_Up, 0, Gdk.ModifierType(0)))
        self.assertEqual(r.place, ("John", 3, 16))
        settle(300)
        r.motion = False
        adjust = r.page.get_vadjustment()
        origin = adjust.get_value()
        self.assertTrue(r.key(None, Gdk.KEY_space, 0, Gdk.ModifierType(0)))
        upper = max(0, adjust.get_upper() - adjust.get_page_size())
        self.assertAlmostEqual(
            adjust.get_value(), min(upper, origin + adjust.get_page_size() * 0.5), delta=1
        )
        self.assertGreater(r.place[2], 16)

    def _verse_centred(self, r, verse, tolerance=48):
        import reading

        ok, rect = r.rows[verse].compute_bounds(r.page)
        if not ok:
            return False
        top = rect.get_y()
        extent = rect.get_height()
        if r.flowing:
            offset, extent = reading.verse_band(r.rows[verse], verse)
            top += offset
        page = r.page.get_vadjustment().get_page_size()
        if extent > page * 0.45:
            return abs(top - page * 0.22) <= tolerance
        return abs(top + extent / 2 - page * 0.40) <= tolerance

    def test_progress_follows_visible_verses(self):
        r = self.r
        r.go("Genesis", 4, 10)
        settle(800)
        a = r.page.get_vadjustment()
        start = a.get_value()

        def percent():
            return float(r.status.get_text().split()[-1].rstrip("%"))

        before = percent()
        r.step(1)
        settle(250)
        # The selected verse is centred immediately, not only when it
        # leaves the viewport — scroll on the first step, either way.
        self.assertTrue(self._verse_centred(r, 11))
        self.assertGreater(percent(), before)
        r.step(-1)
        settle(250)
        self.assertTrue(self._verse_centred(r, 10))
        self.assertEqual(percent(), before)
        for verse in range(11, 16):
            previous = percent()
            r.step(1)
            settle(250)
            self.assertEqual(r.place[2], verse)
            self.assertGreater(percent(), previous)
            self.assertTrue(self._verse_centred(r, verse))
        self.assertGreater(a.get_value(), start)
        previous = percent()
        a.set_value(a.get_value() + 90)
        self.assertGreater(percent(), previous)
        a.set_value(a.get_upper() - a.get_page_size())
        self.assertEqual(percent(), 100)
        a.set_value(0)
        self.assertEqual(percent(), 0)

    def test_progress_after_chapter_layout(self):
        r = self.r
        r.go("Genesis", 4, 25)
        settle(800)
        self.assertTrue(r.status.get_text().endswith(" 96%"), r.status.get_text())
        r.step(-1)
        self.assertTrue(r.status.get_text().endswith(" 92%"), r.status.get_text())
        settle(400)
        r.go("Genesis", 4, 24, anchor=r.anchor())
        settle(800)
        self.assertTrue(r.status.get_text().endswith(" 92%"), r.status.get_text())

    def test_glide_keeps_background_rows_out_of_animation(self):
        r = self.r
        settle(950)
        r.save("turn", "Glide")
        # Force the transition to outlast the background fill timer.
        r.stack.connect(
            "notify::transition-duration",
            lambda stack, _: (
                stack.set_transition_duration(340)
                if stack.get_transition_duration() == 285
                else None
            ),
        )
        r.stack.set_transition_duration(0)
        r.turn(1)
        first = len(r.rows)
        samples = []

        def sample(*_):
            if r.stack.get_transition_running():
                samples.append(len(r.rows))

        clock = r.window.get_frame_clock()
        handler = clock.connect("after-paint", sample)
        try:
            settle(740)
        finally:
            clock.disconnect(handler)
        self.assertTrue(samples)
        self.assertEqual(set(samples), {first}, samples)
        self.assertEqual(len(r.rows), len(r.lines))

    def test_slow_turns(self):
        r = self.r
        r.save("turn", "Glide")
        settle(950)

        class Clock:
            def get_frame_time(self):
                return self.now

        clock = Clock()
        r.turn(1)
        for clock.now in [10000, 26000, 42000, 88000, 134000, 180000]:
            r.observe_turn(r.stack, clock, r.page)
        settle()
        r.turn(1)
        self.assertEqual(r.stack.get_transition_type(), Gtk.StackTransitionType.NONE)
        self.assertEqual(r.get("turn"), "Glide")
        self.assertTrue(r.motion)
        self.assertEqual(r.place, ("John", 3, 1))

    def test_atlas_edition_gap(self):
        import atlas

        r = self.r
        r.ed = "GNV"
        self.assertTrue(r.go("Hosea", 13, 1))
        places, _ = atlas.load()
        index = next(i for i, p in enumerate(places) if ["Hosea", 13, 16] in p["refs"])
        atlas.show(r, index)
        body = r.side.get_last_child().get_child().get_child()
        self.assertIn(
            "Hosea 13:16 · not numbered in GNV",
            [x.get_text() for x in body if isinstance(x, Gtk.Label)],
        )
        self.assertEqual(r.place, ("Hosea", 13, 1))

    def test_commands(self):
        r = self.r
        r.search()
        body = r.side.get_last_child().get_child().get_child()
        field = body.get_first_child()
        results = body.get_last_child()
        field.set_text("God")
        field.set_text(":par")
        settle(210)
        self.assertIs(results.get_first_child(), results.get_last_child())
        self.assertIsInstance(results.get_first_child(), Gtk.Button)
        field.set_text(":not-a-command")
        field.emit("activate")
        settle(65)
        self.assertTrue(field.get_mapped())
        self.assertIn("No command", results.get_first_child().get_text())
        field.set_text(":FOCUS")
        self.assertFalse(r.focused)
        field.emit("activate")
        self.assertTrue(r.focused)
        self.assertFalse(r.side.get_visible())
        r.focus()
        r.find("Jn 3:16")
        r.search()
        field = r.side.get_last_child().get_child().get_child().get_first_child()
        field.set_text(":back")
        field.emit("activate")
        self.assertEqual(r.place, ("John", 1, 1))

    def test_blind_reveal_before_switch(self):
        r = self.r
        self.assertFalse(r.side.get_visible())
        self.assertEqual(r.version.get_child().get_text(), f"{r.ed} ▾")
        self.assertIn("translation", r.version.get_tooltip_text())

        def body():
            return r.side.get_last_child().get_child().get_child()

        def samples():
            return [
                w
                for w in body()
                if isinstance(w, Gtk.Button) and isinstance(w.get_child(), Gtk.Box)
            ]

        r.versions(True)
        settle(100)
        self.assertEqual(
            [w.get_child().get_first_child().get_text() for w in samples()],
            ["A", "B", "C"],
        )
        samples()[1].emit("clicked")
        settle(100)
        self.assertEqual(r.ed, "BSB")
        self.assertTrue(r.side.get_visible())
        self.assertIn(
            "World English Bible", samples()[1].get_child().get_first_child().get_text()
        )
        samples()[1].emit("clicked")
        settle(100)
        self.assertEqual(r.ed, "WEB")
        self.assertFalse(r.side.get_visible())
        self.assertEqual(r.place, ("John", 1, 1))
        self.assertNotIn("Choose", r.version.get_child().get_text())

    def test_export_collision_and_error(self):
        from unittest.mock import patch

        r = self.r
        r.library()
        body = r.side.get_last_child().get_child().get_child()
        export = next(
            w
            for w in body
            if isinstance(w, Gtk.Button)
            and w.get_child().get_text() == "Export Markdown"
        )
        home = Path(self.tmp.name)
        folder = home / "Documents" / "Selah"
        with (
            patch.object(Path, "home", return_value=home),
            patch("selah.time.strftime", return_value="Selah-20261220-080000.md"),
        ):
            export.emit("clicked")
            first = next(folder.glob("*.md"))
            first.write_text("Earlier notes")
            export.emit("clicked")
            self.assertEqual(first.read_text(), "Earlier notes")
            self.assertEqual(len(list(folder.glob("*.md"))), 2)
            with patch.object(r.lib, "export", side_effect=PermissionError):
                export.emit("clicked")
            self.assertIn("Could not export", body.get_first_child().get_text())
            self.assertEqual(len(list(folder.iterdir())), 2)

    def test_commentary_context(self):
        r = self.r
        r.find("John 3:16")
        settle()
        r.studio(3)
        settle()
        body = r.side.get_last_child().get_child().get_child()
        texts = [x.get_text() for x in body if isinstance(x, Gtk.Label)]
        self.assertTrue(
            any(
                "God so loved the world; so really, so richly." in s and len(s) < 300
                for s in texts
            )
        )
        self.assertIn("John 3 · Chapter commentary", texts)
        self.assertFalse(any("KJV phrase" in s for s in texts))
        header = r.side.get_first_child()
        sources = next(x for x in header if isinstance(x, Gtk.MenuButton))
        self.assertIn("KJV phrase", sources.get_popover().get_child().get_text())
        self.assertTrue(
            any(
                isinstance(x, Gtk.Expander)
                and "chapter context" in x.get_label().lower()
                for x in body
            )
        )

    def test_reference_text_scale(self):
        import reference

        settings = Gtk.Settings.get_default()
        old = settings.get_property("gtk-xft-dpi")
        self.addCleanup(settings.set_property, "gtk-xft-dpi", old)
        settings.set_property("gtk-xft-dpi", 192 * 1024)
        r = self.r
        r.find("Song of Solomon 1:1")
        settle()
        reference.show(r)
        settle()
        sc = r.side.get_last_child()
        body = sc.get_child().get_child()
        for w in body:
            if isinstance(w, Gtk.Expander):
                w.set_expanded(True)
        settle()
        a = sc.get_hadjustment()
        self.assertLessEqual(a.get_upper(), a.get_page_size() + 1)
        self.assertLessEqual(body.get_width(), 338)

    def test_word_pronunciation(self):
        import words

        r = self.r
        r.find("John 3:16")
        settle()
        words.show(r)

        def body():
            return r.side.get_last_child().get_child().get_child()

        i = next(i for i, t in enumerate(words.rows(*r.place)) if t["code"] == "G25")
        r.studio(0)
        ribbon = next(w for w in body() if isinstance(w, Gtk.FlowBox))
        tiles = [w.get_child() for w in ribbon]
        self.assertEqual(len(tiles), len(words.rows(*r.place)))
        tiles[i].emit("clicked")
        settle(100)
        labels = [w.get_text() for w in body() if isinstance(w, Gtk.Label)]
        self.assertIn("Headword pronunciation  ·  ag-ap-ah'-o", labels)
        self.assertTrue(any("CrossWire" in s for s in labels))

    def test_study_comparison(self):
        r = self.r
        r.find("John 3:16")
        settle()
        r.study()
        settle()
        body = r.side.get_last_child().get_child().get_child()
        link = next(
            w
            for w in body
            if isinstance(w, Gtk.Expander) and w.get_label() == "Compare translations"
        )
        self.assertFalse(link.get_expanded())
        self.assertIsNone(link.get_child())
        for state in [True, False, True]:
            link.set_expanded(state)
            settle(80)
        labels = [w.get_text() for w in link.get_child() if isinstance(w, Gtk.Label)]
        self.assertEqual(labels.count("KJV"), 1)
        self.assertIn(dict(r.bible.chapter("KJV", "John", 3))[16], labels)
        self.assertNotIn("BSB", labels)

    def test_cross_chapter_study(self):
        r = self.r
        r.find("Matthew 5:7")
        settle()
        r.study()
        settle()
        body = r.side.get_last_child().get_child().get_child()
        linked = next(
            w
            for w in body
            if isinstance(w, Gtk.Expander) and w.get_label() == "Ephesians 4:32–5:1"
        )
        linked.set_expanded(True)
        settle(150)
        linked.get_child().get_last_child().emit("clicked")
        settle()
        self.assertEqual(r.place, ("Ephesians", 5, 1))
        r.back()
        settle()
        self.assertEqual(r.place, ("Matthew", 5, 7))

    def test_short_tail_stability(self):
        r = self.r
        r.find("Revelation 22:20")
        positions = []

        def paint(*_):
            row = r.rows[20]
            if row.get_height():
                positions.append(row.compute_bounds(r.page)[1].get_y())

        clock = r.window.get_frame_clock()
        handler = clock.connect("after-paint", paint)
        settle(900)
        clock.disconnect(handler)
        self.assertEqual(list(r.rows), list(r.lines))
        self.assertTrue(positions)
        self.assertLess(max(positions) - min(positions), 4)
        self.assertGreaterEqual(min(positions), 0)
        self.assertLess(max(positions), r.page.get_height())

    def test_oversize_last_verse(self):
        r = self.r
        r.save("parallel", "KJV")
        r.save("size", 34)
        r.save("spacing", 1.9)
        r.apply_style()
        settle(150)
        r.find("Psalm 119:176")
        ys = []

        def painted(*_):
            row = r.rows[176]
            if row.get_height():
                ys.append(row.compute_bounds(r.page)[1].get_y())

        clock = r.window.get_frame_clock()
        handler = clock.connect("after-paint", painted)
        try:
            settle(700)
        finally:
            clock.disconnect(handler)
        self.assertTrue(ys)
        self.assertGreaterEqual(min(ys), 0)
        self.assertLess(max(ys) - min(ys), 4)

    def test_parallel_first_view(self):
        r = self.r
        r.save("parallel", "KJV")
        r.find("John 3:16")
        self.assertIn(16, r.rows)
        if 400 <= r.stack.get_width() < 820 and r.stack.get_height() <= 750:
            self.assertLessEqual(len(r.rows), 5)
        elif r.stack.get_width() >= 820 and r.stack.get_height() <= 750:
            self.assertLessEqual(len(r.rows), 8)
        captured = []

        def painted(*_):
            if captured or not r.rows[16].get_height():
                return
            row = r.rows[max(r.rows)]
            captured.append(
                (
                    r.rows[16].compute_bounds(r.page)[1].get_y(),
                    row.compute_bounds(r.page)[1].get_y() + row.get_height(),
                )
            )

        clock = r.window.get_frame_clock()
        handler = clock.connect("after-paint", painted)
        try:
            settle(950)
        finally:
            clock.disconnect(handler)
        self.assertTrue(captured)
        top, bottom = captured[0]
        self.assertGreaterEqual(top, 0)
        self.assertLess(top, r.page.get_height())
        self.assertGreaterEqual(bottom, r.page.get_height())
        self.assertAlmostEqual(
            top, r.rows[16].compute_bounds(r.page)[1].get_y(), delta=3
        )
        self.assertEqual(list(r.rows), list(r.lines))

    def test_deep_target_first(self):
        r = self.r
        r.save("parallel", "KJV")
        r.find("Psalm 119:176")
        self.assertIn(176, r.rows)
        self.assertLessEqual(len(r.rows), 14)
        positions = []
        loop = GLib.MainLoop()
        completed = False
        started = GLib.get_monotonic_time()
        first_frame = []

        def painted(*_):
            nonlocal completed
            target = r.rows[176]
            if not first_frame:
                first_frame.append((GLib.get_monotonic_time() - started,
                                    target.get_mapped() and target.get_height() > 0,
                                    len(r.rows)))
            if target.get_height():
                positions.append(target.compute_bounds(r.page)[1].get_y())
            if len(r.rows) == len(r.lines) and r.rows[1].get_mapped():
                completed = True
                loop.quit()

        clock = r.window.get_frame_clock()
        handler = clock.connect("after-paint", painted)
        # The 4 s budget is for the target. Backfill takes another 59 frame-clock
        # batches in parallel view, so guard that separately against a stalled fill.
        watchdog = GLib.timeout_add(12000, loop.quit)
        try:
            loop.run()
        finally:
            clock.disconnect(handler)
            if completed:
                GLib.source_remove(watchdog)
        self.assertTrue(first_frame, "No frame painted")
        elapsed, visible, count = first_frame[0]
        self.assertLess(elapsed, 4_000_000)
        self.assertTrue(visible, "Target missing from first frame")
        self.assertLess(count, len(r.lines))
        self.assertTrue(completed, f"Backfill stalled at {len(r.rows)} rows")
        self.assertTrue(positions)
        self.assertGreaterEqual(min(positions), 0)
        self.assertLess(max(positions), r.page.get_height())
        self.assertLess(max(positions) - min(positions), 4)
        self.assertEqual(list(r.rows), list(r.lines))
        r.page.get_vadjustment().set_value(0)
        settle(120)
        self.assertEqual(r.anchor(), (None, 0))
        self.assertTrue(r.rows[1].get_mapped())

    def test_deep_back(self):
        r = self.r
        r.find("Psalm 119")
        settle(1050)
        a = r.page.get_vadjustment()
        a.set_value(a.get_upper() - a.get_page_size() - 55)
        settle(160)
        y = a.get_value()
        self.assertGreater(y, 3000)
        r.find("John 3:16")
        settle()
        r.back()
        settle(1150)
        self.assertAlmostEqual(r.page.get_vadjustment().get_value(), y, delta=3)

    def test_preference_anchor(self):
        r = self.r
        r.find("Psalm 119")
        settle(1100)
        a = r.page.get_vadjustment()
        a.set_value(4400)
        settle(160)

        def top():
            return next(
                n
                for n, row in r.rows.items()
                if row.compute_bounds(r.page)[1].get_y() >= 0
            )

        n = top()
        r.parallel("KJV")
        settle(900)
        self.assertAlmostEqual(top(), n, delta=1)

    def test_live_backlog(self):
        r = self.r
        r.search()
        scroller = r.side.get_last_child()
        body = scroller.get_child().get_child()
        field = body.get_first_child()
        results = body.get_last_child()
        field.set_text("love")
        settle()
        results.get_last_child().emit("clicked")
        settle()
        self.assertEqual(len(list(results)), 50)
        hit = results.get_first_child().get_next_sibling()
        hit.grab_focus()
        hit.emit("clicked")
        settle()
        r.back()
        settle()
        body = r.side.get_last_child().get_child().get_child()
        self.assertIsInstance(body.get_first_child(), Gtk.Entry)
        self.assertEqual(body.get_first_child().get_text(), "love")
        self.assertEqual(len(list(body.get_last_child())), 50)
        self.assertEqual(r.window.get_focus(), hit)
        body.get_first_child().set_text("word " * 2000)
        settle(250)
        self.assertIn("Shorten", body.get_last_child().get_first_child().get_text())

    def test_closed_search_releases_widgets(self):
        import gc

        r = self.r

        def exercise():
            r.search()
            body = r.side.get_last_child().get_child().get_child()
            field = body.get_first_child()
            hits = body.get_last_child()
            field.set_text("love")
            settle()
            hits.get_last_child().emit("clicked")
            settle(90)
            refs = [
                w.weak_ref()
                for w in (field, hits, hits.get_last_child(), list(hits)[1])
            ]
            r.close_panel()
            return refs

        refs = exercise()
        settle()
        gc.collect()
        self.assertEqual([type(f()).__name__ for f in refs if f() is not None], [])

    def test_early_hit_return(self):
        r = self.r
        r.search()
        body = r.side.get_last_child().get_child().get_child()
        results = body.get_last_child()
        body.get_first_child().set_text("love")
        self.assertEqual(len(list(results)), 7)
        results.get_first_child().get_next_sibling().emit("clicked")
        settle(350)
        r.back()
        settle(150)
        self.assertEqual(len(list(results)), 26)
        self.assertEqual(
            results.get_last_child().get_child().get_text(), "Show more matches"
        )
        body.get_first_child().set_text("grace")
        body.get_first_child().set_text("Jn 3:16")
        settle(350)
        self.assertEqual(len(list(results)), 1)

    def test_focus_keyboard_return(self):
        r = self.r
        r.version.grab_focus()
        r.focus()
        settle(100)
        self.assertEqual(r.window.get_focus(), r.exit_focus)
        r.search()
        r.close_panel()
        self.assertEqual(r.window.get_focus(), r.exit_focus)
        r.focus()
        self.assertEqual(r.window.get_focus(), r.version)
        r.rows[1].grab_focus()
        r.focus()
        self.assertEqual(r.window.get_focus(), r.rows[1])

    def test_settings_index(self):
        r = self.r
        r.configure()
        settle(260)
        body = r.side.get_last_child().get_child().get_child()
        self.assertLessEqual(len(list(body)), 7)
        self.assertEqual(r.top.get_last_child().get_tooltip_text(), "Settings")
        body.get_first_child().emit("clicked")
        settle(280)
        page = r.side.get_last_child().get_child().get_child()
        self.assertTrue(any(isinstance(w, Gtk.Stack) for w in page))
        preview = list(page)[1]
        list(page)[3].get_first_child().emit("clicked")
        settle(310)
        self.assertEqual(preview.get_visible_child_name(), "Moonrise")
        self.assertEqual(r.get("scene"), "Moonrise")
        self.assertEqual(
            list(page)[3].get_first_child().get_child().get_text(), "✓ Moonrise"
        )

    def test_navigation_and_settings_affordances(self):
        r = self.r
        r.go("Genesis", 1)
        settle(100)
        self.assertEqual(r.location.get_child().get_text(), "Genesis 1 ▾")
        gear = r.settings_button.get_child()
        self.assertIsInstance(gear, Gtk.DrawingArea)
        self.assertEqual((gear.get_content_width(), gear.get_content_height()), (14, 14))
        self.assertEqual(r.settings_button.get_tooltip_text(), "Settings")
        self.assertEqual(r.search_hint.get_child().get_text(), "Type / to search")
        self.assertTrue(r.search_hint.has_css_class("search-hint"))
        head_row = r.colophon.get_first_child()
        # PREV/NEXT buttons were removed from the chapter heading.
        self.assertFalse(
            any(
                isinstance(w, Gtk.Button)
                and w.get_child()
                and w.get_child().get_text() in ("‹ PREV", "NEXT ›")
                for w in head_row
            )
        )
        # Chapter advance now goes through the keyboard path, not buttons.
        r.turn(1)
        settle(100)
        self.assertEqual(r.place[:2], ("Genesis", 2))
        r.browse()
        settle(100)
        self.assertEqual(
            r.canon_tiles["Genesis"].get_child().get_text(), "Genesis"
        )
        r.canon_tiles["Genesis"].emit("clicked")
        settle(100)
        self.assertEqual(len(r.chapter_tiles), 50)
        r.close_panel()

    def test_study_paths(self):
        r = self.r
        r.study()
        settle(270)
        body = r.side.get_last_child().get_child().get_child()

        def captions(w):
            if isinstance(w, Gtk.Label):
                yield w.get_text()
            for item in w:
                yield from captions(item)

        labels = list(captions(body))
        for name in (
            "Original words",
            "Places & journeys",
            "Read side by side",
            "Related Scripture",
        ):
            self.assertIn(name, labels)

    def test_paper_turn(self):
        r = self.r
        settle(950)
        r.turn(1)
        self.assertEqual(
            r.stack.get_transition_type(), Gtk.StackTransitionType.UNDER_LEFT
        )
        settle(360)
        r.turn(-1)
        self.assertEqual(
            r.stack.get_transition_type(), Gtk.StackTransitionType.OVER_RIGHT
        )
        settle(360)
        self.assertFalse(r.edge.get_visible())

    def test_promise_opening(self):
        r = self.r
        self.assertTrue(hasattr(r, "overture"))
        self.assertTrue(r.overture.get_visible())
        r.search()
        self.assertFalse(r.overture.get_visible())
        r.close_panel()
        r.save("scene", "Promise")
        r.go(*r.place, opening=True)
        settle(1250)
        self.assertTrue(r.overture.get_visible())
        self.assertEqual(r.overture.get_opacity(), 1)
        settle(2230)
        self.assertGreater(r.overture.get_opacity(), 0)
        self.assertLess(r.overture.get_opacity(), 1)
        settle(750)
        self.assertFalse(r.overture.get_visible())
        self.assertFalse(r.intro_timer)
        r.save("motion", False)
        r.apply_style()
        r.go(*r.place, opening=True)
        self.assertFalse(r.overture.get_visible())
        from library import validate_settings

        validate_settings(r.lib._db)

    def test_shared_opening(self):
        r = self.r
        for name in ("Dawn", "Moonrise", "Plain", "Promise"):
            with self.subTest(name=name):
                r.save("scene", name)
                r.go(*r.place, opening=True)
                settle(200)
                self.assertTrue(r.overture.get_visible())
                self.assertEqual(r.overture.get_width(), r.window.get_width())
                self.assertEqual(r.overture.get_height(), r.window.get_height())
                r.skip_intro()
                self.assertFalse(r.intro_timer)
                r.go(*r.place)
                self.assertFalse(r.overture.get_visible())
        r.save("scene", "Off")
        r.go(*r.place, opening=True)
        self.assertFalse(r.overture.get_visible())
        self.assertTrue(r.motion)
        from library import validate_settings

        validate_settings(r.lib._db)

    def test_drawer_edges(self):
        r = self.r
        r.browse()
        settle(300)
        self.assertLess(r.side.compute_bounds(r.window)[1].get_x(), 2)
        origin = r.place
        r.dismiss.emit("released", 1, 0.0, 0.0)
        settle(300)
        self.assertFalse(r.side.get_visible())
        self.assertEqual(r.place, origin)
        r.configure()
        settle(300)
        self.assertGreater(r.side.compute_bounds(r.window)[1].get_x(), 10)
        self.assertTrue(r.drawer.get_child_revealed())
        r.close_panel()
        settle(300)
        self.assertFalse(r.drawer.get_child_revealed())

    def test_panel_keyboard(self):
        r = self.r
        origin = r.rows[1]
        origin.grab_focus()
        r.study()
        settle(100)
        self.assertTrue(r.window.get_focus().is_ancestor(r.side))
        r.close_panel()
        self.assertEqual(r.window.get_focus(), origin)

    def test_search_return(self):
        r = self.r
        r.find("love")
        settle()
        scroller = r.side.get_last_child()
        body = scroller.get_child().get_child()
        body.get_last_child().emit("clicked")
        settle()
        scroller.get_vadjustment().set_value(3000)
        settle(80)
        y = scroller.get_vadjustment().get_value()
        self.assertGreater(y, 500)
        body.get_last_child().get_prev_sibling().emit("clicked")
        settle()
        r.back()
        settle()
        self.assertTrue(r.side.get_visible())
        self.assertAlmostEqual(
            r.side.get_last_child().get_vadjustment().get_value(), y, delta=3
        )

    def test_chip_reveals_ink(self):
        r = self.r
        r.find("John 3:16")
        settle()
        r.study()
        settle()
        body = r.side.get_last_child().get_child().get_child()
        gold = next(w for row in body for w in row if w.has_css_class("chipGold"))
        gold.emit("clicked")
        self.assertFalse(r.side.get_visible())
        self.assertEqual(r.lib.lookup(r.ref())["color"], "Gold")
        settle(170)
        self.assertTrue(r.ink[16].timer)
        settle()
        self.assertEqual(r.ink[16].amount, 1)

    def test_nib(self):
        r = self.r
        r.find("John 3:16")
        settle()
        r.highlight("Sky")
        ink = r.ink[16]
        settle(85)
        self.assertGreater(ink.amount, 0)
        self.assertLess(ink.amount, 0.65)
        bands = list(ink.bands())
        stroke = list(ink.stroke())
        self.assertAlmostEqual(
            sum(b[2] for b in stroke), ink.amount * sum(b[2] for b in bands), delta=0.1
        )
        self.assertEqual(stroke[:-1], bands[: len(stroke) - 1])
        settle(400)
        self.assertEqual(list(ink.stroke()), bands)

    def test_ink(self):
        r = self.r
        r.find("John 3:16")
        r.parallel("KJV")
        settle(600)
        self.assertTrue(hasattr(r, "ink"))
        r.highlight("Gold")
        settle()
        ink = r.ink[16]
        self.assertEqual(ink.tone, "Gold")
        self.assertEqual(ink.amount, 1)
        self.assertFalse(r.rows[16].has_css_class("Gold"))
        self.assertTrue(list(ink.bands()))
        for x, y, w, h in ink.bands():
            self.assertGreater(w, 0)
            self.assertLessEqual(x + w, ink.get_width() + 3)
            self.assertGreater(h, 0)
        r.highlight("Rose")
        r.highlight("")
        settle()
        self.assertEqual(ink.amount, 0)
        r.save("motion", False)
        r.apply_style()
        r.highlight("Sky")
        self.assertEqual(ink.amount, 1)
        self.assertFalse(ink.timer)

    def test_range(self):
        r = self.r
        r.find("John 3:16–18")
        settle()
        self.assertEqual(r.place, ("John", 3, 16))
        self.assertEqual(r.end, 18)
        self.assertIn("John 3:16–18", r.citation())
        r.highlight("Rose")
        for n in [16, 17, 18]:
            self.assertEqual(r.lib.lookup(r.ref(n))["color"], "Rose")
        self.assertFalse(r.lib.lookup(r.ref(19))["color"])
        r.find("Psalm 23")
        r.back()
        self.assertEqual(r.end, 18)

    def test_note(self):
        r = self.r
        r.study()
        ref, buf = r.draft
        buf.set_text("A thought #grace")
        settle(550)
        self.assertEqual(r.lib.lookup(ref)["note"], "A thought #grace")
        r.close_panel()
        r.turn(1)
        r.turn(1)
        r.turn(-1)
        settle(600)
        self.assertEqual(set(r.rows), set(r.lines))

    def test_recovery(self):
        r = self.r
        self.assertTrue(hasattr(r, "snapshots"))
        r.lib.mark(r.ref(), note="keep")
        path = r.snapshot()
        self.assertTrue(path.is_file())
        r.lib.mark(r.ref(), note="later")
        r.snapshots()
        settle()
        self.assertEqual(r.lib.lookup(r.ref())["note"], "later")
        r.recover(path)
        self.assertEqual(r.lib.lookup(r.ref())["note"], "keep")
        self.assertGreaterEqual(len(list(path.parent.glob("*.sqlite3"))), 2)

    def test_compare(self):
        r = self.r
        r.find("Psalm 23")
        settle()
        self.assertTrue(hasattr(r, "parallel"))
        r.parallel("KJV")
        settle()
        self.assertEqual(r.get("parallel"), "KJV")
        self.assertEqual(len(r.twins), len(r.lines))
        r.turn(1)
        settle()
        self.assertIn(1, r.twins)
        r.parallel("")
        self.assertFalse(r.twins)
        r.versions(True)
        settle()
        self.assertTrue(r.side.get_visible())
        r.library()
        settle()
        self.assertTrue(r.side.get_visible())

    def test_resize(self):
        r = self.r
        r.parallel("KJV")
        settle()
        main = r.window.get_child()
        r.window.set_child(None)
        frame = Gtk.Fixed()
        r.window.set_child(frame)
        frame.put(main, 0, 0)
        for w in (819, 820, 821, 620):
            main.set_size_request(w, 700)
            settle(160)
            self.assertEqual(main.get_width(), w)
            self.assertTrue(
                all(
                    (duo.get_orientation() == Gtk.Orientation.VERTICAL) == (w < 820)
                    for duo in r.twins.values()
                ),
                (w, [(n, duo.get_orientation()) for n, duo in r.twins.items()][:12]),
            )
        r.focus()
        self.assertTrue(r.exit_focus.get_visible())
        r.exit_focus.emit("clicked")
        self.assertFalse(r.focused)

    def test_blocked(self):
        import sqlite3
        from unittest.mock import patch

        r = self.r
        r.study()
        ref, buf = r.draft
        buf.set_text("keep this")
        with patch.object(
            r.lib, "mark", side_effect=sqlite3.OperationalError("readonly")
        ):
            r.select(2)
            r.study()
            r.back()
            r.focus()
            r.window.close()
            settle()
            self.assertEqual(r.draft, (ref, buf))
            self.assertEqual(r.ref(), ref)
            self.assertTrue(r.notice.get_visible())
            self.assertFalse(r.focused)
            self.assertTrue(r.window.get_visible())
        r.close_panel()
        self.assertEqual(r.lib.lookup(ref)["note"], "keep this")

    def test_live_results(self):
        r = self.r
        r.search()
        body = r.side.get_last_child().get_child().get_child()
        field = body.get_first_child()
        results = body.get_last_child()
        field.set_text("love")
        self.assertLessEqual(len(list(results)), 9)
        field.set_text("God")
        field.set_text("Jn 3:16")
        settle(300)
        self.assertEqual(len(list(results)), 1)
        field.set_text("love")
        settle(450)
        self.assertEqual(len(list(results)), 26)

    def test_original_direction(self):
        r = self.r
        for ref, rtl in [
            ("Genesis 1:1", True),
            ("Daniel 2:4", True),
            ("Psalm 23:1", True),
            ("John 1:1", False),
        ]:
            r.find(ref)
            r.study()
            settle(100)
            body = r.side.get_last_child().get_child().get_child()
            text = next(w for w in body if w.has_css_class("source-text"))
            self.assertEqual(text.get_direction() == Gtk.TextDirection.RTL, rtl)
            self.assertEqual(text.get_layout().get_unknown_glyphs_count(), 0)
            it = text.get_layout().get_iter()
            for _ in range(text.get_layout().get_line_count() - 1):
                it.next_line()
            rect = it.get_line_extents()[1]
            left = text.get_layout_offsets()[0] + rect.x / 1024
            margin = text.get_width() - left - rect.width / 1024 if rtl else left
            self.assertLessEqual(abs(margin), 2)

    def test_red_letters(self):
        r = self.r
        r.ed = "WEB"
        r.save("red", True)
        r.go("John", 3, 3)
        settle()
        prose = r.ink[3].prose
        self.assertEqual(prose.get_text(), r.lines[3])
        self.assertTrue(prose.get_attributes())
        self.assertFalse(r.ink[2].prose.get_attributes())
        r.save("red", False)
        r.go("John", 3, 3)
        self.assertFalse(r.ink[3].prose.get_attributes())

    def test_collection_flow(self):
        r = self.r
        r.find("John 3:16")
        r.study()
        r.draft[1].set_text("save before moving")
        r.shelves(True)
        settle(100)
        body = r.side.get_last_child().get_child().get_child()
        field = next(x for x in body if isinstance(x, Gtk.Entry))
        field.set_text("Hope")
        field.emit("activate")
        settle(120)
        self.assertEqual(r.lib.collections(), {"Hope": [r.ref()]})
        self.assertEqual(r.lib.lookup(r.ref())["note"], "save before moving")
        r.find("Psalm 23")
        r.shelves(False, "Hope")
        settle(150)
        body = r.side.get_last_child().get_child().get_child()
        body.get_last_child().emit("clicked")
        settle(150)
        self.assertEqual(r.place, ("John", 3, 16))

    def test_system_motion(self):
        r = self.r
        settings = Gtk.Settings.get_default()
        key = "gtk-enable-animations"
        old = settings.get_property(key)
        self.addCleanup(settings.set_property, key, old)
        settings.set_property(key, True)
        r.highlight("Rose")
        settings.set_property(key, False)
        settle(60)
        self.assertFalse(r.motion)
        self.assertFalse(r.ink[1].timer)
        self.assertEqual(r.ink[1].amount, 1)
        r.turn(1)
        self.assertEqual(r.stack.get_transition_duration(), 0)
        settings.set_property(key, True)
        self.assertTrue(r.motion)
        r.save("motion", False)
        r.apply_style()
        settings.set_property(key, False)
        settings.set_property(key, True)
        self.assertFalse(r.motion)

    def test_pack_panel(self):
        import guides

        r = self.r
        guides.manage(r)
        settle()
        self.assertTrue(r.side.get_visible())
        self.assertEqual(r.place, ("John", 1, 1))
        self.assertFalse(getattr(r, "importing", False))
        self.assertLessEqual(r.side.get_width(), r.window.get_width())

    def test_reading_space(self):
        r = self.r
        self.assertIn(r.banner.get_content_height(), (150, 210) if r.place[1] == 1 else (22, 48, 210))
        r.focus()
        self.assertFalse(hasattr(r, "pulse"))
        self.assertFalse(r.banner.get_visible())
        r.focus()
        self.assertTrue(r.banner.get_visible())
        r.save("motion", False)
        r.apply_style()
        r.turn(1)
        self.assertEqual(r.stack.get_transition_duration(), 0)
