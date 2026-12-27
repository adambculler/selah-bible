import unittest,importlib.util
class Study(unittest.TestCase):
    def test_linked_span(self):
        import study
        from engine import Bible
        bible=Bible();self.addCleanup(bible.db.close)
        ref='Ephesians 4:32–5:1'
        self.assertIn(ref,study.references('Matthew',5,7))
        self.assertEqual(study.sections(bible,'BSB',ref),['Ephesians 4:32','Ephesians 5:1'])
        self.assertEqual(study.sections(bible,'BSB','Deuteronomy 5:32–6:3'),['Deuteronomy 5:32–33','Deuteronomy 6:1–3'])
        self.assertEqual(study.sections(bible,'BSB','Ephesians 5:1–4:32'),[])
        self.assertEqual(study.sections(bible,'BSB','2 Chronicles 36:22–Ezra 1:3'),['2 Chronicles 36:22–23','Ezra 1:1–3'])
        self.assertEqual(study.sections(bible,'BSB','John 1:1–3'),['John 1:1–3'])
        self.assertEqual(study.sections(bible,'BSB','Ephesians 4:32–5:99'),[])
    def test_original(self):
        self.assertIsNotNone(importlib.util.find_spec('study'))
        import study
        self.assertIn('א',study.original('Genesis',1,1))
        self.assertIn('λ',study.original('John',1,1))
        self.assertTrue(study.original('1 Samuel',1,1))
        self.assertTrue(study.original('3 John',1,1))
        self.assertTrue(study.references('John',3,16))
        self.assertIn('John 1:1–3',study.references('Genesis',1,1))
        self.assertEqual(study.references('John',99,1),[])
