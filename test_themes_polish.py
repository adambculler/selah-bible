"""Run under the private Wayland harness; never switch the desktop theme."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cairo
import art
import theme


# Portable Omarchy semantic samples. rose-pine is Dawn; Gruvbox Light simulated.
FIELDS = 'background foreground light_foreground accent lighter_background red yellow green cyan'.split()
SAMPLES = {
    'tokyo-night': '1a1b26 a9b1d6 b4bee6 7aa2f7 24283b f7768e e0af68 9ece6a 449dab',
    'gruvbox': '282828 d4be98 bdae93 7daea3 3c3836 ea6962 d8a657 a9b665 89b482',
    'nord': '2e3440 d8dee9 adb5c4 81a1c1 3b4252 bf616a ebcb8b a3be8c 88c0d0',
    'catppuccin-latte': 'eff1f5 4c4f69 5c5f77 1e66f5 dce0e8 d20f39 df8e1d 40a02b 179299',
    'rose-pine': 'faf4ed 575279 6e6a86 56949f f2e9e1 b4637a ea9d34 286983 d7827e',
    'gruvbox-light': 'fbf1c7 3c3836 7c6f64 076678 ebdbb2 9d0006 b57614 79740e 427b58',
}


def styles():
    for name in ('Vespers', 'Linen', *SAMPLES):
        native = dict(zip(FIELDS, SAMPLES.get(name, '').split()))
        reader = theme.Theme()
        reader.get = lambda key, default: ('Omarchy' if native else name) if key == 'theme' else default
        reader.radius = 0 if name in ('Linen', 'nord') else 8
        reader.css = theme.Gtk.CssProvider()
        errors = []
        reader.css.connect('parsing-error', lambda _, section, error: errors.append(str(error)))
        with patch.object(theme, 'semantics', return_value=native):
            reader.apply_style()
        yield name, reader, errors


class ThemePolish(unittest.TestCase):
    def setUp(self):
        self.addCleanup(theme.COLORS.update, theme.COLORS.copy())

    def test_css_and_controls(self):
        for name, reader, errors in styles():
            with self.subTest(theme=name):
                self.assertEqual(errors, [])
                s = reader.surfaces
                # Badges and rows use ink, gauges/search use quiet, and
                # numbers, eyebrows, current and hover use accent.
                levels = [s[k] for k in ('canvas', 'panel', 'card', 'active')]
                levels.append(reader.palette[4])
                for key in ('ink', 'quiet', 'accent'):
                    self.assertGreaterEqual(min(art.contrast(s[key], bg) for bg in levels), 4.5, key)
                self.assertNotEqual(s['accent'], s['ink'])
                for tone in (*art.spectrum(reader.palette), s['glow_border']):
                    self.assertGreaterEqual(min(art.contrast(tone, bg) for bg in levels), 3, tone)

    def test_highlighted_text(self):
        for name, reader, _ in styles():
            with self.subTest(theme=name):
                s = reader.surfaces
                # Pango span, strongest Ink stroke, and selected verse.
                papers = [theme.mix(s['canvas'], c, a) for c in theme.COLORS.values()
                          for a in (14500 / 65535, 0.33)]
                papers.append(theme.mix(s['canvas'], s['accent'], 6500 / 65535))
                for color in (s['ink'], reader.red, s['accent']):
                    self.assertGreaterEqual(min(art.contrast(color, bg) for bg in papers), 4.5, color)
                self.assertGreaterEqual(art.contrast(reader.palette[3], s['canvas']), 3)

    def test_gear_grid(self):
        for name in ('Vespers', 'Linen'):
            r, g, b = art.rgb(art.palettes[name][1])
            tone = SimpleNamespace(red=r, green=g, blue=b, alpha=1)
            area = SimpleNamespace(get_color=lambda: tone)
            for scale in (1, 2):
                with self.subTest(theme=name, scale=scale):
                    side = 14 * scale
                    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, side, side)
                    image.set_device_scale(scale, scale)
                    art.gear(area, cairo.Context(image), 14, 14)
                    pixels = memoryview(image.get_data()).cast('I')
                    self.assertEqual(pixels[(side + 1) * (side // 2)], 0)
                    self.assertEqual([v >> 24 for v in pixels[:side]],
                                     [0] * (6 * scale) + [255] * (2 * scale) + [0] * (6 * scale))

    def test_panel_fades_into_its_parent(self):
        for name in ('Vespers', 'Linen'):
            with self.subTest(theme=name):
                image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 56)
                ctx = cairo.Context(image)
                art.panel_art(ctx, 360, 56, art.palettes[name], 'Translations')
                pixels = memoryview(image.get_data()).cast('I')
                self.assertGreater(max(pixels) >> 24, 90)
                self.assertLess(max(pixels[-360:]) >> 24, 8)
