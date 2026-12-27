"""Offline study features: root projection, Biblical Threads, OT echoes.

Pure-module coverage only — no GTK, no display required.
"""

import unittest

import echoes
import roots
import threads
from engine import Bible, BOOKS


class RootProjectionTests(unittest.TestCase):
    def test_g25_counts_match_spec(self):
        proj = roots.projection("G25")
        self.assertTrue(proj)
        self.assertEqual(roots.totals("G25"), (143, 22))
        # John and 1 John light up (G25 occurs heavily in John 13-14).
        self.assertIn(("John", 14), proj)
        self.assertIn(("1 John", 3), proj)

    def test_h2617_psalms_strong(self):
        proj = roots.projection("H2617")
        psalms = {c: n for (b, c), n in proj.items() if b == "Psalms"}
        self.assertTrue(psalms, "chesed should occur throughout Psalms")
        self.assertGreater(sum(psalms.values()), 40)

    def test_telemetry_format(self):
        text = roots.telemetry("G25")
        self.assertIn("ROOT SKY // G25", text)
        self.assertIn("143× across 22 books", text)
        self.assertIn("[ESC CLEAR]", text)

    def test_unknown_code_is_empty(self):
        self.assertEqual(roots.projection("G99999"), {})
        self.assertEqual(roots.totals("G99999"), (0, 0))


class BiblicalThreadTests(unittest.TestCase):
    def test_eight_threads(self):
        self.assertEqual(len(threads.THREADS), 8)

    def test_thread_shapes(self):
        for name, stops in threads.THREADS:
            with self.subTest(thread=name):
                self.assertTrue(6 <= len(stops) <= 10)
                for ref, note in stops:
                    self.assertTrue(ref)
                    self.assertTrue(note)
                    self.assertIsNotNone(threads.parse_ref(ref), ref)

    def test_all_stops_resolve_in_scripture_db(self):
        bible = Bible()
        for name, _stops in threads.THREADS:
            with self.subTest(thread=name):
                resolved = threads.resolve(bible, "BSB", name)
                self.assertEqual(len(resolved), len(dict(threads.THREADS)[name]))
                for b, c, v, _note, text in resolved:
                    self.assertTrue(text.strip(), f"{name} stop {b} {c}:{v} has no text")


class EchoTests(unittest.TestCase):
    def test_john_1_1_echoes_genesis(self):
        echo = echoes.best_echo("John", 1, 1)
        self.assertIsNotNone(echo)
        self.assertEqual((echo["book"], echo["chapter"]), ("Genesis", 1))
        self.assertGreaterEqual(echo["votes"], 40)

    def test_ot_verses_have_no_echo(self):
        self.assertIsNone(echoes.best_echo("Genesis", 1, 1))

    def test_echo_shape(self):
        echo = echoes.best_echo("John", 1, 1)
        self.assertIn("label", echo)
        self.assertIn("verse", echo)
        self.assertLess(BOOKS.index(echo["book"]), 39)


if __name__ == "__main__":
    unittest.main()
