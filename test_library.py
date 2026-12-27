import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

REF = 'BSB|John|3|16'


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = str(self.root / 'library.db')
        from library import Library
        self.lib = Library(self.path)
        self.addCleanup(self.lib.close)

    def test_navigation_atomic(self):
        db=self.lib;log=[];db._db.set_trace_callback(log.append)
        state={'place':['John',3,16],'edition':'BSB','history':[REF]}
        db.set_many(state)
        self.assertEqual(log.count('COMMIT'),1)
        with self.assertRaises(ValueError):
            db.set_many({'edition':'KJV','history':[float('nan')]})
        self.assertEqual({k:db.get(k) for k in state},state)

    def test_shelves(self):
        db=self.lib;db.mark(REF,note='keep me')
        db.collect(REF,'  Hope  ');db.collect(REF,'hope');db.collect(REF,'Sunday')
        self.assertEqual(db.collections(),{'Hope':[REF],'Sunday':[REF]})
        self.assertTrue(db.lookup(REF)['bookmark'])
        dest=self.root/'shelves.md';db.export(dest);self.assertIn('Hope',dest.read_text())
        file=self.root/'shelves.db';db.backup(file)
        db.collect(REF,'hope',False);self.assertEqual(db.collections(),{'Sunday':[REF]})
        db.mark(REF,bookmark=False);self.assertEqual(db.collections(),{})
        self.assertEqual(db.lookup(REF)['note'],'keep me')
        db.restore(file);self.assertEqual(db.collections()['Hope'],[REF])
        for invalid in ('','  ','a'*61,'a\nb'):
            with self.assertRaises(ValueError):db.collect(REF,invalid)
    def test_valid_json_bad_settings(self):
        import json
        db=self.lib;bad=self.root/'bad.db';db.mark(REF,note='keep')
        for key,value in [('place',{}),('place',['John',True,1]),('history',[{}]),('size','24px'),('width',-20),('font','unknown'),('motion',1),('edition',[]),('collections',{'Hope':['bad']}),('plan:Whole Bible',-1),('viewport',[REF,17,4,'broken']),('viewport',[REF,1,16,10])]:
            with self.subTest(key=key):
                db.backup(bad);src=sqlite3.connect(bad)
                with src:
                    src.execute('delete from marks');src.execute('insert or replace into settings values(?,?)',(key,json.dumps(value)))
                src.close()
                with self.assertRaises(ValueError):db.restore(bad)
                self.assertEqual(db.lookup(REF)['note'],'keep')
    def test_partial_marks(self):
        from library import Library
        empty = dict(color='', note='', bookmark=False)
        self.assertEqual(self.lib.lookup(REF), empty)
        self.lib.mark(REF, color='gold', bookmark=True)
        self.lib.mark(REF, note="God's love — שלום")
        with Library(self.path) as second:
            self.assertEqual(second.entries(), [dict(ref=REF, color='gold',
                             bookmark=True, note="God's love — שלום")])
            second.mark(REF, bookmark=False, color='')
        self.assertEqual(self.lib.lookup(REF), dict(empty, note="God's love — שלום"))
        self.lib.mark(REF, note='')
        self.assertEqual(self.lib.entries(), [])
        self.assertIs(self.lib.lookup(REF)['bookmark'], False)

    def test_snapshot_roundtrip(self):
        from library import Library
        file = self.root / 'snapshot #1.sqlite'
        self.lib.set('resume', REF)
        self.lib.mark(REF, color='blue', bookmark=True, note='faith')
        expected = self.lib.entries()
        self.lib.backup(str(file))
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.lib.set('resume', None)
        self.lib.mark(REF, note='changed')
        self.lib.mark('BSB|John|3|17', bookmark=True)
        self.lib.restore(str(file))
        self.assertEqual(self.lib.entries(), expected)
        with Library(self.path) as reopened:
            self.assertEqual(reopened.get('resume'), REF)
            self.assertEqual(reopened.entries(), expected)
        with self.assertRaises(ValueError):
            self.lib.backup(self.path)

    def test_failed_restore_preserves_live_data(self):
        from library import Library
        self.lib.set('resume', REF)
        self.lib.mark(REF, note='keep')
        bad = self.root / 'broken.db'
        for failure in ['missing', 'corrupt', 'partial', 'invalid json']:
            with self.subTest(failure=failure):
                bad.unlink(missing_ok=True)
                if failure == 'corrupt':
                    bad.write_bytes(b'not a database')
                elif failure in ('partial', 'invalid json'):
                    self.lib.backup(str(bad))
                    db = sqlite3.connect(bad)
                    with db:
                        db.execute("UPDATE settings SET value='{' ")
                        if failure == 'partial':
                            db.execute('DROP TABLE marks')
                    db.close()
                with self.assertRaises((sqlite3.DatabaseError, ValueError, OSError)):
                    self.lib.restore(str(bad))
                if failure == 'missing':
                    self.assertFalse(bad.exists())
                with Library(self.path) as db:
                    self.assertEqual(db.get('resume'), REF)
                    self.assertEqual(db.lookup(REF)['note'], 'keep')

    def test_private_markdown(self):
        dest = self.root / 'notes.md'
        self.lib.set('history', ['not for export'])
        self.lib.export(str(dest))
        self.assertTrue(dest.read_text().startswith('# Selah'))
        self.lib.mark(REF, color='yellow', bookmark=True, note='愛\nSecond line')
        self.lib.export(str(dest))
        text = dest.read_text(encoding='utf-8')
        for item in ['## John 3:16', 'BSB', 'yellow', 'Bookmark', '愛\nSecond line']:
            self.assertIn(item, text)
        self.assertNotIn('not for export', text)
        self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            self.lib.export(self.path)

    def test_private_settings(self):
        from library import Library
        with patch.dict(os.environ, XDG_DATA_HOME=str(self.root)):
            with Library() as db:
                self.assertEqual(db.get('history', []), [])
                db.set('history', [REF, {'scroll': 0}])
                db.set('resume', REF)
                db.set('resume', None)
            with Library() as db:
                self.assertIsNone(db.get('resume', False))
                self.assertEqual(db.get('history'), [REF, {'scroll': 0}])
                self.assertEqual(Path(db.path).parent, self.root / 'selah')
                self.assertEqual(Path(db.path).stat().st_mode & 0o777, 0o600)
                self.assertEqual(Path(db.path).parent.stat().st_mode & 0o777, 0o700)
