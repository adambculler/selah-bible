"""V4 audit regressions on actual GTK controls, with a temporary library."""

import unittest
from test_experience import settle


def texts(root):
    from ui import Gtk

    if isinstance(root, Gtk.Label):
        return [root.get_text()]
    return [s for child in root for s in texts(child)]


class Polish(unittest.TestCase):
    def setUp(self):
        from test_experience import Experience

        case = Experience("test_verse_keys")
        case.fresh = True
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.r = case.r

    def test_counts(self):
        from delights import chapters

        r = self.r
        self.assertIs(type(chapters(r)["2 Kings", 21]["note"]), int)
        for i in [1, 2]:
            r.lib.mark(r.ref(i), note="test")
            self.assertEqual(chapters(r)["John", 1]["note"], i)

    def test_crescent(self):
        from art import plates

        surface = plates(2, tuple(self.r.palette))[0]
        pixels = surface.get_data().cast("I")

        def alpha(x, y):
            return pixels[y * surface.get_width() + 460 + x] >> 24

        self.assertLess(alpha(7, 43), 220)
        self.assertGreater(alpha(-14, 49), 220)

    def test_opening_line(self):
        for b, c in [("Psalms", 23), ("John", 1)]:
            self.r.go(b, c, 1)
            settle()
            layout = self.r.rows[1].get_layout().copy()
            if layout.get_line_count() == 1:
                # Force a wrap when the entire verse fits on a wide screen.
                layout.set_width(layout.get_size()[0] // 2)
            self.assertGreater(layout.get_line_count(), 1)
            heights = [
                layout.get_line_readonly(i).get_extents()[1].height for i in (0, 1)
            ]
            self.assertLessEqual(heights[0], 1.1 * heights[1])

    def test_contents(self):
        self.assertEqual(self.r.location.get_child().get_text(), "John 1 ▾")

    def test_arcs(self):
        from ui import Gtk

        r = self.r
        r.go("John", 3, 16)
        r.switch(3)
        settle(750)
        area = next(x for x in r.canvas if isinstance(x, Gtk.DrawingArea))
        self.assertAlmostEqual(
            area.get_height() / r.window.get_height(), 0.75, delta=0.02
        )
        card = r.canvas.get_last_child()
        self.assertEqual(card.get_allocated_height(), 88)
        action = next(w for w in card if isinstance(w, Gtk.Button))
        self.assertEqual(action.get_child().get_layout().get_line_count(), 1)
        action.emit("clicked")
        settle()
        self.assertEqual(r.mode, 1)
        self.assertNotEqual(r.place, ("John", 3, 16))

    def test_atlas(self):
        import atlas

        r = self.r
        r.go("Genesis", 37, 14)
        r.switch(2)
        settle(800)
        view = r.map_view
        self.assertLessEqual(view.zoom, 1.0)
        self.assertTrue(set(view.labels) <= atlas.anchors | view.verse)
        self.assertLessEqual(len(set(view.labels) - view.verse), 6)
        r.switch(2, route=next(iter(atlas.stories)))
        settle(750)
        view = r.map_view
        for i in (0, 1):
            if i:
                view.advance(1)
                settle(750)
            allowed = atlas.anchors | view.verse | {name for name, _ in view.stops}
            self.assertTrue(set(view.labels) <= allowed)
            b, c, v = r.bible.resolve(r.ed, view.stops[i][1])
            self.assertIn(dict(r.bible.chapter(r.ed, b, c))[v], texts(view.detail))

    def test_quick_menu_returns_focus(self):
        r = self.r
        r.go("John", 3, 16)
        settle()
        r.select(16)
        settle(400)
        self.assertTrue(r.window.get_focus().is_ancestor(r.pop))
        r.dismiss_pop()
        settle()
        self.assertIs(r.window.get_focus(), r.location)

    def test_reference(self):
        r = self.r
        r.go("John", 3, 16)
        r.studio(3)
        settle(650)
        header = r.side.get_first_child().get_first_child()
        self.assertEqual(header.get_text(), "Reference")
        self.assertEqual(header.get_layout().get_line_count(), 1)
        body = " ".join(texts(r.side.get_last_child()))
        self.assertNotIn("Chapter context only", body)
        self.assertNotIn("KJV phrase found", body)
        self.assertIn("MATTHEW HENRY", body)

    def test_search_grouping(self):
        import omnibar

        kinds = [kind for kind, *_ in omnibar.results(self.r, "capernaum")]
        self.assertIn("Text", kinds)
        self.assertLess(
            max(i for i, k in enumerate(kinds) if k in ("Trail", "Place", "Easton")),
            kinds.index("Text"),
        )

    def test_palette(self):
        r = self.r
        r.palette_search()
        settle(80)
        card = r.omni.get_parent().get_parent()
        self.assertEqual(card.get_opacity(), 1)
        captions = texts(card)
        self.assertNotIn("Command ↵", captions)
        self.assertIn("Open Cosmos Star Chart", captions)
        self.assertIn("Toggle Lexicon Lens", captions)

    def test_quiet_controls(self):
        from ui import Gtk

        r = self.r
        settle()
        for item in [*r.modes, r.complete_card]:
            self.assertEqual(item.get_style_context().get_border().left, 0)
        self.assertFalse(hasattr(r, "pulse"))
        r.palette_search()
        settle()
        self.assertEqual(r.omni.get_style_context().get_border().left, 1)
