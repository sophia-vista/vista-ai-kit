#!/usr/bin/env python3
"""Local Markdown documentation index and CodeGraph companion."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import sqlite3
import subprocess
import sys

SKIP = {'.git', '.vista-docs', '.codegraph', 'node_modules', 'build', 'dist', '.venv', 'venv',
        'vendor', '.gradle', '.kotlin', '.idea'}
DOC_EXTS = {'.md', '.markdown'}
CODE_EXTS = {'.kt', '.kts', '.java', '.py', '.ts', '.tsx', '.js', '.jsx', '.rs', '.go', '.c', '.cc',
             '.cpp', '.h', '.hpp', '.cs', '.swift', '.rb', '.php', '.scala', '.groovy', '.lua',
             '.dart', '.vue', '.svelte', '.sh', '.ps1', '.sql', '.m', '.mm'}
PATH_EXTS = CODE_EXTS | {'.md', '.markdown', '.json', '.jsonc', '.yml', '.yaml', '.toml', '.xml',
                         '.properties', '.gradle', '.txt', '.csv', '.html', '.css', '.scss'}
HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*#*\s*$')
FENCE = re.compile(r'^\s*(`{3,}|~{3,})')
MENTION = re.compile(
    r'(?<![\w/.-])(?:[\w.-]+/)+[\w.\-/]+|(?<![\w/.-])[\w.-]+\.'
    r'(?:kt|kts|java|py|ts|tsx|js|jsx|rs|go|md|markdown|json|jsonc|ya?ml|toml|xml|properties|'
    r'gradle|txt|csv|html|css|scss|c|cc|cpp|h|hpp|cs|swift|rb|php|scala|groovy|lua|dart|vue|'
    r'svelte|sh|ps1|sql|m|mm)\b', re.IGNORECASE)
MARKDOWN_LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
URL = re.compile(r'https?://[^\s)>\]]+')
BACKTICK = re.compile(r'`([^`\n]+)`')
IDENT = re.compile(r'^[A-Za-z_$][\w$]*(?:(?:\.|::)[A-Za-z_$][\w$]*)*(?:\(\))?$')
INFERRED = re.compile(
    r'\b(?:[A-Z][a-z][A-Za-z0-9_]{2,}|[A-Z][A-Z0-9_]{3,})\b|'
    r'\b[A-Z][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b|'
    r'\b[a-z_][A-Za-z0-9_]*\(\)')
STOPWORDS = {
    'abstract', 'and', 'as', 'async', 'await', 'break', 'case', 'catch', 'class', 'const', 'continue',
    'data', 'default', 'def', 'delete', 'do', 'else', 'enum', 'export', 'extends', 'false', 'final',
    'finally', 'for', 'from', 'fun', 'func', 'function', 'if', 'implements', 'import', 'in', 'interface',
    'internal', 'is', 'let', 'mut', 'new', 'none', 'null', 'object', 'open', 'operator', 'or', 'override',
    'package', 'private', 'protected', 'pub', 'public', 'record', 'return', 'sealed', 'self', 'static',
    'struct', 'super', 'suspend', 'this', 'throw', 'throws', 'trait', 'true', 'try', 'type', 'use',
    'val', 'var', 'void', 'when', 'where', 'while', 'with', 'yield'}
SCHEMA_VERSION = '2'
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS documents (path TEXT PRIMARY KEY, hash TEXT);
CREATE TABLE IF NOT EXISTS sections (
    path TEXT, line INTEGER, end_line INTEGER, level INTEGER, title TEXT, body TEXT, hash TEXT,
    PRIMARY KEY (path, line));
CREATE TABLE IF NOT EXISTS refs (
    doc TEXT, section_line INTEGER, line INTEGER, origin TEXT, kind TEXT, mention TEXT,
    target TEXT, target_line INTEGER, symbol TEXT, status TEXT, candidates TEXT, baseline TEXT,
    PRIMARY KEY (doc, line, origin, kind, mention));
CREATE TABLE IF NOT EXISTS symbols (
    name TEXT, qualified TEXT, kind TEXT, path TEXT, line INTEGER);
CREATE TABLE IF NOT EXISTS cg_cache (key TEXT PRIMARY KEY, result TEXT);
CREATE TABLE IF NOT EXISTS git_baseline (path TEXT PRIMARY KEY, hash TEXT);
CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
CREATE INDEX IF NOT EXISTS idx_refs_doc ON refs(doc, section_line);
CREATE INDEX IF NOT EXISTS idx_refs_target ON refs(target);
"""
CLASS_DECL = re.compile(
    r'\b(class|interface|object|enum|record|struct|trait)\s+(?:class\s+)?([A-Za-z_$][\w$]*)')
FUNC_PATTERNS = [
    re.compile(r'\bfun\s+(?:<[^>]+>\s*)?(?:[\w.<>]+\.)?([A-Za-z_]\w*)\s*\('),
    re.compile(r'\bfunction\s*\*?\s*([A-Za-z_$][\w$]*)\s*\('),
    re.compile(r'\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\('),
    re.compile(r'^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\('),
    re.compile(r'\bfn\s+([A-Za-z_]\w*)\s*[<(]'),
    re.compile(r'^\s*(?:public|private|protected|static|final|abstract|synchronized|native|default)'
               r'\s+(?:[\w<>\[\],.?]+\s+)+([A-Za-z_]\w*)\s*\('),
]


def run(cmd, input_bytes=None, timeout=90):
    return subprocess.run(cmd, input=input_bytes, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout)


def git(root, args, input_bytes=None):
    try:
        return run(['git', '-C', str(root)] + args, input_bytes=input_bytes, timeout=60)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def files(root):
    result = git(root, ['ls-files', '-z', '--cached', '--others', '--exclude-standard'])
    if result is None or result.returncode != 0:
        raise SystemExit('Git is required to respect ignore rules. Install Git and run in a Git repository.')
    paths = sorted(set(os.fsdecode(p) for p in result.stdout.split(b'\0') if p))
    if not paths:
        return paths
    # Untracked ignored files are already absent. Check tracked files likely to be docs, code or references.
    candidates = [p for p in paths if Path(p).suffix.lower() in PATH_EXTS]
    if candidates:
        ignored = git(root, ['check-ignore', '--no-index', '-z', '--stdin'],
                      input_bytes=b'\0'.join(os.fsencode(p) for p in candidates) + b'\0')
        if ignored is not None:
            paths = [p for p in paths if p not in {os.fsdecode(x) for x in ignored.stdout.split(b'\0') if x}]
    return sorted(p for p in paths if not set(Path(p).parts) & SKIP)


