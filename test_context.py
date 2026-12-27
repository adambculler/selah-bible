import importlib.util,unittest
class Context(unittest.TestCase):
    def test_trails(self):
        import reference as m
        bible=m.Bible();self.addCleanup(bible.db.close)
        self.assertGreaterEqual(len(m.TRAILS),4)
        for title,items in m.TRAILS.items():
            for term,ref in items:
                self.assertTrue(m.entry(term),term)
                for ed in bible.editions:self.assertTrue(bible.passage(ed,ref),(ed,ref))
    def test_sources(self):
        self.assertIsNotNone(importlib.util.find_spec('reference'))
        import reference as m
        self.assertIn('Moses',m.entry('Aaron'))
        self.assertTrue(m.entry('Jerusalem'))
        self.assertIn('first verse',m.comment('Genesis',1,1).lower())
        self.assertEqual(m.comment('Genesis',1,1),m.comment('Genesis',1,2))
        self.assertIn('love',m.comment('John',3,16).lower())
        self.assertTrue(m.comment('Revelation',22,21))
        self.assertFalse(m.comment('John',99,99))
        self.assertFalse(m.comment('John',3,999))
        self.assertTrue(m.comment('John',3,16).startswith('Chapter context only'))
        self.assertIn('generation or production',m.comment('Genesis',0,0))
        self.assertTrue(m.comment('John',0,0))
