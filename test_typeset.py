from engine import Bible
import unittest,importlib.util
class Layout(unittest.TestCase):
    def test_red_letters(self):
        from typeset import speech,spans
        self.assertEqual(spans(r'He said, \wj “Hello.”\wj*','He said, “Hello.”'),[(9,17)])
        self.assertFalse(spans(r'He said, \wj “Hello.”\wj*','Someone said, “Hello.”'))
        self.assertEqual(spans(r'\wj great \+add is\+add* your reward\wj*','great [is] your reward'),[(0,len('great [is] your reward'))])
        self.assertFalse(spans(r'\wj Hello','Hello'))
        b=Bible();self.addCleanup(b.db.close)
        for ed in ('WEB','KJV'):
            verses=dict(b.chapter(ed,'John',3));hits=speech(ed,'John',3,verses)
            self.assertNotIn(1,hits);self.assertNotIn(2,hits)
            for v in (3,16):
                marked=''.join(verses[v][i:j] for i,j in hits[v]);self.assertNotIn('Jesus answered',marked);self.assertIn('God',marked)
            verses[3]='changed';self.assertNotIn(3,speech(ed,'John',3,verses))
        self.assertFalse(speech('BSB','John',3,verses))
    def test_scripture(self):
        self.assertIsNotNone(importlib.util.find_spec('typeset'))
        from typeset import formatting
        b=Bible();self.addCleanup(b.db.close)
        headings,breaks=formatting('BSB','Psalms',1)
        self.assertEqual(headings[1],'The Two Paths')
        self.assertIn(1,breaks)
        self.assertEqual(formatting('KJV','Psalms',1),({},{}))
        for book in b.books('BSB'):
            for c in range(1,b.chapters('BSB',book)+1):
                lines=dict(b.chapter('BSB',book,c));head,br=formatting('BSB',book,c)
                for n,text in br.items():self.assertEqual(' '.join(text.split()),' '.join(lines[n].split()))