def safe_path(root, value):
    rel = str(value).strip().replace('\\', '/')
    if rel.startswith('<') and rel.endswith('>'):
        rel = rel[1:-1]
    rel = rel.strip('"\'')
    if any(c in rel for c in '<>"|?*'):
        return None
    while rel.startswith('./'):
        rel = rel[2:]
    rel = rel.lstrip('/')
    if not rel or re.match(r'^[A-Za-z]:', rel):
        return None
    norm = posixpath.normpath(rel)
    if norm in ('', '.') or norm.startswith('../') or norm == '..':
        return None
    return norm


def fingerprint(path, cache=None):
    key = str(path)
    if cache is not None and key in cache:
        return cache[key]
    try:
        if path.is_symlink():
            value = None
        else:
            value = hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        value = None
    if cache is not None:
        cache[key] = value
    return value


def parse_sections(text):
    lines = text.splitlines()
    result, headings, body = [], [], []
    title, start, level, fence = '(introduction)', 1, 0, None
    for number, line in enumerate(lines, 1):
        marker = FENCE.match(line)
        if marker:
            char = marker.group(1)[0]
            if fence is None:
                fence = (char, len(marker.group(1)))
            elif fence[0] == char and len(marker.group(1)) >= fence[1]:
                fence = None
        match = HEADING.match(line) if fence is None and not marker else None
        if match:
            if body:
                result.append((title, start, number - 1, level, '\n'.join(body)))
            new_level = len(match.group(1))
            headings = [h for h in headings if h[0] < new_level]
            headings.append((new_level, match.group(2)))
            title, start, level, body = ' > '.join(h[1] for h in headings), number, new_level, [line]
        else:
            body.append(line)
    if body:
        result.append((title, start, len(lines), level, '\n'.join(body)))
    return result


def sections(text):
    for title, line, _, _, body in parse_sections(text):
        yield title, line, body


