import importlib.util,unittest
from engine import Bible

class Guides(unittest.TestCase):
    def test_suggestions(self):
        self.assertIsNotNone(importlib.util.find_spec('guides'))
        from guides import choices,examples,plan
        b=Bible();self.addCleanup(b.db.close)
        for mood,first in [('Simple','BBE'),('Balanced','BSB'),('Traditional','KJV')]:
            editions=choices(b.editions,mood)
            self.assertEqual(len(set(editions)),3);self.assertEqual(editions[0],first)
            for ed in editions:
                for q in examples:self.assertTrue(b.passage(ed,q),q)
        self.assertEqual(choices(['KJV'],'Simple'),['KJV'])
        self.assertEqual(len(plan(b,'BSB','Whole Bible')),1189)
        self.assertEqual(plan(b,'BSB','New Testament')[0],'Matthew 1')
        self.assertEqual(len(plan(b,'BSB','Psalms and Proverbs')),181)


class Deck(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from selah import Reader, Gtk, GLib, Gio
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.app=Gtk.Application(application_id='org.selah.DeckTest.'+self._testMethodName,flags=Gio.ApplicationFlags.NON_UNIQUE); self.app.register(None)
        self.r=Reader(self.app,str(Path(self.tmp.name)/'fixture.db')); self.r.window.present()
        loop=GLib.MainLoop(); GLib.timeout_add(100,loop.quit); loop.run()
        self.addCleanup(self.r.lib.close); self.addCleanup(self.r.bible.db.close); self.addCleanup(self.r.window.destroy)

    def test_editions_render_and_live_preview(self):
        r=self.r; r.find('Genesis 32:24'); r.versions()
        self.assertTrue(r.side.get_visible())
        self.assertEqual(set(r.edition_rows), set(r.bible.editions))
        self.assertIn('BSB', r.edition_preview_ref.get_text())
        r.edition_rows['KJV'].emit('clicked') if False else None
        # Focus drives live preview without switching editions.
        r.edition_rows['KJV'].grab_focus()
        self.assertEqual(r.edition_preview_ed, 'KJV')
        self.assertIn('KJV', r.edition_preview_ref.get_text())
        self.assertEqual(r.ed, 'BSB')

    def test_parallel_pill_toggles_inline(self):
        r=self.r; r.versions()
        r.edition_pills['KJV'].emit('clicked')
        self.assertEqual(r.get('parallel'), 'KJV')
        self.assertTrue(r.side.get_visible())
        r.edition_pills['KJV'].emit('clicked')
        self.assertEqual(r.get('parallel'), '')

    def test_blind_opens_vertical_cards(self):
        from selah import Gtk
        r=self.r; r.versions(True)
        self.assertTrue(r.side.get_visible())
        body=r.side.get_last_child().get_child().get_child()
        cards=[w for w in body if isinstance(w, Gtk.Button) and isinstance(w.get_child(), Gtk.Box)]
        self.assertEqual([c.get_child().get_first_child().get_text() for c in cards][:3], ['A','B','C'])
        for c in cards:
            self.assertEqual(c.get_child().get_orientation(), Gtk.Orientation.VERTICAL)

    def test_cycle_benchmarks(self):
        from selah import GLib
        r=self.r; r.find('Genesis 32:24'); r.versions()
        seen=[r.edition_cycle_btn.get_child().get_text()]
        for _ in range(4):
            r.edition_cycle_btn.emit('clicked')
            seen.append(r.edition_cycle_btn.get_child().get_text())
        self.assertEqual(seen, ['Current verse','Psalm 23:1','John 3:16','Genesis 1:1','Current verse'])
        self.assertIn('Genesis 32:24', r.edition_preview_ref.get_text())

    def test_side_panel_stays_compact_on_long_verse(self):
        from selah import GLib
        r=self.r; r.find('2 Samuel 16:1'); r.versions()
        loop=GLib.MainLoop(); GLib.timeout_add(300, loop.quit); loop.run()
        while GLib.MainContext.default().iteration(False):
            pass
        self.assertTrue(r.side.get_visible())
        self.assertGreater(r.side.get_width(), 0)
        self.assertLessEqual(r.side.get_width(), 480)
        self.assertTrue(r.edition_preview_label.get_text().strip())

    def test_preview_height_locked_across_verses(self):
        from selah import GLib
        r=self.r
        def pump():
            loop=GLib.MainLoop(); GLib.timeout_add(300, loop.quit); loop.run()
            while GLib.MainContext.default().iteration(False):
                pass
        r.find('Genesis 1:1'); r.versions(); pump()
        short=(r.edition_card.get_height(), r.edition_preview_scroll.get_height())
        self.assertGreater(short[0], 0)
        r.find('2 Samuel 16:1'); r.versions(); pump()
        long=(r.edition_card.get_height(), r.edition_preview_scroll.get_height())
        self.assertEqual(short, long)
        self.assertEqual(r.edition_preview_scroll.get_vadjustment().get_value(), 0)

    def test_only_most_recent_input_is_active(self):
        r=self.r; r.find('Genesis 32:24'); r.versions()
        self.assertEqual([ed for ed, row in r.edition_rows.items() if row.has_css_class('active')], [r.ed])
        r.edition_rows['KJV'].grab_focus()
        self.assertEqual([ed for ed, row in r.edition_rows.items() if row.has_css_class('active')], ['KJV'])
        self.assertEqual(r.edition_preview_ed, 'KJV')
        r.edition_rows['BBE'].grab_focus()
        self.assertEqual([ed for ed, row in r.edition_rows.items() if row.has_css_class('active')], ['BBE'])
        self.assertEqual(r.edition_preview_ed, 'BBE')

    def test_packs_renders(self):
        import guides
        r=self.r; guides.manage(r)
        self.assertTrue(r.side.get_visible())
        self.assertEqual(r.edition_tab, 'PACKS')
