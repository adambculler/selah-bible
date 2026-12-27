import unittest
from pathlib import Path


class Pages(unittest.TestCase):
    def setUp(self):
        from test_experience import Experience

        self.fixture = Experience("test_verse_keys")
        self.fixture.fresh = True
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.r = self.fixture.r

    def test_flow_and_complete(self):
        from gi.repository import Gdk

        r = self.r
        r.go("John", 1, 1)
        self.assertTrue(r.flowing)
        from ui import Gtk

        self.assertFalse(hasattr(r, "pulse"))
        self.assertTrue(r.key(None, Gdk.KEY_v, 0, 0))
        self.assertFalse(r.flowing)
        from test_experience import settle

        settle(1000)
        r.mark_next.emit("clicked")
        self.assertIn("John|1", r.get("read"))
        self.assertEqual(r.place, ("John", 2, 1))

    def test_unified(self):
        from omnibar import results

        r = self.r
        r.lib.mark(r.ref(), note="#grace")
        for q, kind in [
            ("jn 3:16-18", "Passage"),
            ('"living water"', "Text"),
            ("G25", "Word"),
            ("H2617", "Word"),
            ("logos", "Word"),
            ("Capernaum", "Place"),
            ("Joseph to Dothan", "Trail"),
            ("tabernacle", "Easton"),
            ("#grace", "Note"),
            (":arcs", "Command"),
        ]:
            self.assertIn(kind, [x[0] for x in results(r, q)], q)

    def test_studio_leaves_digit_keys_for_modes(self):
        from gi.repository import Gdk

        r = self.r
        r.studio(0)
        for k in "1234":
            self.assertFalse(r.panel_tab(None, Gdk.keyval_from_name(k), 0, 0))
        self.assertTrue(r.panel_tab(None, Gdk.KEY_2, 0, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(r.active_tab, 1)
        self.assertEqual(r.mode, 1)

    def test_modes(self):
        from gi.repository import Gdk

        r = self.r
        for k in "2341":
            self.assertTrue(r.key(None, Gdk.keyval_from_name(k), 0, 0))
            self.assertEqual(r.mode, int(k))
            self.assertEqual(r.split.get_visible(), k == "1")
        self.assertEqual(r.place, ("John", 1, 1))

    def test_launch_window(self):
        from cli import present
        from test_experience import settle
        from library import Library
        from gi.repository import Gtk

        app = self.fixture.app
        path = str(Path(self.fixture.tmp.name) / "launch.db")
        for scene in ("Promise", "Off"):
            lib = Library(path)
            lib.set("scene", scene)
            lib.close()
            window = present(app, Gtk, path)
            settle(750)
            self.assertIs(app.reader.window, window)
            self.assertEqual(bool(app.reader.intro_timer), scene == "Promise")
            window.close()
            del app.reader

    def test_discarded_views(self):
        import gc
        from test_experience import settle
        from gi.repository import Gtk

        r = self.r
        r.go("John", 3, 16)
        settle()
        refs = [("verse", r.rows[16].weak_ref())]

        def inspect(widget):
            if isinstance(widget, Gtk.DrawingArea):
                refs.append((r.mode, widget.weak_ref()))
            for sub in widget:
                inspect(sub)

        for mode in (2, 3, 4):
            if mode == 2:
                r.switch(mode, active="Jerusalem")
            else:
                r.switch(mode)
            settle(90)
            inspect(r.canvas)
        r.switch(1)
        r.palette_search()
        refs.append(("search", r.omni.weak_ref()))
        r.close_omni()
        r.go("Psalms", 23)
        settle(900)
        gc.collect()
        self.assertEqual([name for name, ref in refs if ref() is not None], [])

    def test_studio_rail(self):
        from test_experience import settle

        r = self.r
        r.studio(0)
        settle()
        r.studio(2)
        settle(500)
        self.assertEqual(r.tab_position, 2)
        r.motion = False
        r.studio(3)
        self.assertEqual(r.tab_position, 3)
        r.close_panel()

    def test_cartography(self):
        import atlas
        from test_experience import settle

        r = self.r
        self.assertEqual(atlas.clean("Gebal 1"), "Gebal")
        self.assertEqual(atlas.clean("Jericho · OT"), "Jericho · OT")
        r.go("Genesis", 4, 21)
        r.switch(2)
        settle()
        m = r.map_view
        self.assertTrue(0 < len(m.labels) <= 6)
        self.assertTrue(set(m.labels) <= atlas.anchors)
        m.change(2)
        settle()
        self.assertGreater(len(m.labels), 6)
        for name, stops in atlas.stories.items():
            self.assertTrue(4 <= len(stops) <= 8, name)
            for site, q, scene in stops:
                self.assertIn(site, m.by_name)
                self.assertTrue(r.bible.resolve(r.ed, q), q)
                self.assertTrue(scene)
        r.switch(2, route=next(iter(atlas.stories)))
        settle()
        r.map_view.advance(1)
        self.assertEqual(r.map_view.index, 1)
        self.assertEqual(r.mode, 2)

    def test_web_and_sky(self):
        from test_experience import settle
        import links_viz

        r = self.r
        r.go("John", 3, 16)
        r.switch(3)
        settle()
        self.assertGreater(len(links_viz.links(r, True)), len(links_viz.links(r)))
        r.switch(4)
        settle()
        self.assertEqual(len(r.stars), 1189)
        self.assertEqual(len({(x, y) for x, y, b, c in r.stars}), 1189)

    def test_lens_and_prism(self):
        import lens, words
        from test_experience import settle
        from gi.repository import Gdk

        r = self.r
        for ref, code in [(("John", 3, 16), "G25"), (("Psalms", 23, 1), "H7462")]:
            r.go(*ref)
            settle()
            r.key(None, Gdk.KEY_x, 0, 0)
            widget, spans = lens.targets(r)
            match = next(x for x in spans if x[3]["code"] == code)
            x, y, w, h = lens.rect(widget, *match[:2])
            lens.hover(r, widget, x + w / 2, y + h / 2)
            settle()
            self.assertTrue(r.pop.get_mapped())
            self.assertGreaterEqual(sum(words.frequencies(code)), len(words.uses(code)))
            r.focus()
            self.assertFalse(r.lens)
            self.assertIsNone(r.pop)
            r.focus()
        self.assertEqual(lens.differences("God so loved", "God truly loved"), [(4, 9)])
        lens.prism(r)
        settle()
        self.assertTrue(r.side.get_visible())

    def test_direct_resume(self):
        from test_experience import settle

        r = self.r
        r.go("John", 3, 16, opening=True)
        settle(4300)
        self.assertTrue(r.page.get_mapped())
        self.assertFalse(r.overture.get_visible())
        self.assertFalse(getattr(r, "home", None))
        self.assertEqual(r.place, ("John", 3, 16))

    def test_recall_and_card(self):
        import delights, struct

        r = self.r
        r.go("John", 3, 16)
        delights.practice(r)
        game = r.recall
        game.change(3)
        game.type("x")
        self.assertEqual(game.index, 0)
        for word in game.blanks:
            game.type(word[0])
        self.assertTrue(game.done)
        self.assertEqual(game.label.get_text(), r.lines[16])
        for name in delights.STYLES:
            for ratio in delights.RATIOS:
                data = delights.png(r, style=name, ratio=ratio)
                w, h = struct.unpack(">II", data[16:24])
                a, b = map(int, ratio.split(":"))
                self.assertEqual(w * b, h * a)

    def test_genre_art(self):
        from art import plates, palettes

        panels = [plates(i, palettes["Linen"]) for i in range(7)]
        self.assertEqual(len({bytes(p[2].get_data()) for p in panels}), 7)
        self.assertIs(panels[-1], plates(6, palettes["Linen"]))


class Foundation(unittest.TestCase):
    def test_surfaces(self):
        from art import palettes, contrast
        from theme import surfaces, adapt, semantics

        native = Path("/usr/share/omarchy/themes").glob("*/colors.toml")
        for palette in [*palettes.values(), *(adapt(semantics(f)) for f in native)]:
            t = surfaces(palette)
            backgrounds = [t[k] for k in ("canvas", "panel", "card", "active")]
            self.assertEqual(len(set(backgrounds)), 4)
            for fg in ("ink", "accent", "quiet"):
                for bg in backgrounds:
                    self.assertGreaterEqual(contrast(t[fg], bg), 4.5, (palette, fg, bg))

    def test_spring(self):
        from motion import Spring

        for k, d in [(260, 26), (140, 20)]:
            s = Spring(k, d)
            frames = [s.step(1 / 60) for _ in range(120)]
            self.assertLess(frames[0], 1)
            self.assertEqual(frames[-1], 1)
            self.assertEqual(sorted(frames), frames)
            self.assertEqual(Spring(k, d).step(0, motion=False), 1)