def connect(root):
    cache = root / '.vista-docs'
    cache.mkdir(exist_ok=True)
    ignore = cache / '.gitignore'
    if not ignore.exists() or ignore.read_text(encoding='utf-8') != '*\n':
        ignore.write_text('*\n', encoding='utf-8')
    db = sqlite3.connect(cache / 'index.sqlite3')
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    old_schema = False
    if tables:
        version = None
        if 'meta' in tables:
            row = db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            version = row[0] if row else None
        cols = {r[1] for r in db.execute('PRAGMA table_info(sections)')} if 'sections' in tables else set()
        old_schema = version != SCHEMA_VERSION or ('end_line' not in cols and 'sections' in tables)
    if old_schema:
        for table in ('meta', 'documents', 'sections', 'refs', 'symbols', 'cg_cache', 'git_baseline'):
            db.execute(f'DROP TABLE IF EXISTS {table}')
        tables = set()
    db.executescript(SCHEMA)
    if old_schema or not tables:
        with db:
            db.execute("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
    return db


def meta_get(db, key):
    row = db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
    return row[0] if row else None


def meta_set(db, key, value):
    db.execute('INSERT OR REPLACE INTO meta VALUES (?, ?)', (key, value))


def require_index(root):
    if not (root / '.vista-docs/index.sqlite3').is_file():
        raise SystemExit('No index found. Run index first.')
    return connect(root)


def meta_hash(root, path):
    full = root / path if not Path(path).is_absolute() else Path(path)
    return fingerprint(full)


class RepoFiles:
    """Lazy existence checks plus basename lookup over Git-visible paths."""

    def __init__(self, root, paths):
        self.root = root
        self.paths = set(paths)
        self.by_base = {}
        for rel in sorted(self.paths):
            self.by_base.setdefault(posixpath.basename(rel), []).append(rel)
        self.cache = {}

    def exists(self, rel):
        if rel not in self.paths:
            return False
        if rel not in self.cache:
            path = self.root / rel
            try:
                self.cache[rel] = path.is_file() and not path.is_symlink()
            except OSError:
                self.cache[rel] = False
        return self.cache[rel]

    def basename(self, name):
        return [p for p in self.by_base.get(name, []) if self.exists(p)]


def scan_symbols(root, paths):
    rows = []
    for rel in sorted(paths):
        ext = Path(rel).suffix.lower()
        if ext not in CODE_EXTS:
            continue
        path = root / rel
        try:
            if path.is_symlink() or path.stat().st_size > 2_000_000:
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        if ext == '.py':
            stack = []
            for number, line in enumerate(text.splitlines(), 1):
                stripped = line.lstrip()
                if not stripped or stripped.startswith('#'):
                    continue
                indent = len(line) - len(stripped)
                while stack and indent <= stack[-1][0]:
                    stack.pop()
                cm = re.match(r'class\s+([A-Za-z_]\w*)', stripped)
                fm = re.match(r'(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(', stripped)
                if cm:
                    name = cm.group(1)
                    rows.append((name, '.'.join([s[1] for s in stack] + [name]), 'class', rel, number))
                    stack.append((indent, name))
                elif fm:
                    name = fm.group(1)
                    rows.append((name, '.'.join([s[1] for s in stack] + [name]), 'function', rel, number))
            continue
        stack, depth = [], 0
        for number, line in enumerate(text.splitlines(), 1):
            clean = line.split('//', 1)[0]
            cm = CLASS_DECL.search(clean)
            if cm:
                kind, name = cm.group(1), cm.group(2)
                rows.append((name, '.'.join([s[1] for s in stack] + [name]),
                             'class' if kind != 'object' else 'object', rel, number))
                stack.append((depth, name))
            for pattern in FUNC_PATTERNS:
                fm = pattern.search(clean)
                if fm:
                    name = fm.group(1)
                    rows.append((name, '.'.join([s[1] for s in stack] + [name]), 'function', rel, number))
                    break
            depth += clean.count('{') - clean.count('}')
            while stack and depth <= stack[-1][0]:
                stack.pop()
    return rows


def clean_symbol(value):
    value = value.strip().strip('`').strip()
    if value.endswith('()'):
        value = value[:-2]
    value = value.rstrip('.,;:')
    return value


def clean_mention_path(value):
    value = value.strip().strip('`').strip()
    value = value.strip('<>"\'()')
    value = value.split('#', 1)[0]
    value = value.rstrip('.,;:')
    return value.replace('\\', '/')


def looks_like_path(value):
    value = clean_mention_path(value)
    if not value or any(c.isspace() for c in value):
        return False
    if re.match(r'^(?:https?|mailto|ftp):', value, re.I):
        return False
    if MENTION.fullmatch(value):
        return True
    if value.startswith('./') or '/' in value:
        return not value.endswith('/')
    return False


def is_known_file_path(value):
    ext = Path(clean_mention_path(value)).suffix.lower()
    return ext in PATH_EXTS


def extract_mentions(doc, start, body):
    found, seen = [], set()

    def add(line, origin, kind, mention):
        if kind == 'file':
            mention = clean_mention_path(mention)
        else:
            mention = clean_symbol(mention)
        if not mention:
            return
        key = (line, origin, kind, mention)
        if key not in seen:
            seen.add(key)
            found.append(key)

    for offset, text in enumerate(body.splitlines()):
        line = start + offset
        spans = [m.span() for m in URL.finditer(text)]
        for match in MARKDOWN_LINK.finditer(text):
            target = match.group(1).strip('<>')
            spans.append(match.span())
            if target and not target.startswith(('#', 'http://', 'https://', 'mailto:')):
                add(line, 'explicit', 'file', target)
        for match in MENTION.finditer(text):
            raw = match.group(0).rstrip('.,;:)')
            if not raw or raw.startswith(('http://', 'https://')):
                continue
            spans.append(match.span())
            if not any(a <= match.start() < b for a, b in spans[:-1]):
                add(line, 'explicit', 'file', raw)
        for match in BACKTICK.finditer(text):
            spans.append(match.span())
            content = match.group(1).strip()
            if looks_like_path(content):
                add(line, 'explicit', 'file', content)
            elif IDENT.match(content) and content.casefold() not in STOPWORDS:
                token = clean_symbol(content)
                if len(token.split('.')[-1].split('::')[-1]) > 1:
                    add(line, 'explicit', 'symbol', content)
        masked = list(text)
        for start_pos, end_pos in spans:
            for i in range(max(0, start_pos), min(len(masked), end_pos)):
                masked[i] = ' '
        for match in INFERRED.finditer(''.join(masked)):
            token = match.group(0)
            token_clean = clean_symbol(token)
            last = re.split(r'\.|::', token_clean)[-1].casefold()
            if last in STOPWORDS or token_clean.casefold() in STOPWORDS:
                continue
            if token_clean.startswith('(') or len(last) < 2:
                continue
            add(line, 'inferred', 'symbol', token)
    return found


def codegraph_bin():
    env = os.environ.get('CODEGRAPH_BIN')
    if env:
        return env
    for name in ('codegraph', 'codegraph.cmd', 'codegraph.exe'):
        found = shutil.which(name)
        if found:
            return found
    home = Path.home()
    candidates = [home / '.local/bin/codegraph', home / '.codegraph/bin/codegraph']
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if local:
            candidates.insert(0, Path(local) / 'codegraph/current/bin/codegraph.cmd')
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def codegraph_exec(binary, args):
    cmd = [str(binary)] + list(args)
    if os.name == 'nt' and Path(str(binary)).suffix.lower() in ('.cmd', '.bat'):
        cmd = [os.environ.get('COMSPEC', 'cmd.exe'), '/d', '/c'] + cmd
    try:
        return run(cmd, timeout=90)
    except (OSError, subprocess.TimeoutExpired):
        return None


def codegraph_status(root, disabled=False):
    if disabled:
        return {'state': 'disabled', 'available': False,
                'reason': 'CodeGraph checks disabled with --no-codegraph.'}
    binary = codegraph_bin()
    if not binary:
        return {'state': 'unavailable', 'available': False,
                'reason': 'codegraph CLI not found. Add it to PATH or set CODEGRAPH_BIN.'}
    if not (root / '.codegraph').is_dir():
        return {'state': 'not_initialized', 'available': True, 'binary': binary,
                'reason': 'No .codegraph directory in this project. Run `codegraph init` manually if wanted.'}
    result = codegraph_exec(binary, ['status', '--json', str(root)])
    if result is None:
        return {'state': 'unavailable', 'available': True, 'binary': binary,
                'reason': 'codegraph status did not run.'}
    if result.returncode != 0:
        detail = result.stderr.decode('utf-8', errors='replace').strip()[:300]
        return {'state': 'error', 'available': True, 'binary': binary,
                'reason': f'codegraph status failed: {detail or "exit " + str(result.returncode)}'}
    try:
        data = json.loads(result.stdout.decode('utf-8', errors='replace'))
    except ValueError:
        return {'state': 'error', 'available': True, 'binary': binary,
                'reason': 'codegraph status returned unreadable output.'}
    if not data.get('initialized'):
        return {'state': 'not_initialized', 'available': True, 'binary': binary,
                'reason': 'CodeGraph reports this project is not initialized.'}
    index = data.get('index') or {}
    pending = data.get('pendingChanges') or {}
    pending_total = sum(v for v in pending.values() if isinstance(v, int))
    reasons = []
    if pending_total:
        reasons.append(f'{pending_total} pending file change(s)')
    if data.get('worktreeMismatch'):
        reasons.append('worktree mismatch')
    if data.get('rebuildInProgress'):
        reasons.append('rebuild in progress')
    if index.get('state') not in (None, 'complete'):
        reasons.append(f"index state {index.get('state')}")
    if index.get('reindexRecommended'):
        reasons.append('reindex recommended')
    if index.get('frameworksChangedSinceIndex'):
        reasons.append('frameworks changed since index')
    info = {
        'state': 'stale' if reasons else 'ok', 'available': True, 'binary': binary,
        'version': data.get('version'), 'initialized': True, 'fileCount': data.get('fileCount'),
        'nodeCount': data.get('nodeCount'), 'lastIndexed': data.get('lastIndexed'),
        'indexPath': data.get('indexPath'), 'reasons': reasons,
        'oversize': [f.get('path') for f in index.get('oversizeFiles', []) if isinstance(f, dict)],
        'filesOverSizeLimit': index.get('filesOverSizeLimit', len(index.get('oversizeFiles', []))),
        'languages': data.get('languages') or [],
    }
    if reasons:
        info['reason'] = '; '.join(reasons)
    return info


def describe_codegraph(info):
    state = info.get('state')
    if state == 'ok':
        msg = (f"CodeGraph {info.get('version')}: index ready "
               f"({info.get('fileCount')} files, {info.get('nodeCount')} nodes, "
               f"last indexed {info.get('lastIndexed')}).")
        if info.get('filesOverSizeLimit'):
            msg += f" Limits: {info['filesOverSizeLimit']} file(s) over the CodeGraph size limit are absent from the graph."
        return msg
    if state == 'stale':
        return (f"CodeGraph {info.get('version')}: index is STALE ({info.get('reason')}). "
                f"Run `codegraph sync` manually if needed; the kit never writes CodeGraph's database. "
                f"Graph results may be outdated.")
    if state == 'not_initialized':
        return ('CodeGraph: not initialized for this project. '
                'Local search and local symbol scanning still work; run `codegraph init` manually for graph relationships.')
    if state == 'disabled':
        return info.get('reason', 'CodeGraph checks disabled.')
    return f"CodeGraph unavailable ({info.get('reason', 'unknown reason')}). Using local symbol scan as fallback."


def codegraph_json(root, binary, args):
    result = codegraph_exec(binary, args + ['--path', str(root)])
    if result is None or result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout.decode('utf-8', errors='replace'))
    except ValueError:
        return None


