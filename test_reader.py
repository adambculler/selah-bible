import importlib.util, unittest, tempfile, os
from pathlib import Path

class ReaderTest(unittest.TestCase):
    def test_reader(self):
        self.assertIsNotNone(importlib.util.find_spec('selah'))
        from selah import Reader, Gtk, GLib
        with tempfile.TemporaryDirectory() as d:
            app=Gtk.Application(application_id='org.selah.ReaderTest')
            app.register(None)
            from library import Library
            path=str(Path(d)/'notes.db')
            lib=Library(path);lib.set('layout','Verse by verse')
            # A returning reader defers backfill during the opening.
            lib.set('place',['John',1,1]);lib.close()
            r=Reader(app, path)
            r.window.present()
            def settle():
                loop=GLib.MainLoop();GLib.timeout_add(270,loop.quit);loop.run()
            self.assertLessEqual(len(r.rows),12)
            settle()
            self.assertLessEqual(len(r.rows),12)
            for _ in range(4):settle()
            self.assertEqual(len(r.rows),len(r.lines))
            r.find('John 3:16'); settle()
            self.assertEqual(r.place,('John',3,16))
            self.assertIn('loved',r.lines[16].lower())
            r.highlight('Gold');settle()
            self.assertEqual(r.lib.lookup(r.ref())['color'],'Gold')
            r.turn(1);settle();self.assertEqual(r.place[1],4)
            r.turn(-1);settle();self.assertEqual(r.place[1],3)
            r.find('God so loved');settle();self.assertTrue(r.side.get_visible())
            r.configure();r.library();r.study();r.versions();r.browse();settle()
            r.window.destroy()
