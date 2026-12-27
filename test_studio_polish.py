"""Track B integration checks. Run under selah-private/qa/offscreen.py only."""

import os
import subprocess
import unittest
from unittest.mock import patch


def settle(ms=130):
    from ui import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def key(name):
    subprocess.run(["wtype", "-k", name], check=True)
    settle()


def descendants(widget):
    for child in widget:
        yield child
        yield from descendants(child)


@unittest.skipUnless(
    os.environ.get("WLR_BACKENDS") == "headless"
    and "offscreen-" in os.environ.get("XDG_RUNTIME_DIR", ""),
    "requires the isolated QA display",
)
class StudioPolish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from selah import Gtk, Gio, Reader

        # Keep a keyboard on the headless seat before presenting the window.
        keyboard = subprocess.Popen(["wtype", "-s", "120000"])
        cls.addClassCleanup(keyboard.wait, timeout=5)
        cls.addClassCleanup(keyboard.terminate)
        settle()
        cls.app = Gtk.Application(
            application_id="org.selah.StudioPolish", flags=Gio.ApplicationFlags.NON_UNIQUE
        )
        cls.app.register(None)
        cls.r = Reader(cls.app)
        cls.r.window.present()
        settle(650)
        cls.r.skip_intro()

    @classmethod
    def tearDownClass(cls):
        cls.r.window.destroy()
        cls.r.lib.close()
        cls.r.bible.db.close()

    def setUp(self):
        r = self.r
        if r.omni:
            r.close_omni()
        r.close_panel()
        r.switch(1)
        r.go("John", 3, 16)
        settle()

    def body(self):
        return self.r.side.get_last_child().get_child().get_child()

    def headings(self, body):
        from ui import Gtk

        return [w.get_text() for w in descendants(body)
                if isinstance(w, Gtk.Label) and w.has_css_class("eyebrow")]

    def test_omnibar_long_matches_and_empty(self):
        from ui import Gtk, Pango
        import omnibar

        r = self.r
        omnibar.show(r)
        card = r.omni.get_parent().get_parent()
        self.assertIn("COMMANDS", self.headings(card))
        detail = "x" * 800 + " <Love> & peace " + "y" * 800
        with patch.object(omnibar, "results", return_value=[("Text", "A" * 400, detail, None)]):
            r.omni.set_text("love")
            settle(220)
            snippet = next(w for w in descendants(card) if isinstance(w, Gtk.Label)
                           and "Love" in w.get_text())
            self.assertIn("<Love> & peace", snippet.get_text())
            self.assertIn("foreground", snippet.get_label())
            self.assertEqual(snippet.get_lines(), 2)
            self.assertEqual(snippet.get_wrap_mode(), Pango.WrapMode.WORD_CHAR)
            self.assertLessEqual(card.get_width(), r.window.get_width())
        r.omni.set_text(":zznotacommand")
        key("Return")
        self.assertIn("NO MATCHES", self.headings(card))
        key("Escape")
        self.assertIsNone(r.omni)

    def test_omnibar_arrows_jump(self):
        import omnibar

        r = self.r
        key("slash")
        r.omni.set_text('"living water"')
        hits = omnibar.results(r, r.omni.get_text())
        self.assertEqual(hits[1][0], "Text")
        key("Down")
        key("Up")
        key("Down")
        key("Return")
        self.assertIsNone(r.omni)
        self.assertEqual(r.place, r.bible.resolve(r.ed, hits[1][1]))

    def test_word_keys_do_not_turn_the_page(self):
        import words
        from ui import Gtk

        r = self.r
        key("s")
        flow = next(w for w in self.body() if isinstance(w, Gtk.FlowBox))
        self.assertEqual(flow.get_max_children_per_line(), 1)
        tiles = [w.get_child() for w in flow]
        key("Down")
        self.assertEqual(r.place, ("John", 3, 16))
        self.assertTrue(tiles[1].has_focus())
        key("Up")
        self.assertTrue(tiles[0].has_focus())
        key("Return")
        self.assertEqual(r.word_code, words.rows(*r.place)[0]["code"])
        self.assertIn("ROOT PROJECTION", self.headings(self.body()))
        key("Down")
        key("Return")
        self.assertTrue(r.window.get_focus().get_expanded())
        key("Down")
        self.assertTrue(r.window.get_focus().get_sensitive())
        key("Escape")
        self.assertFalse(r.side.get_visible())
        key("Down")
        self.assertEqual(r.place, ("John", 3, 17))

    def test_hebrew_and_echo(self):
        r = self.r
        r.go("Psalms", 23, 1)
        r.studio(0)
        settle(250)
        self.assertIn("HEBREW", self.headings(self.body()))
        self.assertLessEqual(self.body().get_width(), r.side.get_width())
        r.close_panel()
        r.go("John", 1, 1)
        r.studio(0)
        settle(250)
        self.assertIn("OT ECHO", self.headings(self.body()))
        key("Up")
        key("Return")
        self.assertEqual(r.place, ("Genesis", 1, 1))

    def test_prism_and_threads(self):
        import lens, omnibar, threads

        r = self.r
        lens.prism(r)
        settle(250)
        self.assertIn(r.ed, self.headings(self.body()))
        key("Down")
        key("Return")
        self.assertFalse(r.window.get_focus().get_expanded())
        key("Escape")
        self.assertFalse(r.side.get_visible())
        omnibar.threads_picker(r)
        settle(250)
        self.assertIn("BIBLICAL THREADS", self.headings(self.body()))
        key("Down")
        key("Return")
        self.assertEqual(r.thread, threads.THREADS[1][0])
        self.assertEqual(r.place, threads.parse_ref(threads.THREADS[1][1][0][0]))