class CodeGraphContext:
    def __init__(self, root, db, info):
        self.root, self.db, self.info = root, db, info
        self.binary = info.get('binary') if info.get('available') else None
        self.usable = bool(self.binary and info.get('state') in ('ok', 'stale'))
        self.queries = 0
        self.capped = False

    def cached(self, key, call):
        cache_key = f"{self.info.get('lastIndexed') or self.info.get('state')}|{key}"
        row = self.db.execute('SELECT result FROM cg_cache WHERE key=?', (cache_key,)).fetchone()
        if row:
            try:
                return json.loads(row[0])
            except ValueError:
                pass
        value = call()
        self.db.execute('INSERT OR REPLACE INTO cg_cache VALUES (?, ?)', (cache_key, json.dumps(value)))
        return value

    def query_symbol(self, mention):
        clean = clean_symbol(mention)
        if len(clean) < 2 or not (any(c.isupper() for c in clean) or any(c in clean for c in '._:')):
            return None
        cache_key = f"{self.info.get('lastIndexed') or self.info.get('state')}|query:{mention}"
        row = self.db.execute('SELECT result FROM cg_cache WHERE key=?', (cache_key,)).fetchone()
        if row:
            try:
                return json.loads(row[0])
            except ValueError:
                pass
        if self.queries >= 10:
            self.capped = True
            return None
        self.queries += 1
        return self.cached('query:' + mention, lambda: self._query_symbol(mention))

    def _query_symbol(self, mention):
        clean = clean_symbol(mention)
        segments = [s for s in re.split(r'\.|::', clean) if s]
        if not segments:
            return None
        term = segments[-1]
        data = codegraph_json(self.root, self.binary,
                              ['query', '--json', '--limit', '20', term])
        if not isinstance(data, list):
            return None
        name = segments[-1].casefold()
        parents = [s.casefold() for s in segments[:-1]]
        out = []
        for item in data:
            node = item.get('node', item) if isinstance(item, dict) else {}
            if str(node.get('name', '')).casefold() != name:
                continue
            qualified = str(node.get('qualifiedName') or node.get('name') or '')
            parts = [p.casefold() for p in re.split(r'::|\.', qualified) if p]
            if parents and not all(any(p == q or p in q for q in parts) for p in parents):
                continue
            path = safe_path(self.root, node.get('filePath') or '')
            if not path or not (self.root / path).is_file():
                continue
            out.append({'name': node.get('name'), 'qualified': qualified, 'kind': node.get('kind'),
                        'path': path, 'line': node.get('startLine') or 1, 'source': 'codegraph'})
        dedup = {(c['path'], c['line'], c['name']): c for c in out}
        return sorted(dedup.values(), key=lambda c: (c['path'], c['line'], c['name'])) or None


def local_candidates(db, mention):
    clean = clean_symbol(mention)
    segments = [s for s in re.split(r'\.|::', clean) if s]
    if not segments:
        return []
    name = segments[-1]
    rows = db.execute('SELECT name, qualified, kind, path, line FROM symbols WHERE name=?', (name,)).fetchall()
    if len(segments) > 1:
        names = [s.casefold() for s in segments]
        exact = []
        for size in range(len(names), 1, -1):
            exact = [r for r in rows if re.split(r'\.|::', r[1].casefold())[-size:] == names[-size:]]
            if exact:
                break
        if exact:
            rows = exact
        else:
            parents = names[:-1]
            rows = [r for r in rows
                    if all(p in [x.casefold() for x in re.split(r'\.|::', r[1])] for p in parents)]
    out = []
    for r in rows:
        qualified = r[1]
        fpath = safe_path_root_path(r[3])
        if fpath is None:
            continue
        out.append({'name': r[0], 'qualified': qualified, 'kind': r[2], 'path': r[3],
                    'line': r[4], 'source': 'local-scan'})
    dedup = {(c['path'], c['line'], c['name']): c for c in out}
    return sorted(dedup.values(), key=lambda c: (c['path'], c['line'], c['name']))


def safe_path_root_path(value):
    value = str(value).replace('\\', '/')
    if value.startswith('/') or re.match(r'^[A-Za-z]:', value):
        return None
    norm = posixpath.normpath(value)
    if norm in ('', '.', '..') or norm.startswith('../'):
        return None
    return norm


def symbol_matches(target, value):
    target = target.casefold()
    value = value.casefold()
    if not target or not value:
        return False
    if value == target:
        return True
    parts = [p for p in re.split(r'\.|::|/', value) if p]
    if target in parts or value.endswith('.' + target) or value.endswith('::' + target):
        return True
    return False


