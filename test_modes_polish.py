"""Interaction and layout checks for the three visual canvases, offscreen only."""

import os
from pathlib import Path
import unittest


def offscreen():
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    return (os.environ.get("WLR_BACKENDS") == "headless"
            and "offscreen-" in runtime
            and Path(os.environ.get("WAYLAND_DISPLAY", "")).parent == Path(runtime))


def press(name):
    from test_experience import settle

    if not offscreen():
        raise RuntimeError("Use the offscreen QA runner")
    from gi.repository import Gdk, Gtk

    window = VisualModes.r.window
    focus = window.get_focus()
    if name == "Return" and isinstance(focus, Gtk.Text):
        focus.emit("activate")
        settle(200)
        return
    for widget in (focus, window):
        if widget is None:
            continue
        for ctrl in widget.observe_controllers():
            if isinstance(ctrl, Gtk.EventControllerKey) and ctrl.emit(
                "key-pressed", Gdk.keyval_from_name(name), 0, Gdk.ModifierType(0)
            ):
                settle(200)
                return
    raise AssertionError(f"Unhandled key: {name}")


@unittest.skipUnless(offscreen(), "Requires the isolated Wayland QA runner")
class VisualModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not offscreen():
            raise RuntimeError("Use the offscreen QA runner")
        from selah import Reader, Gtk, Gio
        from test_experience import settle

        cls.app = Gtk.Application(application_id="org.selah.PolishA",
                                  flags=Gio.ApplicationFlags.NON_UNIQUE)
        cls.app.register(None)
        r = cls.r = Reader(cls.app)
        r.window.present()
        r.skip_intro()
        r.find("John 3:16")
        settle(450)

    @classmethod
    def tearDownClass(cls):
        cls.r.window.destroy()

    def mode(self, n, **kw):
        from test_experience import settle

        self.r.switch(n, **kw)
        settle(950)

    def test_map(self):
        self.mode(2, active="Jerusalem")
        m = self.r.map_view
        start = m.pan
        press("Right")
        self.assertNotEqual(m.pan, start)
        z = m.zoom
        press("equal")
        self.assertGreater(m.zoom, z)
        press("minus")
        self.assertAlmostEqual(m.zoom, z)
        press("Escape")
        self.assertIsNone(m.active)
        self.assertIs(self.r.map_view, m)
        press("slash")
        self.r.window.get_focus().set_text("Capernaum")
        from test_experience import settle
        settle(350)
        press("Return")
        settle(850)
        self.assertEqual(self.r.map_view.active, "Capernaum")

    def test_map_bounds(self):
        from test_experience import settle

        self.mode(2, active="Jerusalem")
        m = self.r.map_view
        for factor in (1, 2, 0.25):
            m.change(factor)
            settle(200)
            self.assertIn("Jerusalem", m.labels)
            boxes = list(m.label_boxes.values())
            for i, (a, b, c, d) in enumerate(boxes):
                self.assertTrue(0 <= a < c <= m.w and 0 <= b < d <= m.h)
                for x, y, u, v in boxes[:i]:
                    self.assertTrue(c <= x or d <= y or a >= u or b >= v)

    def test_harp(self):
        self.mode(3)
        card = self.r.canvas.get_last_child()
        citation = card.get_first_child().get_first_child()
        start = citation.get_text()
        press("Right")
        self.assertNotEqual(citation.get_text(), start)
        self.assertFalse(citation.get_layout().is_ellipsized())
        self.assertLessEqual(card.get_allocated_width(), self.r.canvas.get_width())
        press("Left")
        self.assertEqual(citation.get_text(), start)

    def test_sky(self):
        self.mode(4)
        pill = self.r.canvas.get_last_child()
        area = pill.get_prev_sibling()
        self.assertEqual(len(self.r.stars), 1189)
        for x, y, *_ in self.r.stars:
            self.assertTrue(5 < x < area.get_width() - 5 and 5 < y < area.get_height() - 5)
        press("Right")
        eyebrow = pill.get_first_child()
        self.assertIn("JHN 04", eyebrow.get_text())
        self.assertFalse(eyebrow.get_layout().is_ellipsized())
        press("Left")
        self.assertIn("JHN 03", eyebrow.get_text())
