import contextlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/vista-docs/index.py'
TEMPLATES = Path(__file__).resolve().parents[1] / 'skills/vista-docs/templates'
spec = importlib.util.spec_from_file_location('vista_docs', SCRIPT)
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


def git(root, *args):
    subprocess.run(['git', '-C', str(root)] + list(args), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def quiet(fn, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*args, **kwargs)
    return out.getvalue()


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
            quiet(docs.index, root)
            db = docs.require_index(root)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path = ?', ('notes.md',)).fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path = ?', ('private.md',)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT target FROM refs').fetchone()[0], 'src/reward.kt')
            db.close()
            out = quiet(docs.search, root, 'Candy')
            self.assertIn('notes.md:6', out)
            (root / 'src/reward.kt').write_text('fun reward() = 2\n')
            out = quiet(docs.stale, root)
            self.assertIn('src/reward.kt', out)
            quiet(docs.index, root)
            out = quiet(docs.stale, root)
            self.assertIn('src/reward.kt', out)
            quiet(docs.acknowledge, root)
            out = quiet(docs.stale, root)
            self.assertIn('No changes', out)

    def test_ignored_tracked_and_cache_excluded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / '.gitignore').write_text('ignored.md\nignored.py\n')
            (root / 'ignored.md').write_text('# Ignored\nsecretword\n')
            (root / 'ignored.py').write_text('class SecretWidget:\n    pass\n')
            git(root, 'add', '-f', 'ignored.md', 'ignored.py')
            (root / 'visible.md').write_text('# Visible\nokayword\n')
            (root / '.vista-docs').mkdir()
            (root / '.vista-docs/leak.md').write_text('# Leak\ncacheword\n')
            quiet(docs.index, root)
            db = docs.require_index(root)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path=?', ('ignored.md',)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path=?', ('.vista-docs/leak.md',)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM sections WHERE path=?', ('visible.md',)).fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM symbols WHERE name='SecretWidget'").fetchone()[0], 0)
            db.close()
            self.assertTrue((root / '.vista-docs/.gitignore').is_file())
            status = subprocess.run(['git', '-C', str(root), 'status', '--porcelain'],
                                    stdout=subprocess.PIPE, check=True).stdout.decode()
            self.assertNotIn('.vista-docs', status)
            self.assertNotIn('cacheword', quiet(docs.search, root, 'cacheword'))

    def test_reference_resolution_ambiguity_and_navigation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'src').mkdir()
            (root / 'src/CandyReward.kt').write_text(
                'class CandyRewards {\n    fun reward(priority: Int) = priority\n}\n'
                'class Other {\n    fun reward() = 2\n}\n')
            (root / 'docs').mkdir()
            (root / 'README.md').write_text('# Root\n')
            (root / 'other').mkdir()
            (root / 'other/CandyReward.kt').write_text('class Another\n')
            (root / 'docs/guide.md').write_text(
                '# Guide\nSee `CandyRewards.reward` and `reward` and `CandyRewards` and '
                'src/CandyReward.kt and src/missing.kt and `CandyReward.kt` and '
                '[root](../README.md) and https://example.com/src/fake.kt.\n\n'
                '## Details\nCall reward() in prose.\n')
            quiet(docs.index, root)
            db = docs.require_index(root)
            sections = db.execute(
                'SELECT line, end_line, title FROM sections WHERE path=? ORDER BY line', ('docs/guide.md',)).fetchall()
            self.assertEqual(sections, [(1, 3, 'Guide'), (4, 5, 'Guide > Details')])
            rows = db.execute(
                'SELECT line, origin, kind, mention, target, target_line, status FROM refs '
                'WHERE doc=? ORDER BY line, kind, mention', ('docs/guide.md',)).fetchall()
            by_mention = {r[3]: r for r in rows}
            self.assertEqual(by_mention['CandyRewards.reward'][4:], ('src/CandyReward.kt', 2, 'resolved'))
            self.assertEqual(by_mention['CandyRewards'][4:], ('src/CandyReward.kt', 1, 'resolved'))
            self.assertEqual(by_mention['src/CandyReward.kt'][4:], ('src/CandyReward.kt', 1, 'resolved'))
            self.assertEqual(by_mention['src/missing.kt'][4:], ('src/missing.kt', 1, 'missing'))
            self.assertEqual(by_mention['CandyReward.kt'][6], 'ambiguous')
            self.assertEqual(by_mention['../README.md'][4:], ('README.md', 1, 'resolved'))
            self.assertNotIn('https://example.com/src/fake.kt', by_mention)
            self.assertEqual(by_mention['reward'][6], 'ambiguous')
            inferred = db.execute(
                "SELECT mention, status FROM refs WHERE doc='docs/guide.md' AND line=5 "
                "AND origin='inferred' AND kind='symbol'").fetchall()
            self.assertEqual(inferred, [('reward', 'ambiguous')])
            db.close()
            section_out = quiet(docs.section, root, 'docs/guide.md', 2)
            self.assertIn('src/CandyReward.kt', section_out)
            self.assertIn('ambiguous', section_out)
            back = quiet(docs.backlinks, root, 'CandyRewards.reward')
            self.assertIn('docs/guide.md:2', back)
            back_file = quiet(docs.backlinks, root, 'src/CandyReward.kt')
            self.assertIn('docs/guide.md:2', back_file)
            evidence = quiet(docs.evidence, root, 'docs/guide.md', 2)
            self.assertIn('fun reward(priority', evidence)
            self.assertIn('not linked to code', evidence)

    def test_baseline_reindex_deleted_file_and_deleted_document(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'src').mkdir()
            (root / 'src/a.kt').write_text('class A\n')
            (root / 'notes.md').write_text('# Notes\nSee src/a.kt\n')
            quiet(docs.index, root)
            (root / 'src/a.kt').write_text('class A { fun changed() = 1 }\n')
            self.assertIn('src/a.kt', quiet(docs.stale, root))
            quiet(docs.index, root)
            self.assertIn('src/a.kt', quiet(docs.stale, root))
            quiet(docs.acknowledge, root)
            self.assertIn('No changes', quiet(docs.stale, root))
            (root / 'src/a.kt').unlink()
            out = quiet(docs.stale, root)
            self.assertIn('disappeared', out)
            quiet(docs.index, root)
            self.assertIn('src/a.kt', quiet(docs.stale, root))
            (root / 'notes.md').unlink()
            quiet(docs.index, root)
            db = docs.require_index(root)
            self.assertEqual(db.execute('SELECT count(*) FROM sections').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM refs').fetchone()[0], 0)
            db.close()

    def test_symbol_move_keeps_old_review_baseline_until_acknowledged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'src').mkdir()
            (root / 'src/a.py').write_text('class Widget:\n    pass\n')
            (root / 'docs').mkdir()
            (root / 'docs/use.md').write_text('# Use\nCalls `Widget`.\n')
            quiet(docs.index, root)
            (root / 'src/a.py').write_text('VALUE = 1\n')
            (root / 'src/b.py').write_text('class Widget:\n    pass\n')
            quiet(docs.index, root)
            db = docs.require_index(root)
            row = db.execute(
                "SELECT target, status FROM refs WHERE doc='docs/use.md' AND mention='Widget'").fetchone()
            db.close()
            self.assertEqual(row, ('src/b.py', 'resolved'))
            self.assertIn('src/b.py', quiet(docs.stale, root))
            quiet(docs.acknowledge, root)
            self.assertIn('No changes', quiet(docs.stale, root))

    def test_incremental_update_refreshes_changed_docs_and_refs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'src').mkdir()
            (root / 'src/a.kt').write_text('class OldThing\n')
            (root / 'a.md').write_text('# A\nSee src/a.kt\n')
            (root / 'b.md').write_text('# B\nSee `OldThing`\n')
            (root / 'c.md').write_text('# C\nSee `NewThing`\n')
            first = quiet(docs.index, root)
            self.assertIn('3 documents updated, 0 unchanged', first)
            db = docs.require_index(root)
            old_a = db.execute("SELECT hash FROM sections WHERE path='a.md'").fetchone()[0]
            new_status = db.execute(
                "SELECT status FROM refs WHERE doc='c.md' AND mention='NewThing'").fetchone()[0]
            self.assertEqual(new_status, 'unresolved')
            db.close()
            (root / 'b.md').write_text('# B changed\nSee `OldThing` and src/a.kt\n## More\nContent\n')
            second = quiet(docs.index, root)
            self.assertIn('1 documents updated, 2 unchanged, 0 removed', second)
            db = docs.require_index(root)
            self.assertEqual(db.execute("SELECT hash FROM sections WHERE path='a.md'").fetchone()[0], old_a)
            self.assertEqual(db.execute(
                "SELECT count(*) FROM sections WHERE path='b.md'").fetchone()[0], 2)
            db.close()
            (root / 'src/new.kt').write_text('class NewThing\n')
            third = quiet(docs.index, root)
            self.assertIn('0 documents updated, 3 unchanged, 0 removed', third)
            db = docs.require_index(root)
            row = db.execute(
                "SELECT target, status FROM refs WHERE doc='c.md' AND mention='NewThing'").fetchone()
            self.assertEqual(row, ('src/new.kt', 'resolved'))
            db.close()
            (root / 'a.md').unlink()
            fourth = quiet(docs.index, root)
            self.assertIn('2 unchanged, 1 removed', fourth)
            db = docs.require_index(root)
            self.assertEqual(db.execute("SELECT count(*) FROM sections WHERE path='a.md'").fetchone()[0], 0)
            db.close()

    def test_templates_cover_required_document_types(self):
        names = {p.name for p in TEMPLATES.glob('*.md')}
        self.assertTrue({'module-overview.md', 'feature-guide.md', 'architecture.md', 'flow.md'} <= names)
        for name in ('module-overview.md', 'feature-guide.md', 'architecture.md', 'flow.md'):
            text = (TEMPLATES / name).read_text(encoding='utf-8')
            self.assertIn('# ', text)
            self.assertIn('planned', text.casefold())
            self.assertIn('limit', text.casefold())
        self.assertIn('Current behavior', (TEMPLATES / 'feature-guide.md').read_text(encoding='utf-8'))
        self.assertIn('End-to-end flow', (TEMPLATES / 'flow.md').read_text(encoding='utf-8'))

    def test_codegraph_cli_integration_with_fake_supported_interface(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / '.codegraph').mkdir()
            (root / 'src').mkdir()
            (root / 'src/fake.py').write_text('pass\n')
            (root / 'docs').mkdir()
            (root / 'docs/remote.md').write_text('# Remote\nSee `RemoteOnly` and LocalThing.\n')
            fake_py = root / 'fake_codegraph.py'
            fake_py.write_text(
                "import json, os, sys\n"
                "a = sys.argv[1:]\n"
                "cmd = a[0]\n"
                "def opt(name, default=''):\n"
                "    return a[a.index(name)+1] if name in a else default\n"
                "if cmd == 'status':\n"
                "    pending = 1 if os.environ.get('FAKE_CG_STALE') else 0\n"
                "    print(json.dumps({'initialized': True, 'version': '1.6.7-fake', 'fileCount': 1,\n"
                "        'nodeCount': 2, 'lastIndexed': '2026-01-01T00:00:00Z', 'indexPath': '.codegraph',\n"
                "        'pendingChanges': {'modified': pending, 'added': 0, 'removed': 0},\n"
                "        'worktreeMismatch': None, 'rebuildInProgress': False,\n"
                "        'index': {'state': 'complete', 'reindexRecommended': False, 'filesOverSizeLimit': 0}}))\n"
                "elif cmd == 'query':\n"
                "    term = a[4] if len(a) > 4 else ''\n"
                "    print(json.dumps([{'node': {'name': 'RemoteOnly', 'kind': 'class',\n"
                "        'qualifiedName': 'fake::RemoteOnly', 'filePath': 'src/fake.py', 'startLine': 1}}]))\n"
                "elif cmd == 'context':\n"
                "    print(json.dumps({'query': 'RemoteOnly', 'summary': 'Found RemoteOnly',\n"
                "        'entryPoints': [{'id': 'n1', 'name': 'RemoteOnly', 'kind': 'class',\n"
                "            'filePath': 'src/fake.py', 'startLine': 1}],\n"
                "        'nodes': [{'id': 'n1', 'name': 'RemoteOnly', 'kind': 'class',\n"
                "            'filePath': 'src/fake.py', 'startLine': 1}],\n"
                "        'edges': [{'source': 'n1', 'target': 'n2', 'kind': 'calls', 'line': 2}],\n"
                "        'relatedFiles': ['src/fake.py']}))\n"
                "elif cmd in ('callers', 'callees'):\n"
                "    item = {'name': 'UseRemote', 'kind': 'function', 'filePath': 'src/caller.py', 'startLine': 4}\n"
                "    definition = {'definition': {'name': 'RemoteOnly'}, cmd: [item] if cmd == 'callers' else []}\n"
                "    print(json.dumps({'definitions': [definition]}))\n")
            if os.name == 'nt':
                wrapper = root / 'codegraph.cmd'
                wrapper.write_text('@echo off\r\n"%s" "%s" %%*\r\n' % (sys.executable, fake_py))
            else:
                wrapper = root / 'codegraph'
                wrapper.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake_py))
                wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
            script = (root / 'src/fake.py')
            script.write_text('class LocalThing:\n    pass\n')
            with mock.patch.dict(os.environ, {'CODEGRAPH_BIN': str(wrapper)}):
                out = quiet(docs.index, root)
                self.assertIn('CodeGraph 1.6.7-fake: index ready', out)
                db = docs.require_index(root)
                row = db.execute(
                    "SELECT target, target_line, status FROM refs WHERE doc='docs/remote.md' AND mention='RemoteOnly'"
                ).fetchone()
                self.assertEqual(row, ('src/fake.py', 1, 'resolved'))
                local = db.execute(
                    "SELECT target, target_line, status FROM refs WHERE doc='docs/remote.md' AND mention='LocalThing'"
                ).fetchone()
                db.close()
                self.assertEqual(local, ('src/fake.py', 1, 'resolved'))
                cg_out = quiet(docs.codegraph_command, root, 'RemoteOnly')
                self.assertIn('Symbols:', cg_out)
                self.assertIn('Callers of RemoteOnly', cg_out)
                self.assertIn('UseRemote', cg_out)
                with mock.patch.dict(os.environ, {'FAKE_CG_STALE': '1'}):
                    stale_cg = quiet(docs.codegraph_command, root, 'RemoteOnly')
                    self.assertIn('STALE', stale_cg)

    def test_stale_reports_codegraph_caller_related_sections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / '.codegraph').mkdir()
            (root / 'src').mkdir()
            (root / 'src/remote.py').write_text('def useRemote():\n    return 1\n')
            (root / 'docs').mkdir()
            (root / 'docs/guide.md').write_text('# Guide\nCalls `useRemote`.\n')
            fake_py = root / 'fake.py'
            fake_py.write_text(
                "import json, sys\n"
                "a = sys.argv[1:]\n"
                "cmd = a[0]\n"
                "if cmd == 'status':\n"
                "    print(json.dumps({'initialized': True, 'version': '1.6.7-fake', 'fileCount': 1,\n"
                "        'nodeCount': 2, 'lastIndexed': '2026-01-01T00:00:00Z', 'indexPath': '.codegraph',\n"
                "        'pendingChanges': {}, 'index': {'state': 'complete',\n"
                "        'filesOverSizeLimit': 0}}))\n"
                "elif cmd == 'node':\n"
                "    print('**src/caller.py** - 1 symbols')\n"
                "elif cmd == 'query':\n"
                "    print('[]')\n"
                "else:\n"
                "    items = ([{'name': 'useRemote', 'filePath': 'src/caller.py', 'startLine': 1}]\n"
                "             if cmd == 'callers' else [])\n"
                "    print(json.dumps({'definitions': [{'definition': {'name': 'useRemote'}, cmd: items}]}))\n")
            if os.name == 'nt':
                wrapper = root / 'codegraph.cmd'
                wrapper.write_text('@echo off\r\n"%s" "%s" %%*\r\n' % (sys.executable, fake_py))
            else:
                wrapper = root / 'codegraph'
                wrapper.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake_py))
                wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
            with mock.patch.dict(os.environ, {'CODEGRAPH_BIN': str(wrapper)}):
                quiet(docs.index, root)
                (root / 'src/caller.py').write_text('from remote import useRemote\nuseRemote()\n')
                out = quiet(docs.stale, root)
                self.assertIn('Potentially related sections', out)
                self.assertIn('docs/guide.md:2', out)
                self.assertIn('src/caller.py', out)

    def test_codegraph_unavailable_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / '.codegraph').mkdir()
            (root / 'src').mkdir()
            (root / 'src/a.py').write_text('class FallbackThing:\n    pass\n')
            (root / 'a.md').write_text('# A\nSee `FallbackThing`\n')
            with mock.patch.dict(os.environ, {'CODEGRAPH_BIN': str(root / 'missing-codegraph')}):
                out = quiet(docs.index, root)
                self.assertIn('CodeGraph unavailable', out)
                self.assertIn('CodeGraph unavailable', quiet(docs.codegraph_command, root, 'FallbackThing'))


if __name__ == '__main__':
    unittest.main()