def resolve_mention(db, root, known, doc, origin, kind, mention, prev_targets, cg):
    if kind == 'file':
        raw = clean_mention_path(mention)
        if not raw or any(c in raw for c in '<>"|?*'):
            return None
        normalized = safe_path(root, raw)
        direct = []
        if normalized:
            direct.append(normalized)
        if not raw.startswith('/'):
            joined = safe_path(root, posixpath.join(posixpath.dirname(doc), raw))
            if joined and joined not in direct:
                direct.append(joined)
        existing = [p for p in direct if known.exists(p)]
        if not existing and '/' not in raw:
            existing = known.basename(raw)
        if len(existing) == 1:
            return {'target': existing[0], 'target_line': 1, 'symbol': None,
                    'status': 'resolved', 'candidates': None}
        if len(existing) > 1:
            cands = [{'path': p, 'line': 1, 'name': p, 'kind': 'file'} for p in existing]
            return {'target': None, 'target_line': None, 'symbol': None,
                    'status': 'ambiguous', 'candidates': cands}
        previous = prev_targets.get((doc, kind, mention), [])
        if previous:
            return {'target': previous[0], 'target_line': 1, 'symbol': None,
                    'status': 'missing', 'candidates': None}
        if is_known_file_path(raw) or (raw.startswith('./') and '/' in raw):
            return {'target': normalized or raw, 'target_line': 1, 'symbol': None,
                    'status': 'missing', 'candidates': None}
        if '/' not in raw:
            base = known.basename(raw)
            if len(base) > 1:
                cands = [{'path': p, 'line': 1, 'name': p, 'kind': 'file'} for p in base]
                return {'target': None, 'target_line': None, 'symbol': None,
                        'status': 'ambiguous', 'candidates': cands}
        return None
    cands = local_candidates(db, mention)
    if origin == 'explicit' and len(cands) != 1 and cg and cg.usable:
        cg_cands = cg.query_symbol(mention)
        if cg_cands:
            cands = [c for c in cg_cands if known.exists(safe_path(root, c['path']) or '')] or cg_cands
    if len(cands) == 1:
        candidate = cands[0]
        target = safe_path(root, candidate['path'])
        if target and known.exists(target):
            return {'target': target, 'target_line': candidate['line'],
                    'symbol': candidate.get('qualified') or candidate['name'],
                    'status': 'resolved', 'candidates': None}
    if len(cands) > 1:
        return {'target': None, 'target_line': None, 'symbol': None,
                'status': 'ambiguous', 'candidates': cands}
    previous = prev_targets.get((doc, kind, mention), [])
    if previous:
        return {'target': previous[0], 'target_line': 1, 'symbol': clean_symbol(mention),
                'status': 'missing', 'candidates': None}
    if origin == 'inferred':
        return None
    return {'target': None, 'target_line': None, 'symbol': None,
            'status': 'unresolved', 'candidates': None}
def git_head(root):
    result = git(root, ['rev-parse', 'HEAD'])
    if result is None or result.returncode != 0:
        return ''
    return result.stdout.decode('utf-8', errors='replace').strip()


def git_z_paths(result):
    if result is None or result.returncode != 0:
        return []
    return [os.fsdecode(p) for p in result.stdout.split(b'\0') if p]


def git_changed_now(root):
    head = git_head(root)
    changed = set()
    if head:
        changed.update(git_z_paths(git(root, ['diff', '--name-only', '-z', 'HEAD'])))
    changed.update(git_z_paths(git(root, ['ls-files', '--others', '--exclude-standard', '-z'])))
    return head, sorted(changed)


def git_save_baseline(db, root):
    head, changed = git_changed_now(root)
    db.execute('DELETE FROM git_baseline')
    rows = []
    for rel in changed:
        norm = safe_path(root, rel)
        if not norm:
            continue
        fp = fingerprint(root / norm)
        if fp:
            rows.append((norm, fp))
    db.executemany('INSERT INTO git_baseline VALUES (?, ?)', rows)
    meta_set(db, 'git_head', head)


def git_changed_since(root, db):
    stored = meta_get(db, 'git_head')
    head = git_head(root)
    changed = set()
    if head:
        if stored and stored != head:
            changed.update(git_z_paths(git(root, ['diff', '--name-only', '-z', stored, head])))
        changed.update(git_z_paths(git(root, ['diff', '--name-only', '-z', 'HEAD'])))
    changed.update(git_z_paths(git(root, ['ls-files', '--others', '--exclude-standard', '-z'])))
    baseline = dict(db.execute('SELECT path, hash FROM git_baseline'))
    result = []
    for rel in sorted(changed):
        norm = safe_path(root, rel)
        if not norm:
            continue
        cur = fingerprint(root / norm)
        if norm in baseline and baseline[norm] == cur:
            continue
        result.append((norm, cur is None))
    return result


def insert_ref(db, root, row, prev_baselines, prev_mentions, prev_targets, cg, known):
    doc, section_line, line, origin, kind, mention = row
    resolved = resolve_mention(db, root, known, doc, origin, kind, mention, prev_targets, cg)
    if resolved is None:
        return False
    target = resolved['target']
    baseline = None
    if target:
        key = (doc, kind, mention, target)
        if key in prev_baselines:
            baseline = prev_baselines[key]
        elif prev_mentions.get((doc, kind, mention)):
            # Symbol or path moved: keep the section flagged until acknowledged.
            baseline = 'target-changed'
        else:
            baseline = fingerprint(root / target) if (root / target).is_file() else None
    candidates = resolved.get('candidates')
    db.execute(
        'INSERT OR REPLACE INTO refs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (doc, section_line, line, origin, kind, mention, target, resolved.get('target_line'),
         resolved.get('symbol'), resolved['status'],
         json.dumps(candidates, ensure_ascii=False, sort_keys=True) if candidates else None, baseline))
    return True


