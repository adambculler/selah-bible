import unittest, importlib.util
class Scripture(unittest.TestCase):
    def test_integrity(self):
        self.assertIsNotNone(importlib.util.find_spec('engine'))
        from engine import Bible
        bible=Bible()
        self.addCleanup(bible.db.close)
        for ed in ['BSB','KJV','BBE','WEB']:
            self.assertEqual(len(bible.books(ed)),66)
            self.assertEqual(bible.chapters(ed,'Psalms'),150)
            self.assertEqual(bible.resolve(ed,'Jn 3:16'),('John',3,16))
            self.assertEqual(bible.resolve(ed,'1 John 1:2'),('1 John',1,2))
            self.assertIsNone(bible.resolve(ed,'John 99:2'))
            self.assertTrue(bible.search(ed,'God'))
            self.assertFalse(bible.search(ed,'" *'))
            self.assertIn('God',dict(bible.chapter(ed,'Genesis',1))[1])
            self.assertTrue(dict(bible.chapter(ed,'Revelation',22))[21])
