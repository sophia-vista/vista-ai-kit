import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/vista-docs/index.py'
spec = importlib.util.spec_from_file_location('vista_docs', SCRIPT)
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


class IndexTest(unittest.TestCase):
    def test_index_search_and_changed_references(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / '.gitignore').write_text('private.md\n')
            (root / 'private.md').write_text('# Secret\nprivateunicorn\n')
            (root / 'src').mkdir()
            (root / 'src/reward.kt').write_text('fun reward() = 1\n')
            (root / 'notes.md').write_text('# World\nSee src/reward.kt\n```md\n# not a heading\n```\n## Drops\nCandy\n')
            with contextlib.redirect_stdout(io.StringIO()):
                docs.index(root)
            db = docs.require_index(root)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path = ?', ('notes.md',)).fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path = ?', ('private.md',)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT target FROM refs').fetchone()[0], 'src/reward.kt')
            with contextlib.redirect_stdout(io.StringIO()) as out:
                docs.search(root, 'Candy')
            self.assertIn('notes.md:6', out.getvalue())
            (root / 'src/reward.kt').write_text('fun reward() = 2\n')
            with contextlib.redirect_stdout(io.StringIO()) as out:
                docs.stale(root)
            self.assertIn('src/reward.kt', out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                docs.index(root)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                docs.stale(root)
            self.assertIn('src/reward.kt', out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                docs.acknowledge(root)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                docs.stale(root)
            self.assertIn('No changes', out.getvalue())


if __name__ == '__main__':
    unittest.main()
