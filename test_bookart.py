import ast
import hashlib
import statistics
import time
import unittest

import cairo

from art import palettes, rgb

PILOT = ["Genesis", "Exodus", "Psalms", "Ezekiel", "John", "Revelation"]
SPECIAL = [("Genesis", 1), ("Genesis", 3), ("Exodus", 3), ("Exodus", 14),
           ("Psalms", 1), ("Psalms", 23), ("Ezekiel", 1), ("Ezekiel", 10),
           ("John", 1), ("John", 15), ("Revelation", 1), ("Revelation", 22)]


def render(book, chapter, p, w=900, h=150, t=4.0):
    import bookart

    sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    assert bookart.render_book(cairo.Context(sheet), w, h, p, t, book, chapter)
    sheet.flush()
    return sheet


def data_of(sheet):
    return bytes(sheet.get_data())


class BookArt(unittest.TestCase):
    def test_pilot_books_present(self):
        import bookart

        for book in PILOT:
            self.assertTrue(bookart.has_book_art(book), book)

    def test_distinct_compositions(self):
        seen = {hashlib.sha256(data_of(render(b, 1, palettes["Vespers"]))).digest()
                for b in PILOT}
        self.assertEqual(len(seen), len(PILOT))

    def test_chapter_variation_deterministic(self):
        p = palettes["Vespers"]
        self.assertNotEqual(data_of(render("Psalms", 1, p)), data_of(render("Psalms", 23, p)))
        self.assertEqual(data_of(render("John", 1, p)), data_of(render("John", 1, p)))
        self.assertNotEqual(data_of(render("Revelation", 1, p)),
                            data_of(render("Revelation", 22, p)))

    def test_sizes_and_themes(self):
        for name in ("Vespers", "Linen"):
            for w, h in ((420, 150), (1400, 150), (900, 120)):
                for book in PILOT:
                    self.assertGreater(len(set(data_of(render(book, 2, palettes[name], w, h))[0::4])), 3,
                                      (book, w, h, name))

    def test_unknown_book_falls_back(self):
        import bookart

        self.assertFalse(bookart.has_book_art("Ruth"))
        sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 150)
        self.assertFalse(bookart.render_book(cairo.Context(sheet), 400, 150,
                                             palettes["Vespers"], 4.0, "Ruth", 1))

    # --- QA gate 1: zero-tofu (static audit of every string literal) ---
    def test_zero_tofu_gate(self):
        import bookart

        src = open(bookart.__file__).read()
        tree = ast.parse(src)
        bad = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("cell",):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        extra = set(arg.value) - bookart.SAFE_GLYPHS
                        if extra:
                            bad.append((node.lineno, sorted(extra)))
            # any remaining show_text call must draw only allowlisted text
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "show_text":
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    extra = set(node.args[0].value) - bookart.SAFE_GLYPHS
                    if extra:
                        bad.append((node.lineno, sorted(extra)))
        self.assertEqual(bad, [])

    # --- QA gate 2: seamless bottom edge on Vespers + Linen ---
    def test_no_block_glyphs(self):
        import bookart
        # Promise 10x: fine glyphs only — no ░▒▓█ bricks anywhere.
        for ch in "░▒▓█":
            self.assertNotIn(ch, bookart.SAFE_GLYPHS)

    def test_frame_time(self):
        import bookart
        # Dynamic layer only (plates warmed): median < 10ms at 900x150.
        for book, chapter in SPECIAL:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 150)
            bookart.render_book(cairo.Context(surf), 900, 150, palettes["Vespers"], 0.0, book, chapter)
            times = []
            for _ in range(5):
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 150)
                t0 = time.perf_counter()
                bookart.render_book(cairo.Context(surf), 900, 150, palettes["Vespers"], 1.0, book, chapter)
                times.append((time.perf_counter() - t0) * 1000)
            self.assertLess(statistics.median(times), 10.0,
                            f"{book} {chapter}: median {statistics.median(times):.1f}ms")

    def test_bottom_feather_seamless(self):
        import bookart

        for name in ("Vespers", "Linen"):
            p = palettes[name]
            want = tuple(round(c * 255) for c in rgb(p[0]))
            for book, ch in SPECIAL:
                sheet = render(book, ch, p)
                stride = sheet.get_stride()
                row = sheet.get_data()[(150 - 1) * stride:(150) * stride]
                for x in range(20):
                    px = row[int(x * 900 / 20) * 4:int(x * 900 / 20) * 4 + 3]
                    got = px[2], px[1], px[0]  # BGRA -> RGB
                    self.assertLessEqual(max(abs(g - w) for g, w in zip(got, want)), 8,
                                         (name, book, ch, x, got, want))

    # --- QA gate 3: chapter-variation pairs distinct ---
    def test_chapter_variation_pairs(self):
        p = palettes["Vespers"]
        for a, b in [(("Exodus", 3), ("Exodus", 14)), (("Psalms", 1), ("Psalms", 23)),
                     (("John", 1), ("John", 15)), (("Revelation", 1), ("Revelation", 22))]:
            self.assertNotEqual(hashlib.sha256(data_of(render(*a, p))).hexdigest(),
                                hashlib.sha256(data_of(render(*b, p))).hexdigest(), (a, b))


if __name__ == "__main__":
    unittest.main()
