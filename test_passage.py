import unittest
from engine import Bible
class Passage(unittest.TestCase):
    def test_search_modes(self):
        b=Bible();self.addCleanup(b.db.close)
        self.assertTrue(hasattr(b,'results'))
        mode,first,more=b.results('BSB','love');self.assertEqual(mode,'Phrase');self.assertTrue(more)
        self.assertTrue(set(first).isdisjoint(b.results('BSB','love',offset=24)[1]))
        self.assertEqual(b.results('BSB','God loved world')[0],'All words')
        self.assertEqual(b.results('BSB','John 87:3')[0],'Check the reference')
        self.assertFalse(b.results('BSB','"God loved world"')[1])
    def test_paste(self):
        b=Bible();self.addCleanup(b.db.close)
        for q in ['love'+' '*10000+'unfound','love '*100,'a'*300]:
            self.assertEqual(b.results('BSB',q),('Shorten your search',[],False))
    def test_ranges(self):
        b=Bible();self.addCleanup(b.db.close)
        self.assertTrue(hasattr(b,'passage'))
        for q in ['John 3:16–18','Jn 3:16-18','JOHN 3:16 — 18']:
            self.assertEqual(b.passage('BSB',q),('John',3,16,18))
        self.assertEqual(b.passage('BSB','Psalm 23'),('Psalms',23,1,1))
        for q in ['Jn 3:1-999','John 3:5-2','John 3-5','John 98:2','9'*10000]:self.assertIsNone(b.passage('BSB',q))
        self.assertTrue(b.search('BSB','God loved world'))
        self.assertFalse(b.search('BSB','_'*4000))
