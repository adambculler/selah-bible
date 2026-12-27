"""Living plate continuity and keyboard soak under the private offscreen compositor."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cairo

import plate_renderer
from art import palettes


class PlateCorners(unittest.TestCase):
    def test_linen_corners(self):
        palette = palettes["Linen"]
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 100)
        self.assertTrue(plate_renderer.draw(
            cairo.Context(image), 200, 100, palette, 1, "Genesis", 1, motion=False, radius=0
        ))
        corner = 8 * image.get_stride() + 6 * 4
        self.assertEqual(image.get_data()[corner + 3], 255)

        def pixels(**kwargs):
            return bytes(plate_renderer.render_surface(
                "Genesis", 1, 200, 100, palette, **kwargs
            ).get_data())

        self.assertEqual(pixels(radius=-1), bytes(image.get_data()))
        self.assertEqual(pixels(), pixels(radius=6))
        self.assertEqual(pixels()[corner + 3], 0)
        self.assertEqual(pixels(radius=999), pixels(radius=42))

    def test_retarget_from_last_frame(self):
        import reading

        reader = SimpleNamespace(banner=None, motion=True, palette=palettes['Linen'], radius=0)

        def turn(chapter):
            old = reader.banner
            reader.banner = Mock(live=0)
            reader.place = ('John', chapter, 1)
            reading.banner(reader, 'Promise', old)
            if old:
                self.assertFalse(old.live)

        def draw(ctx, w, h, palette, elapsed, book, chapter, **options):
            self.assertEqual(options['radius'], 0)
            ctx.set_source_rgb(chapter == 1, chapter == 2, chapter == 3)
            ctx.paint()

        def frame(at):
            clock.return_value = at
            image = cairo.ImageSurface(cairo.FORMAT_RGB24, 8, 8)
            reader.banner.set_draw_func.call_args.args[0](reader.banner, cairo.Context(image), 8, 8)
            return tuple(image.get_data()[:3][::-1])

        with patch('time.monotonic') as clock, patch.object(plate_renderer, 'resolve', return_value=True), \
                patch.object(plate_renderer, 'draw', draw):
            turn(1)
            self.assertEqual(frame(0), (255, 0, 0))
            turn(2)
            self.assertEqual(frame(1), (255, 0, 0))
            halfway = frame(1.09)
            self.assertAlmostEqual(halfway[0], 128, delta=1)
            self.assertAlmostEqual(halfway[1], 128, delta=1)
            turn(1)  # Superseded before GTK can paint it.
            turn(3)
            self.assertEqual(frame(1.1), halfway)
            self.assertEqual(frame(1.28), (0, 0, 255))
            reader.motion = False
            turn(1)
            self.assertEqual(frame(1.3), (255, 0, 0))
            self.assertFalse(reader.banner.live)


@unittest.skipUnless(Path(os.getenv('WAYLAND_DISPLAY', '')).match('*/qa/offscreen-*/run/wayland-*'),
                     'keyboard input requires the private offscreen compositor')
class Soak(unittest.TestCase):
    def setUp(self):
        from selah import Reader, Gtk, Gio
        from test_experience import settle
        from art import theme_path

        self.settle = settle
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, HOME=home, XDG_DATA_HOME=home+'/data',
                                     XDG_CONFIG_HOME=home+'/config'))
        self.colors = theme_path()
        self.colors.parent.mkdir(parents=True, exist_ok=True)
        self.errors = []
        self.enterContext(patch.object(sys, 'excepthook', lambda t, e, tb: self.errors.append(e)))
        self.addCleanup(self.assertEqual, self.errors, [])
        self.app = Gtk.Application(application_id='org.selah.Soak.' + self._testMethodName,
                                   flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.app.register(None)
        r = self.r = Reader(self.app)
        self.addCleanup(r.bible.db.close)
        self.addCleanup(r.lib.close)
        self.addCleanup(r.window.destroy)
        r.window.present()
        settle(450)

    def key(self, key, delay=390):
        args = ['-k', key] if key in ('Return', 'Escape') else ['-d', '20', key]
        with subprocess.Popen(['wtype', '-s', '45', *args, '-s', '50']) as proc:
            self.settle(delay)
            self.assertEqual(proc.wait(timeout=5), 0)
        self.assertFalse(self.errors, self.errors)

    def reader_focus(self):
        from selah import Gtk
        r = self.r
        self.assertFalse(r.side.get_visible() or r.omni or r.overture.get_visible())
        self.assertFalse(r.intro_timer)
        focus = r.window.get_focus()
        self.assertIsNotNone(focus)
        self.assertTrue(focus.get_mapped())
        self.assertNotIsInstance(focus, (Gtk.Entry, Gtk.Text, Gtk.TextView))
        self.assertFalse(focus.is_ancestor(r.side))

    def test_first_launch_and_modes(self):
        r = self.r
        self.assertEqual(r.place, ('John', 1, 1))
        self.assertTrue(r.banner.get_mapped() and r.hints.get_mapped())
        self.assertEqual(r.banner.get_height(), 210)
        self.assertFalse(r.side.get_visible() or r.omni or r.overture.get_visible())
        for mode in (1, 2, 3, 4):
            self.key(str(mode))
            self.assertEqual(r.mode, mode)
            self.key('Escape')
            self.assertEqual(r.mode, 1)
            self.reader_focus()

    def check_width(self, widget):
        from selah import Gtk
        if not widget.get_mapped():
            return
        if isinstance(widget, Gtk.ScrolledWindow):
            adj = widget.get_hadjustment()
            self.assertLessEqual(adj.get_upper(), adj.get_page_size() + 1)
        for child in widget:
            self.check_width(child)

    def test_linen_ambient_margins(self):
        r = self.r
        r.save("theme", "Linen")
        r.reload_theme()
        with patch.object(r.overture, "set_draw_func") as draw:
            r.play_plate_ambient(*r.place)
        for width, margin in ((1100, 24), (621, 18)):
            image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, 800)
            draw.call_args.args[0](r.overture, cairo.Context(image), width, 800)
            data = bytes(image.get_data())
            stride = image.get_stride()
            edge = margin * 4
            self.assertTrue(any(data))
            for i in range(0, len(data), stride):
                self.assertEqual(data[i:i + edge], bytes(edge))
                self.assertEqual(data[i + stride - edge:i + stride], bytes(edge))
        r.skip_intro()

    def test_edition_preview_header(self):
        self.key("t", 500)
        ref = self.r.edition_preview_ref
        self.assertEqual(ref.get_layout().get_line_count(), 1)
        self.assertFalse(ref.get_wrap())
        preview = self.r.edition_preview_scroll
        self.assertEqual(preview.get_min_content_height(), 108)
        self.assertEqual(preview.get_max_content_height(), 108)
        if self.r.edition_preview_label.get_layout().get_line_count() <= 3:
            adj = preview.get_vadjustment()
            self.assertLessEqual(adj.get_upper(), adj.get_page_size())
        self.key("Escape")

    def test_panels_and_reload(self):
        from selah import Gtk
        r = self.r

        def labels(widget):
            if isinstance(widget, Gtk.Label) and widget.get_mapped():
                yield widget
            for child in widget:
                yield from labels(child)

        for theme in ('Vespers', 'Linen'):
            r.save('theme', theme)
            r.reload_theme()
            self.settle(400)
            for key, title in [('g', 'Contents'), ('t', 'Edition Deck'), ('s', 'Words'),
                               ('/', None), ('o', None), ('library', 'My library'),
                               ('settings', 'Settings'), ('?', 'Shortcuts')]:
                with self.subTest(theme=theme, panel=key):
                    if key == 'library':
                        self.key('/')
                        self.key(':library')
                        self.key('Return')
                    elif key == 'settings':
                        self.assertTrue(r.settings_button.grab_focus())
                        self.key('Return')
                    else:
                        self.key(key)
                    if title:
                        self.assertTrue(r.side.get_mapped())
                        self.assertIn(title, [label.get_text() for label in labels(r.side)])
                        self.assertLessEqual(r.side.get_width(), r.window.get_width())
                        self.check_width(r.side)
                    elif key == '/':
                        self.assertTrue(r.omni)
                    else:
                        self.assertTrue(r.overture.get_mapped())
                    if key == 't':
                        for name in ('BLIND TEST', 'PACKS', 'EDITIONS'):
                            tab = next(label for label in labels(r.side) if label.get_text() == name)
                            self.assertTrue(tab.get_ancestor(Gtk.Button).grab_focus())
                            self.key('Return')
                            self.check_width(r.side)
                    timer = r.intro_timer
                    with patch.object(r.overture, 'remove_tick_callback',
                                      wraps=r.overture.remove_tick_callback) as removed:
                        self.key('Escape')
                        if timer:
                            removed.assert_called_once_with(timer)
                    self.reader_focus()
                    self.assertFalse(r.drawer.get_child_revealed())
                    self.key('j')
                    self.assertEqual(r.place[2], 2)
                    self.key('k')
                    self.assertEqual(r.place[2], 1)
        r.save('theme', 'Omarchy')
        r.reload_theme()
        self.colors.write_text('background = "#152438"\nforeground = "#f1eee4"\n')
        self.settle(650)
        self.assertEqual(r.palette[0], '152438')
        self.assertFalse(r.theme_timer)

    def test_rapid_turns(self):
        def rss_kib():
            return int(Path('/proc/self/status').read_text().split('VmRSS:')[1].split()[0])

        r = self.r
        r.go('Genesis', 1, 1)
        self.settle(700)
        before = rss_kib()
        for key, chapter in [('l', 43), ('h', 1)]:
            old = r.banner
            self.key(key * 42, 2500)
            self.assertEqual(r.place[:2], ('Genesis', chapter))
            self.assertFalse(old.live)
            self.key('j' * 10, 650)
            self.assertEqual(r.place[2], 11)
            self.key('k' * 10, 650)
            self.assertEqual(r.place[2], 1)
            self.assertLess(rss_kib() - before, 96 * 1024)