def index(root, full=False, no_codegraph=False):
    paths = files(root)
    known = RepoFiles(root, paths)
    db = connect(root)
    old_docs = dict(db.execute('SELECT path, hash FROM documents'))
    old_refs = db.execute(
        'SELECT doc, section_line, line, origin, kind, mention FROM refs '
        'ORDER BY doc, line, origin, kind, mention').fetchall()
    old_refs_by_doc = {}
    for row in old_refs:
        old_refs_by_doc.setdefault(row[0], []).append(row)
    prev_baselines = {}
    prev_mentions = {}
    prev_targets = {}
    for doc, kind, mention, target, baseline in db.execute(
            'SELECT doc, kind, mention, target, baseline FROM refs'):
        if target:
            prev_baselines[(doc, kind, mention, target)] = baseline
            prev_targets.setdefault((doc, kind, mention), []).append(target)
            if baseline:
                prev_mentions.setdefault((doc, kind, mention), []).append(baseline)
    cg_info = codegraph_status(root, disabled=no_codegraph)
    cg = CodeGraphContext(root, db, cg_info)
    updated = unchanged = removed = ref_count = section_count = 0
    processed = set()
    symbols = scan_symbols(root, paths)
    with db:
        db.execute('DELETE FROM symbols')
        db.executemany('INSERT INTO symbols VALUES (?, ?, ?, ?, ?)', symbols)
        db.execute('DELETE FROM refs')
        for name in sorted(paths):
            if Path(name).suffix.lower() not in DOC_EXTS:
                continue
            path = root / name
            try:
                if path.is_symlink() or path.stat().st_size > 2_000_000:
                    continue
                raw = path.read_bytes()
                text = raw.decode('utf-8')
                digest = hashlib.sha256(raw).hexdigest()
            except (OSError, UnicodeError):
                continue
            processed.add(name)
            if not full and old_docs.get(name) == digest:
                unchanged += 1
                for row in old_refs_by_doc.get(name, []):
                    if insert_ref(db, root, row, prev_baselines, prev_mentions, prev_targets, cg, known):
                        ref_count += 1
                section_count += db.execute('SELECT count(*) FROM sections WHERE path=?', (name,)).fetchone()[0]
                continue
            updated += 1
            parsed = parse_sections(text)
            db.execute('DELETE FROM sections WHERE path=?', (name,))
            for title, line, end_line, level, body in parsed:
                db.execute('INSERT INTO sections VALUES (?, ?, ?, ?, ?, ?, ?)',
                           (name, line, end_line, level, title, body,
                            hashlib.sha256(body.encode('utf-8')).hexdigest()))
                section_count += 1
                for row in extract_mentions(name, line, body):
                    mention_line, origin, kind, mention = row
                    if insert_ref(db, root, (name, line, mention_line, origin, kind, mention),
                                  prev_baselines, prev_mentions, prev_targets, cg, known):
                        ref_count += 1
            db.execute('INSERT OR REPLACE INTO documents VALUES (?, ?)', (name, digest))
        for name in sorted(set(old_docs) - processed):
            db.execute('DELETE FROM sections WHERE path=?', (name,))
            db.execute('DELETE FROM documents WHERE path=?', (name,))
            removed += 1
        meta_set(db, 'codegraph_status', json.dumps(cg_info, sort_keys=True))
        if meta_get(db, 'git_head') is None:
            git_save_baseline(db, root)
    print(describe_codegraph(cg_info))
    if cg.capped:
        print('CodeGraph symbol lookup cap reached during indexing; some unresolved symbols were not queried. '
              'Run index again to continue from cached results.')
    print('Indexed %d sections and %d references (%d documents updated, %d unchanged, %d removed).' % (
        section_count, ref_count, updated, unchanged, removed))
    db.close()


def search(root, query):
    db = require_index(root)
    words = query.casefold().split()
    if not words:
        raise SystemExit('Enter search terms.')
    matches = []
    for path, line, title, body in db.execute('SELECT path, line, title, body FROM sections'):
        content = (title + '\n' + body).casefold()
        score = sum(content.count(w) for w in words)
        if score:
            matches.append((score, path, line, title, body))
    for score, path, line, title, body in sorted(matches, key=lambda m: (-m[0], m[1], m[2]))[:20]:
        print(f'{path}:{line} - {title}\n{body[:1200]}\n')
    if not matches:
        print('No matching sections.')
    db.close()


def ref_rows(db, where='', params=()):
    return db.execute(
        'SELECT doc, section_line, line, origin, kind, mention, target, target_line, symbol, '
        'status, candidates, baseline FROM refs ' + where +
        ' ORDER BY doc, line, origin, kind, mention', params).fetchall()


def parse_candidates(value):
    if not value:
        return []
    try:
        items = json.loads(value)
        return items if isinstance(items, list) else []
    except ValueError:
        return []


def ref_changed(root, row):
    doc, section_line, line, origin, kind, mention, target, target_line, symbol, status, candidates, baseline = row
    if not target:
        return False
    current = fingerprint(root / target)
    return current != baseline


def format_ref(root, row, short=False):
    doc, section_line, line, origin, kind, mention, target, target_line, symbol, status, candidates, baseline = row
    label = f"{origin} {kind} `{mention}`"
    if status == 'resolved':
        where = f"{target}:{target_line or 1}"
        if symbol and kind == 'symbol':
            where += f" ({symbol})"
        text = f"{label} -> {where}"
    elif status == 'ambiguous':
        parts = []
        for c in parse_candidates(candidates):
            parts.append(f"{c.get('path')}:{c.get('line', 1)} {c.get('name', '')}".strip())
        text = f"{label} -> ambiguous, review needed: " + '; '.join(parts)
    elif status == 'missing':
        text = f"{label} -> missing: {target or mention}"
    else:
        text = f"{label} -> unresolved"
    if ref_changed(root, row):
        text += ' [changed since baseline]'
    return text


def find_section(db, doc, line=None):
    rows = db.execute(
        'SELECT path, line, end_line, level, title, body FROM sections WHERE path=? ORDER BY line',
        (doc,)).fetchall()
    if not rows:
        return []
    if line is None:
        return rows
    for row in rows:
        if row[1] <= line <= (row[2] or row[1]):
            return [row]
    return []


def section(root, doc, line=None):
    db = require_index(root)
    norm = safe_path(root, doc) or doc.replace('\\', '/')
    rows = find_section(db, norm, line)
    if not rows:
        raise SystemExit(f'No indexed section found for {norm}' + (f':{line}' if line else '') + '. Run index first.')
    for path, start, end_line, level, title, body in rows:
        print(f'{path}:{start}-{end_line or start} - {title}')
        if line is not None:
            print(body)
        refs = ref_rows(db, 'WHERE doc=? AND section_line=?', (path, start))
        if refs:
            print('Code references:')
            for row in refs:
                print('  - ' + format_ref(root, row))
        elif line is not None:
            print('Code references: none found (static analysis may miss implicit links).')
    db.close()


def backlinks(root, target):
    db = require_index(root)
    norm = safe_path(root, target) or target.replace('\\', '/')
    matches = []
    for row in ref_rows(db):
        doc, section_line, line, origin, kind, mention, rtarget, target_line, symbol, status, candidates, baseline = row
        hit = False
        if rtarget and (rtarget == norm or rtarget == target or
                        ('/' not in target and posixpath.basename(rtarget) == target)):
            hit = True
        elif symbol and symbol_matches(target, symbol):
            hit = True
        elif mention and (mention == target or symbol_matches(target, mention)):
            hit = True
        if hit:
            matches.append(row)
    if not matches:
        print(f'No document references matched {target}. Static links only cover indexed Markdown and resolvable mentions.')
        db.close()
        return
    for row in matches:
        print(f'{row[0]}:{row[2]} - section at line {row[1]} - {format_ref(root, row)}')
    db.close()
