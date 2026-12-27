import unittest, importlib.util, cairo
from engine import Bible


class Resources(unittest.TestCase):
    def test_source_inventory(self):
        import json, stage

        self.assertIn("sources.json", stage.FILES)
        records = json.loads((stage.ROOT / "sources.json").read_text())
        self.assertEqual(len(records), 29)
        self.assertTrue(
            {
                "geo/ne_10m_" + name + ".geojson"
                for name in ("land", "lakes", "rivers_lake_centerlines")
            }
            <= {row["file"] for row in records}
        )
        self.assertEqual(len({row["url"] for row in records}), len(records))
        for row in records:
            self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(row["url"].startswith("https://"))
            self.assertTrue(row["terms"])
            self.assertGreater(row["bytes"], 0)
            path = stage.ROOT / row["file"]
            if path.exists():
                self.assertEqual(stage.hashfile(path), row["sha256"])

    def test_pronunciation(self):
        import words
        from unittest.mock import patch

        self.assertEqual(
            words.pronunciation("G25", words.definition("G25")), "ag-ap-ah'-o"
        )
        self.assertEqual(
            words.pronunciation("G3056", words.definition("G3056")), "log'-os"
        )
        self.assertEqual(
            words.pronunciation("H430", words.definition("H430")), "el-o-heem'"
        )
        self.assertFalse(words.pronunciation("G1", words.definition("G1")))
        self.assertFalse(words.pronunciation("G25", words.definition("G3056")))
        self.assertFalse(words.pronunciation("", {}))
        with patch.object(words, "guides", return_value={}):
            self.assertFalse(words.pronunciation("G25", words.definition("G25")))

    def test_words(self):
        self.assertIsNotNone(importlib.util.find_spec("words"))
        import words

        for book, c, v, key in [
            ("Genesis", 1, 1, "H430"),
            ("Daniel", 2, 4, "H4430"),
            ("Daniel", 2, 4, "H4428"),
            ("John", 3, 16, "G25"),
        ]:
            self.assertIn(key, [x["code"] for x in words.rows(book, c, v)])
        self.assertTrue(words.definition("G25"))
        self.assertIn("John 3:16", words.uses("G25"))
        self.assertFalse(words.rows("John", 88, 1))

    def test_henry_sections(self):
        import reference as ref

        for book, c, v, start, heading in [
            ("Isaiah", 58, 2, 1, "Verse 1 ,2"),
            ("Ecclesiastes", 4, 8, 7, "Verse 7 ,8"),
            ("Matthew", 13, 43, 24, "Verses 24-30"),
        ]:
            body = ref.comment(book, c, v)
            self.assertIn(heading, body)
            self.assertEqual(body, ref.comment(book, c, start))
            self.assertNotIn("Chapter context only", body)
        self.assertNotEqual(
            ref.comment("Matthew", 13, 31), ref.comment("Matthew", 13, 36)
        )
        for book, c, v in [
            ("Leviticus", 19, 18),
            ("Psalms", 108, 3),
            ("John", 3, 16),
            ("1 Chronicles", 2, 4),
        ]:
            self.assertTrue(
                ref.comment(book, c, v).startswith("Chapter context only"), book
            )
        self.assertFalse(ref.comment("John", 3, 99))
        self.assertIsNone(
            ref.echo(
                "The priests and the Levites",
                "The priests and the Levites.",
                ["These were the priests and the Levites."],
            )
        )
        self.assertEqual(
            ref.present("Verses 24-30    , 36-43 This parable."),
            "Verses 24–30, 36–43\n\nThis parable.",
        )
        self.assertEqual(
            ref.present(
                "Chapter 3\n    Chapter Outline\n     First.(1-21)    Next.(22-36)    Verses 1-8    Nicodemus."
            ),
            "Chapter 3\nChapter Outline\nFirst. (1-21)\nNext. (22-36)\n\nVerses 1–8\n\nNicodemus.",
        )
        self.assertEqual(ref.echo("The light in the world", "No match here."), None)
        self.assertIsNone(
            ref.echo(
                "God so loved the world",
                "God so loved the world. God so loved the world.",
            )
        )
        self.assertIsNone(ref.echo("God is love", "God is love."))
        self.assertEqual(
            ref.echo(
                "¶ For God so loved the world, that he",
                "Here. God so loved the world; so really, so richly. Next.",
            ),
            "God so loved the world; so really, so richly.",
        )

    def test_damaged_map(self):
        import atlas, json, tempfile
        from pathlib import Path
        from unittest.mock import patch

        point = atlas.load()[0][0]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(atlas, "FILE", Path(folder) / "atlas.json"),
        ):
            self.addCleanup(atlas.load.cache_clear)
            for invalid in [
                dict(point, refs=[["John", 3]]),
                dict(point, x=float("nan")),
                dict(point, name=12),
                dict(point, refs=[["John", 3, -1]]),
            ]:
                atlas.FILE.write_text(json.dumps(dict(points=[invalid])))
                atlas.load.cache_clear()
                self.assertEqual(atlas.load(), ([], []))
            atlas.FILE.write_text(json.dumps(dict(points=[point], coast=[[1]])))
            atlas.load.cache_clear()
            self.assertEqual(atlas.load(), ([point], []))
            self.assertFalse(atlas.available([point]))

    def test_atlas_context(self):
        import atlas

        for b, c, v, place in [
            ("Genesis", 37, 14, "Shechem"),
            ("Genesis", 37, 17, "Dothan"),
            ("Genesis", 35, 6, "Bethel"),
            ("1 Kings", 18, 46, "Jezreel"),
            ("Joshua", 6, 1, "Jericho · OT"),
            ("Luke", 19, 1, "Jericho · NT"),
        ]:
            self.assertIn(place, [p["name"] for p in atlas.match(b, c, v)])
        self.assertIn("Joseph to Dothan", atlas.journeys)
        self.assertIn("Elijah to Jezreel", atlas.journeys)
        self.assertFalse(atlas.match("John", 3, 16))

    def test_atlas(self):
        self.assertIsNotNone(importlib.util.find_spec("atlas"))
        import atlas

        self.assertTrue(
            {"Bethlehem", "Nazareth"}.issubset(
                {p["name"] for p in atlas.match("Luke", 2, 4)}
            )
        )
        self.assertIn("disputed", [p["confidence"] for p in atlas.match("John", 2, 1)])
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 340, 290)
        atlas.draw(cairo.Context(surf), 340, 290, 0)
        self.assertTrue(hasattr(atlas, "journeys"))
        for name, stops in atlas.journeys.items():
            for place, ref in stops:
                book, pos = ref.rsplit(" ", 1)
                ch, v = map(int, pos.split(":"))
                self.assertIn(place, [p["name"] for p in atlas.match(book, ch, v)])
        self.assertLess(atlas.load()[1][0][1], 31.5)
        self.assertGreater(atlas.load()[1][-1][1], 33.8)
        self.assertGreater(len(set(bytes(surf.get_data()))), 10)

    def test_editions(self):
        b = Bible()
        self.addCleanup(b.db.close)
        self.assertGreaterEqual(len(b.editions), 10)
        for ed in b.editions:
            self.assertEqual(sum(b.chapters(ed, x) for x in b.books(ed)), 1189)
            self.assertTrue(b.search(ed, "God"))
            self.assertIn(21, dict(b.chapter(ed, "Revelation", 22)))
            self.assertTrue(b.resolve(ed, "John 3:16"))
