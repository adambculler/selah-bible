import unittest, cairo, importlib.util


class Landscape(unittest.TestCase):
    def test_theme_contrast(self):
        from art import readable, contrast, palettes

        for values in [
            *palettes.values(),
            ("777777",) * 8,
            (
                "111111",
                "ffffff",
                "121212",
                "151515",
                "222222",
                "111111",
                "aaaaaa",
                "ffffff",
            ),
        ]:
            palette = readable(values)
            for text in palette[1:4]:
                for bg in (palette[0], palette[4]):
                    self.assertGreaterEqual(contrast(text, bg), 4.5)

    def test_promise_sequence(self):
        from art import illuminate

        sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 790, 490)

        def frame(t):
            illuminate(cairo.Context(sheet), 790, 490, t)
            return bytes(sheet.get_data())

        start, sky, late, end = map(frame, (0, 0.35, 0.83, 1))
        title = 790 * 4 * 330
        self.assertNotEqual(start[:title], sky[:title])
        self.assertEqual(
            start[title:] == sky[title:], True, "Let the sky appear before the title"
        )
        self.assertNotEqual(
            late[title:] == end[title:], True, "Title should settle last"
        )

    def test_print(self):
        import art

        self.assertTrue(hasattr(art, "illuminate"))
        for w, h in ((400, 750), (1280, 750), (296, 155)):
            sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)

            def frame(t):
                art.illuminate(cairo.Context(sheet), w, h, t)
                return bytes(sheet.get_data())

            self.assertNotEqual(frame(0.25), frame(0.85))
            self.assertEqual(frame(1), frame(1))
            data = frame(1)
            colors = set(zip(data[0::4], data[1::4], data[2::4]))
            for channel in range(3):
                self.assertTrue(
                    any(c[channel] > 160 and c[channel] - min(c) > 45 for c in colors)
                )

    def test_banner_identity(self):
        from art import scene, palettes

        out = cairo.ImageSurface(0, 620, 88)

        def paint(kind):
            scene(cairo.Context(out), 620, 88, palettes["Vespers"], 1, kind)
            return bytes(out.get_data())

        self.assertFalse(paint("Promise") == paint("Dawn"))
        import ui, theme

    def test_sunrise(self):
        self.assertIsNotNone(importlib.util.find_spec("art"))
        from art import scene, palettes

        for theme in palettes:
            for w in (280, 984):
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, 160)
                ctx = cairo.Context(surface)

                def paint(t):
                    scene(ctx, w, 160, palettes[theme], t, "Dawn")
                    return bytes(surface.get_data())

                self.assertNotEqual(paint(0), paint(1))
                self.assertEqual(paint(1), paint(1))
