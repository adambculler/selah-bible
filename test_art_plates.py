import hashlib
import sqlite3
import time
import unittest
import zlib
from pathlib import Path

import cairo

import plate_renderer
from art import palettes

ROOT = Path(__file__).resolve().parent


class PlateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect(str(plate_renderer.DB_PATH))
        cls.addClassCleanup(cls.conn.close)
        cls.keys = [r[0] for r in cls.conn.execute("select key from plates order by key")]
        cls.dark = palettes["Vespers"]
        cls.light = palettes["Linen"]

    def test_fire_tags_require_minimum_plate_wide_count(self):
        expected = {
            'exodus-3': True,
            'leviticus-6': True,
            'leviticus-9': True,
            'exodus-13': True,
            'numbers-30': False,
            'exodus-38': False,
            'deuteronomy-19': False,
            'numbers-5': False,
        }
        available = set(plate_renderer.keys())
        self.assertIn('exodus-3', available)
        for key, has_fire in expected.items():
            if key not in available:
                continue
            with self.subTest(key=key):
                plate = plate_renderer.get_plate(key)
                self.assertIs(plate[3].has_fire, has_fire)
                payload = zlib.decompress(plate[3].payload)
                self.assertEqual(len(payload) % 6, 0)
                for offset in range(0, len(payload), 6):
                    slot, tag = payload[offset + 3], payload[offset + 5]
                    self.assertFalse(slot == 4 and tag == 1)

    def test_lazy_lookup(self):
        plate_renderer.get_plate.cache_clear()
        self.assertEqual(plate_renderer.keys(), set(self.keys))
        self.assertEqual(plate_renderer.get_plate.cache_info().currsize, 0)
        self.assertEqual(plate_renderer.get_plate.cache_info().maxsize, 32)
        times = []
        for key in self.keys[:40]:
            start = time.perf_counter()
            plate_renderer.get_plate(key)
            times.append(time.perf_counter() - start)
        self.assertEqual(plate_renderer.get_plate.cache_info().currsize, 32)
        self.assertLess(sorted(times)[20], .001)

    def test_all_keys_resolve(self):
        import bookart
        self.assertTrue(100 <= len(self.keys) <= 1189)
        self.assertLessEqual(plate_renderer.DB_PATH.stat().st_size, 14_000_000)
        self.assertEqual(self.conn.execute('pragma integrity_check').fetchone(), ('ok',))
        masters = ROOT / 'private-source/art-masters'
        if masters.is_dir():
            self.assertEqual(set(self.keys), {p.stem for p in masters.glob('*.png')})
        for key in self.keys:
            cols, rows, glows, payload, sha = self.conn.execute(
                "select cols, rows, glows, payload, sha256 from plates where key=?", (key,)
            ).fetchone()
            raw = zlib.decompress(payload)
            self.assertEqual(len(raw) % 6, 0, key)
            self.assertTrue(sha and len(sha) == 64, key)  # stored digest present
            # Direct DB-backed lookup via the stored key:
            self.assertLessEqual(len(payload)+len(glows), 25000)
            if masters.is_dir():
                self.assertEqual(sha, hashlib.sha256((masters/(key+'.png')).read_bytes()).hexdigest())
            cols2, rows2, glows2, cells = plate_renderer.get_plate(key)
            self.assertEqual((cols, rows), (cols2, rows2))
            self.assertGreater(len(cells), 0)
            for cell in cells:
                self.assertIn(chr(cell[2]), bookart.SAFE_GLYPHS)
                self.assertIn(cell[5], (0, 1, 2, 3), key)
                self.assertIn(cell[3], range(8), key)

    def test_key_lookup_fallbacks(self):
        self.assertEqual(plate_renderer.slug("1 Kings", 18), "1-kings-18")
        self.assertEqual(plate_renderer.slug("Song of Solomon", 1), "song-of-solomon-1")
        self.assertEqual(plate_renderer.resolve("Exodus", 14), "exodus-14")
        self.assertEqual(plate_renderer.resolve("Jonah", 3), "jonah-3" if "jonah-3" in self.keys else "jonah-1")
        self.assertEqual(plate_renderer.resolve("Obadiah", 2), "obadiah-1")  # ch1 fallback
        self.assertIsNone(plate_renderer.resolve_exact("Obadiah", 2))

    def _render_hash(self, palette, motion, t=1.0):
        surface = plate_renderer.render_surface("Exodus", 14, 480, 210, palette, t=t, motion=motion)
        return hashlib.sha256(bytes(surface.get_data())).hexdigest()

    def test_dark_and_light_render(self):
        for palette in (self.dark, self.light):
            surface = plate_renderer.render_surface("Exodus", 14, 480, 210, palette)
            self.assertEqual((surface.get_width(), surface.get_height()), (480, 210))
            self.assertNotEqual(self._render_hash(palette, False), hashlib.sha256(b"").hexdigest())

    def test_motion_off_deterministic(self):
        self.assertEqual(self._render_hash(self.dark, False), self._render_hash(self.dark, False))
        self.assertEqual(self._render_hash(self.light, False), self._render_hash(self.light, False))

    def test_cached_frame_under_3ms(self):
        plate_renderer.render_surface("Exodus", 14, 480, 210, self.dark)  # warm cache
        times = []
        for _ in range(20):
            start = time.perf_counter()
            plate_renderer.render_surface("Exodus", 14, 480, 210, self.dark)
            times.append(time.perf_counter() - start)
        times.sort()
        self.assertLess(times[len(times) // 2], 0.003, f"median {times[len(times)//2]*1000:.2f}ms")

    def test_slot_colors_are_semantic(self):
        from art import palettes, spectrum, rgb
        v = palettes["Vespers"]
        sp = spectrum(v)
        self.assertEqual(plate_renderer._slot_color(v, 4), rgb(sp[2]))  # gold
        self.assertEqual(plate_renderer._slot_color(v, 6), rgb(sp[4]))  # cyan
        self.assertEqual(plate_renderer._slot_color(v, 5), rgb(sp[5]))  # cool deep
        self.assertEqual(plate_renderer._slot_color(v, 7), rgb(sp[3]))  # emerald
        self.assertEqual(plate_renderer._slot_color(v, 2), rgb(v[1]))  # bright
        self.assertEqual(plate_renderer._slot_color(v, 1), rgb(v[2]))  # mid
        # Light themes resolve slots from Vespers, not dark paper inks.
        self.assertEqual(
            plate_renderer._slot_color(palettes["Linen"], 4),
            plate_renderer._slot_color(v, 4),
        )

    def test_linen_card_uses_compiled_plate(self):
        import delights
        from art import palettes

        class FakeReader:
            place = ("Exodus", 14, 14)
            palette = palettes["Linen"]

            def citation(self):
                return "And it came to pass, that when the LORD brought the children of Israel forth out of the land of Egypt\n— Exodus 14:14 · KJV"

        import delights

        with_plate = delights.png(FakeReader(), ornament=True, style="Illuminated Linen", plate=True)
        without = delights.png(FakeReader(), ornament=True, style="Illuminated Linen", plate=False)
        self.assertTrue(with_plate.startswith(b"\x89PNG"))
        self.assertNotEqual(with_plate, without)

    def test_middle_chapter_and_horizon(self):
        self.assertEqual(plate_renderer.resolve("Genesis", 7), "genesis-7" if "genesis-7" in self.keys else "genesis-1")
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 48)
        self.assertTrue(plate_renderer.horizon(cairo.Context(surface), 900, 48, self.dark, "Genesis"))

    def test_animated_frame(self):
        import statistics
        for palette in (self.dark, self.light):
            times = []
            for i in range(31):
                start = time.perf_counter()
                plate_renderer.render_surface('Exodus',14,900,220,palette,t=1+i/30,motion=True)
                times.append(time.perf_counter()-start)
            self.assertLess(statistics.median(times[1:]), .003)

    def test_card_png_with_plate(self):
        import delights
        from art import palettes

        class FakeReader:
            place = ("Exodus", 14, 5)
            ed = "KJV"
            palette = self.dark

            def citation(self):
                return "Exodus 14:5\n— KJV"

        data = delights.png(FakeReader(), ornament=True, plate=True)
        self.assertGreater(len(data), 1000)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