def codegraph_node_file(cg, rel):
    if not cg or not cg.usable:
        return [], []
    result = codegraph_exec(cg.binary, ['node', '--file', rel, '--symbols-only', '--path', str(cg.root)])
    if result is None or result.returncode != 0:
        return [], []
    text = result.stdout.decode('utf-8', errors='replace')
    deps = []
    header = re.search(r'used by \d+ files?:?\s*(.*)', text)
    if header:
        deps = re.findall(r'[\w./-]+\.(?:kt|kts|java|py|ts|tsx|js|jsx|rs|go|cs|swift|c|cc|cpp|h|hpp)\b',
                          header.group(1))
    symbols = re.findall(r'^- `([A-Za-z_$][\w$]*)`', text, re.M)
    return sorted(set(deps)), symbols


def codegraph_relations(cg, symbol_rows, changed_files, changed_paths):
    related, warnings = [], []
    if not cg or not cg.usable or not changed_paths:
        return related, warnings
    changed_set = set(changed_paths)
    for rel in sorted(changed_paths)[:10]:
        deps, _ = codegraph_node_file(cg, rel)
        for dep in deps:
            if dep in changed_set:
                continue
            rows = ref_rows(cg.db, 'WHERE target=?', (dep,))
            for row in rows:
                if row[9] == 'resolved':
                    related.append((row[0], row[2], row[1],
                                    f'references {dep}, which CodeGraph lists as using changed {rel}'))
    if len(changed_paths) > 10:
        warnings.append(f'CodeGraph related-file check capped at 10 changed files (saw {len(changed_paths)}).')
    unique_symbols = {}
    for row in symbol_rows:
        if row[9] != 'resolved' or not row[6]:
            continue
        key = (row[5], row[6])
        unique_symbols.setdefault(key, []).append(row)
    checked = 0
    for (mention, target_file), rows in sorted(unique_symbols.items())[:12]:
        checked += 1
        name = clean_symbol(mention).split('.')[-1].split('::')[-1]
        for direction in ('callers', 'callees'):
            data = codegraph_json(cg.root, cg.binary,
                                  [direction, '--json', '--limit', '10', '--file', target_file, name])
            if not isinstance(data, dict):
                continue
            for definition in data.get('definitions', []) or []:
                for item in definition.get(direction, []) or []:
                    fpath = item.get('filePath')
                    if fpath in changed_set:
                        for row in rows:
                            related.append((row[0], row[2], row[1],
                                            f'references {mention}, whose {direction[:-1]} appear in changed {fpath}'))
    if len(unique_symbols) > 12:
        warnings.append(f'CodeGraph caller/callee check capped at 12 symbols (saw {len(unique_symbols)}).')
    dedup = {}
    for item in related:
        dedup[(item[0], item[1], item[3])] = item
    return sorted(dedup.values()), warnings


def stale(root):
    db = require_index(root)
    changes, missing, unresolved, related = [], [], [], []
    rows = ref_rows(db)
    for row in rows:
        doc, section_line, line, origin, kind, mention, target, target_line, symbol, status, candidates, baseline = row
        if status == 'resolved' and target:
            current = fingerprint(root / target)
            if current != baseline:
                changes.append(f'{doc}:{line} - referenced file changed or disappeared: {target}')
        elif status == 'missing':
            if baseline is None or fingerprint(root / target) != baseline:
                missing.append(f'{doc}:{line} - referenced file missing: {target or mention}')
        elif status in ('ambiguous', 'unresolved'):
            unresolved.append((doc, line, origin, kind, mention, status, candidates))
    doc_changes = []
    for path, old_hash in db.execute('SELECT path, hash FROM documents ORDER BY path'):
        if fingerprint(root / path) != old_hash:
            doc_changes.append(f'{path} - documentation changed since index; run index')
    source_changed = []
    try:
        git_status = git(root, ['rev-parse', '--is-inside-work-tree'])
        if git_status is not None and git_status.returncode == 0:
            source_changed = [p for p, deleted in git_changed_since(root, db)
                              if Path(p).suffix.lower() not in DOC_EXTS]
    except OSError:
        pass
    stored_cg = None
    raw_cg = meta_get(db, 'codegraph_status')
    if raw_cg:
        try:
            stored_cg = json.loads(raw_cg)
        except ValueError:
            stored_cg = None
    if stored_cg and stored_cg.get('state') == 'disabled':
        cg_info = stored_cg
    else:
        cg_info = codegraph_status(root)
    if cg_info.get('state') not in ('ok', 'disabled'):
        print(describe_codegraph(cg_info))
    cg = CodeGraphContext(root, db, cg_info)
    warnings = []
    if source_changed:
        symbol_rows = [r for r in rows if r[4] == 'symbol']
        related, warnings = codegraph_relations(cg, symbol_rows, None, source_changed)
    if not changes and not missing and not doc_changes and not related and not unresolved:
        print('No changes to explicitly referenced files detected; other changes may affect documentation.')
        db.close()
        return
    for message in changes:
        print(message)
    for message in missing:
        print(message)
    for message in doc_changes:
        print(message)
    if related:
        print('Potentially related sections (Git + CodeGraph; review needed, inferred rather than proof):')
        for doc, line, section_line, reason in related:
            print(f'{doc}:{line} - {reason}')
    if unresolved:
        print(f'Unresolved or ambiguous references ({len(unresolved)}; static analysis limits, not linked):')
        for doc, line, origin, kind, mention, status, candidates in unresolved[:30]:
            extra = ''
            if status == 'ambiguous':
                parts = [f"{c.get('path')}:{c.get('line', 1)} {c.get('name', '')}".strip()
                         for c in parse_candidates(candidates)]
                extra = ' - candidates: ' + '; '.join(parts)
            print(f'{doc}:{line} - {origin} {kind} `{mention}` {status}{extra}')
        if len(unresolved) > 30:
            print(f'... and {len(unresolved) - 30} more unresolved/ambiguous references.')
    for warning in warnings or []:
        print('Limit: ' + warning)
    if not cg.usable:
        print('Limit: CodeGraph is not available/current; caller, callee and related-file propagation were not checked.')
    print('Limit: static links cover explicit paths, resolvable symbols and selected CodeGraph relations; '
          'dynamic calls, generated code and unmentioned behavior may still affect these sections.')
    db.close()


