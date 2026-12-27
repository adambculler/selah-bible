import ast
import os
import unittest,tempfile,importlib.util,subprocess,sys,shutil
from pathlib import Path
class Release(unittest.TestCase):
    def test_runtime_inventory(self):
        import stage
        local = {p.stem for p in stage.ROOT.glob('*.py')}
        needed = {'selah', 'cli', 'reading'}
        for path in stage.FILES:
            if not path.endswith('.py'):
                continue
            for node in ast.walk(ast.parse((stage.ROOT / path).read_bytes())):
                if isinstance(node, ast.Import):
                    needed.update(a.name.split('.')[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    needed.add(node.module.split('.')[0])
        self.assertEqual({n + '.py' for n in needed & local} - set(stage.FILES), set())
        self.assertEqual({p for p in stage.FILES if p.startswith('data/')},
                         {'data/art.db', 'data/scripture.db', 'data/layout.db', 'data/speech.db'})

    def test_core_boot(self):
        import stage
        self.assertEqual(os.environ.get('WLR_BACKENDS'), 'headless')
        with tempfile.TemporaryDirectory() as tmp:
            core = stage.build(Path(tmp) / 'core')
            probe = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path('core').resolve()))
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gio, GLib
import bookart, cli, reading, selah
for mod in (bookart, cli, reading, selah):
    assert Path(mod.__file__).parent == Path('core').resolve()
def ready():
    app = Gio.Application.get_default()
    if not app or not hasattr(app, 'reader') or not app.reader.window.get_mapped():
        return True
    print('reader mapped')
    app.quit()
    return False
GLib.timeout_add(100, ready)
sys.argv = ['selah']
sys.exit(cli.launch(Gtk, Gio))
'''
            result = subprocess.run([sys.executable, '-I', '-B', '-c', probe], cwd=tmp,
                                    timeout=25, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('reader mapped', result.stdout)
            self.assertNotRegex(result.stderr, 'Traceback|CRITICAL|ImportError')
            passage = subprocess.check_output([core/'selah', '--lookup', 'John 3:16'],
                                              cwd=tmp, text=True, timeout=10)
            self.assertIn('John 3:16 (BSB)', passage)

    def test_source(self):
        import stage
        with tempfile.TemporaryDirectory() as tmp:
            folder=stage.source(Path(tmp)/'source')
            self.assertEqual({p.name for p in stage.ROOT.glob('test_*.py')},
                             {p.name for p in folder.glob('test_*.py')})
            self.assertTrue((folder/'LICENSE').is_file())
            self.assertTrue((folder/'stage.py').is_file());self.assertTrue((folder/'test_context.py').is_file())
            for name in stage.inventory(folder):
                self.assertNotIn(str(Path.home())+'/',(folder/name).read_text());self.assertNotIn('sqlite3',name)
    def test_candidate(self):
        self.assertIsNotNone(importlib.util.find_spec('stage'))
        import stage
        with tempfile.TemporaryDirectory(prefix='private release ') as t:
            root=Path(t);bundle=stage.build(root/'staged');stage.verify(bundle)
            self.assertFalse((bundle/'library.sqlite3').exists())
            for f in bundle.rglob('*'):
                if f.is_file() and f.suffix in {'.md','.py','.desktop'}:self.assertNotIn(str(Path.home())+'/',f.read_text())
            target=root/'sandbox';target.mkdir();notes=target/'notes';notes.write_text('preserve')
            stage.install(bundle,target);stage.install(bundle,target);self.assertTrue((target/'previous').is_dir())
            (bundle/'selah.py').write_text('damaged')
            with self.assertRaises(ValueError):stage.install(bundle,target)
            stage.verify(target/'current');stage.rollback(target);stage.verify(target/'current');stage.uninstall(target)
            self.assertEqual(notes.read_text(),'preserve');self.assertFalse((target/'current').exists())
