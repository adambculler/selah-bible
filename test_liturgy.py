import unittest
from test_experience import settle


class Instruments(unittest.TestCase):
    def setUp(self):
        from test_experience import Experience

        case = Experience("test_verse_keys")
        case.fresh = True
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.r = case.r

    def test_shell(self):
        r = self.r
        r.skip_intro()
        settle(350)
        self.assertEqual(
            (r.top.get_allocated_height(), r.footer.get_allocated_height()), (28, 24)
        )
        self.assertEqual(
            [b.get_child().get_text() for b in r.modes],
            ["1:TEXT", "2:PLOT", "3:HARP", "4:SKY"],
        )
        self.assertTrue(
            all(b.get_child().get_layout().get_line_count() == 1 for b in r.modes)
        )
        r.go("Genesis", 4, 11)
        settle(450)
        self.assertEqual(r.progress.get_text(), "▓▓▓▓░░░░░░")
        self.assertIn("GEN 04:11", r.status.get_text())
        self.assertTrue(r.status.get_text().endswith("40%"))
        r.focus()
        settle(380)
        self.assertFalse(r.top.get_visible() or r.footer.get_visible())
        r.focus()
        settle(380)
        self.assertTrue(r.top.get_mapped() and r.footer.get_mapped())

    def test_ambient(self):
        from gi.repository import Gdk
        import omnibar

        r = self.r
        r.skip_intro()
        self.assertTrue(r.key(None, Gdk.KEY_o, 0, 0))
        self.assertTrue(r.overture.get_visible() and r.intro_timer)
        r.skip_intro()
        r.save("motion", False)
        r.apply_style()
        omnibar.results(r, ":promise")[0][-1]()
        self.assertTrue(r.overture.get_visible())
        self.assertFalse(r.intro_timer)
        r.skip_intro()
        r.go("John", 2, 1)
        self.assertIn(r.banner.get_content_height(), (48, 150, 210))  # horizon strip, bookart, or compiled plate
        r.go("Ruth", 2, 1)
        self.assertEqual(r.banner.get_content_height(), 210)  # Ruth 1 fallback until Ruth 2 is compiled

    def test_living_scenes(self):
        import ascii_engine as sky, cairo, hashlib

        def image(i, t):
            w, h = 621, 750 if i < 0 else 150
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            sky.render(cairo.Context(surface), w, h, self.r.palette, t, i)
            return hashlib.sha256(surface.get_data()).digest()

        frames = [image(i, t) for i in range(-1, 7) for t in (4, 5)]
        self.assertEqual(len(set(frames)), 16)
        self.assertEqual(frames[0], image(-1, 4))
        self.assertEqual(len({image(-1, t) for t in (0.5, 1.3, 1.8, 2.5, 3.2)}), 5)

    def test_first_light(self):
        import art, cairo

        for kind in ("Promise", "Promise · Night"):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 621, 750)
            art.opening(cairo.Context(surface), 621, 750, self.r.palette, 0, kind)
            pixels = bytes(surface.get_data())
            self.assertNotEqual(pixels[:4], pixels[-4:])

    def test_plate_preparation(self):
        import ascii_engine as sky, cairo

        f = sky.Field(621, 750, self.r.palette, -1)
        c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 621, 750))
        for index in range(60):
            f.paint(c, index / 60, "")
        self.assertTrue(all(("arc", k) in f.layers for k in range(7)))
        f.paint(c, 2.4, "")
        expected = bytes(c.get_target().get_data())
        sky.Field(621, 750, self.r.palette, -1).paint(c, 2.4, "")
        self.assertEqual(expected, bytes(c.get_target().get_data()))

    def test_flow_jump_selects_line_not_paragraph(self):
        r = self.r
        r.go("Genesis", 4, 10)
        settle(780)
        self.assertTrue(r.flowing)
        a = r.page.get_vadjustment()
        y = a.get_value()
        for d, pct in [(1, 40), (1, 44), (-1, 40)]:
            r.step(d)
            settle(260)
            # Stepping within view now centres the verse instead of leaving
            # the page untouched; progress still follows the selection.
            import reading as _reading

            ok, rect = r.rows[r.place[2]].compute_bounds(r.page)
            self.assertTrue(ok)
            offset, line = _reading.verse_band(r.rows[r.place[2]], r.place[2])
            centre = rect.get_y() + offset + line / 2
            self.assertLessEqual(abs(centre - a.get_page_size() * 0.40), 48)
            self.assertTrue(r.status.get_text().endswith(f" {pct}%"))

    def test_codex(self):
        import words, lens

        r = self.r
        r.go("John", 1, 1)
        settle(480)
        self.assertEqual(r.folio.get_text(), "01")
        self.assertIn("GOSPEL OF JOHN", r.running_title.get_text())
        self.assertIn("JHN", words.spark("G25"))
        r.toggle_lens()
        widget, hits = lens.targets(r)
        lens.show(r, widget, hits[0])
        settle(320)
        self.assertTrue(
            any("┌─" in getattr(i, "get_text", lambda: "")() for i in r.pop.get_child())
        )
        r.dismiss_pop()
        r.go("Psalms", 117, 1)
        settle(380)
        self.assertTrue(r.complete_card.get_height() < 60)
        r.mark_read.emit("clicked")
        self.assertIn("Psalms|117", r.get("read"))
        self.assertEqual(r.place[1], 117)

    def test_plot_sky(self):
        from ui import Gtk
        import atlas

        r = self.r
        r.skip_intro()
        r.switch(2, route=next(iter(atlas.stories)))
        settle(800)
        view = r.map_view
        self.assertEqual(view.detail.get_parent().get_valign(), Gtk.Align.END)
        self.assertGreater(len(view.wavelets), 0)
        r.save("read", ["John|1", "John|2"])
        r.switch(4)
        settle(560)
        self.assertIn("0002 / 1189", r.sky_meter.get_text())
        self.assertEqual(r.sky_meter.get_layout().get_line_count(), 1)

    def test_rack_and_relic(self):
        import delights

        r = self.r
        r.go("John", 3, 16)
        r.studio(0)
        settle(420)
        self.assertEqual(
            [x.get_child().get_text() for x in r.rack],
            ["W:WORDS", "L:LINKS", "M:PLOT", "R:REF", "N:NOTES"],
        )
        self.assertTrue(
            all(x.get_child().get_layout().get_line_count() == 1 for x in r.rack)
        )
        for i, k in enumerate("wlmrn"):
            r.window.set_focus(None)
            self.assertTrue(r.key(None, ord(k), 0, 0))
            self.assertEqual(r.active_tab, i)
        self.assertIn("╔══", delights.ascii_card(r.citation(), 3, "4:5"))
        self.assertEqual(
            len({delights.ascii_card(r.citation(), i) for i in range(4)}), 4
        )