def acknowledge(root):
    db = require_index(root)
    rows = db.execute('SELECT doc, line, origin, kind, mention, target, baseline FROM refs').fetchall()
    with db:
        for doc, line, origin, kind, mention, target, baseline in rows:
            current = fingerprint(root / target) if target else None
            db.execute(
                'UPDATE refs SET baseline=? WHERE doc=? AND line=? AND origin=? AND kind=? AND mention=?',
                (current, doc, line, origin, kind, mention))
        git_save_baseline(db, root)
    print('Reference baseline updated for %d references.' % len(rows))
    db.close()


def evidence(root, doc, line=None):
    db = require_index(root)
    norm = safe_path(root, doc) or doc.replace('\\', '/')
    rows = find_section(db, norm, line)
    if not rows:
        raise SystemExit(f'No indexed section found for {norm}' + (f':{line}' if line else '') + '.')
    for path, start, end_line, level, title, body in rows:
        print(f'Section {path}:{start}-{end_line or start} - {title}')
        for offset, text in enumerate(body.splitlines()):
            print(f'{start + offset:5d}  {text}')
        refs = ref_rows(db, 'WHERE doc=? AND section_line=?', (path, start))
        print('Source evidence (verify claims against this code; static links can be incomplete):')
        if not refs:
            print('  No linked references found in this section.')
        for row in refs:
            print('  - ' + format_ref(root, row))
            if row[9] == 'resolved' and row[6]:
                target_line = row[7] or 1
                try:
                    source = (root / row[6]).read_text(encoding='utf-8', errors='replace').splitlines()
                except OSError:
                    source = []
                if source:
                    lo = max(1, target_line - 2)
                    hi = min(len(source), target_line + 5) if row[4] == 'symbol' else min(len(source), 8)
                    for number in range(lo, hi + 1):
                        print(f'      {row[6]}:{number}: {source[number - 1][:160]}')
        ambiguous = [r for r in refs if r[9] in ('ambiguous', 'unresolved')]
        if ambiguous:
            print(f'  {len(ambiguous)} unresolved/ambiguous reference(s) need review; they are not linked to code.')
    db.close()


def codegraph_command(root, query):
    info = codegraph_status(root)
    print(describe_codegraph(info))
    binary = info.get('binary')
    if not info.get('available') or info.get('state') not in ('ok', 'stale'):
        print('Fallback: local symbol matches (no callers/callees; inspect source manually):')
        try:
            db = require_index(root)
        except SystemExit:
            print('  No local index. Run index first for local fallback search.')
            return
        words = [w.casefold() for w in query.split() if w]
        matches = []
        for name, qualified, kind, path, line in db.execute(
                'SELECT name, qualified, kind, path, line FROM symbols'):
            hay = (name + ' ' + qualified).casefold()
            if any(w in hay for w in words):
                matches.append((path, line, name, kind))
        db.close()
        for path, line, name, kind in sorted(set(matches))[:20]:
            print(f'  - {path}:{line} {name} ({kind}) [local-scan]')
        if not matches:
            print('  No local symbol matches.')
        return
    data = codegraph_json(root, binary,
                          ['context', '--format', 'json', '-n', '8', '--path', str(root), query])
    if not isinstance(data, dict):
        print('CodeGraph context query failed; use local search and source files as fallback.')
        return
    print(f"Query: {data.get('query', query)}")
    print(f"Summary: {data.get('summary', '')}")
    entries = data.get('entryPoints') or data.get('nodes') or []
    print('Symbols:')
    for node in entries[:8]:
        print(f"  - {node.get('filePath')}:{node.get('startLine')} {node.get('name')} ({node.get('kind')})")
    relations = data.get('edges') or []
    if relations:
        nodes = {n.get('id'): n for n in data.get('nodes', []) + entries if isinstance(n, dict)}
        print('Relationships:')
        for edge in relations[:15]:
            source = nodes.get(edge.get('source'), {}).get('name', edge.get('source'))
            target = nodes.get(edge.get('target'), {}).get('name', edge.get('target'))
            line = edge.get('line')
            print(f"  - {source} --{edge.get('kind')}--> {target}" + (f' (line {line})' if line else ''))
    files = data.get('relatedFiles') or []
    if files:
        print('Related files: ' + ', '.join(files[:12]))
    if entries:
        top = entries[0]
        name = top.get('name')
        fpath = top.get('filePath')
        for direction in ('callers', 'callees'):
            result = codegraph_json(root, binary,
                                    [direction, '--json', '--limit', '8', '--file', fpath,
                                     '--path', str(root), name])
            print(f"{direction.capitalize()} of {name} ({fpath}:{top.get('startLine')}):")
            if not isinstance(result, dict):
                print('  (query failed)')
                continue
            items = []
            for definition in result.get('definitions', []) or []:
                for item in definition.get(direction, []) or []:
                    items.append(item)
            if not items:
                print(f'  (none within CodeGraph limit)')
            for item in items[:8]:
                print(f"  - {item.get('filePath')}:{item.get('startLine')} {item.get('name')} ({item.get('kind')})")
    print('Treat CodeGraph results as navigation aid; verify current behavior in source. '
          'Static graphs miss dynamic dispatch, configuration and unindexed files.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=[
        'index', 'refresh', 'search', 'stale', 'acknowledge', 'section', 'backlinks',
        'evidence', 'codegraph'])
    parser.add_argument('root', type=Path)
    parser.add_argument('args', nargs='*')
    parser.add_argument('--full', action='store_true', help='reparse every Markdown document')
    parser.add_argument('--no-codegraph', action='store_true', help='do not call CodeGraph during index')
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error('root must be an existing directory')
    rest = args.args
    if args.command == 'search':
        query = ' '.join(rest).strip()
        if not query:
            parser.error('search needs a query')
        search(root, query)
    elif args.command in ('index', 'refresh'):
        index(root, full=args.full and args.command == 'index', no_codegraph=args.no_codegraph)
    elif args.command == 'stale':
        stale(root)
    elif args.command == 'acknowledge':
        acknowledge(root)
    elif args.command == 'section':
        if not rest:
            parser.error('section needs a document path')
        line = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else None
        section(root, rest[0], line)
    elif args.command == 'backlinks':
        if not rest:
            parser.error('backlinks needs a file path or symbol')
        backlinks(root, ' '.join(rest))
    elif args.command == 'evidence':
        if not rest:
            parser.error('evidence needs a document path')
        line = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else None
        evidence(root, rest[0], line)
    else:
        if not rest:
            parser.error('codegraph needs a query')
        codegraph_command(root, ' '.join(rest))


if __name__ == '__main__':
    main()
