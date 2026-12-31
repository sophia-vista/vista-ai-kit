#!/usr/bin/env python3
"""Small local Markdown section index for evidence-backed documentation work."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

SKIP = {'.git', '.vista-docs', 'node_modules', 'build', 'dist', '.venv', 'venv', 'vendor'}
HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*#*\s*$')
MENTION = re.compile(r'(?<![\w/.-])(?:[\w.-]+/)+[\w.\-/]+|(?<![\w/.-])[\w.-]+\.(?:kt|kts|java|py|ts|tsx|js|jsx|rs|go|md)\b')


def files(root):
    try:
        result = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
                                check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        paths = set(os.fsdecode(p) for p in result.stdout.split(b'\0') if p)
        ignored = subprocess.run(['git', '-C', str(root), 'check-ignore', '--no-index', '-z', '--stdin'],
                                 input=b'\0'.join(os.fsencode(p) for p in paths) + b'\0', stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
        paths -= {os.fsdecode(p) for p in ignored.stdout.split(b'\0') if p}
        return sorted(p for p in paths if not set(Path(p).parts) & SKIP)
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise SystemExit('Git is required to respect ignore rules. Install Git and run in a Git repository.')


def fingerprint(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return None


def sections(text):
    headings, title, start, body, fence = [], '(introduction)', 1, [], None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r'^\s*(`{3,}|~{3,})', line)
        if marker:
            char = marker.group(1)[0]
            if fence is None:
                fence = (char, len(marker.group(1)))
            elif fence[0] == char and len(marker.group(1)) >= fence[1]:
                fence = None
        match = HEADING.match(line) if fence is None and not marker else None
        if match:
            if body:
                yield title, start, '\n'.join(body)
            level = len(match.group(1))
            headings = [h for h in headings if h[0] < level]
            headings.append((level, match.group(2)))
            title, start, body = ' > '.join(h[1] for h in headings), number, [line]
        else:
            body.append(line)
    if body:
        yield title, start, '\n'.join(body)


def connect(root):
    cache = root / '.vista-docs'
    cache.mkdir(exist_ok=True)
    (cache / '.gitignore').write_text('*\n', encoding='utf-8')
    db = sqlite3.connect(cache / 'index.sqlite3')
    db.executescript('CREATE TABLE IF NOT EXISTS sections (path TEXT, line INTEGER, title TEXT, body TEXT);'
                     'CREATE TABLE IF NOT EXISTS refs (doc TEXT, line INTEGER, target TEXT, hash TEXT);')
    return db


def index(root):
    paths = files(root)
    known = set(paths)
    db = connect(root)
    previous = {(doc, target): old for doc, target, old in db.execute('SELECT doc, target, hash FROM refs')}
    with db:
        db.execute('DELETE FROM sections')
        db.execute('DELETE FROM refs')
        for name in paths:
            if not name.lower().endswith(('.md', '.markdown')):
                continue
            path = root / name
            try:
                if path.is_symlink() or path.stat().st_size > 2_000_000:
                    continue
                text = path.read_text(encoding='utf-8')
            except (OSError, UnicodeError):
                continue
            for title, line, body in sections(text):
                db.execute('INSERT INTO sections VALUES (?, ?, ?, ?)', (name, line, title, body))
                for mention in set(MENTION.findall(body)):
                    candidates = [mention, os.path.normpath(os.path.join(os.path.dirname(name), mention))]
                    for target in dict.fromkeys(candidates):
                        if target != name and ((target in known and (root / target).is_file() and not (root / target).is_symlink()) or (name, target) in previous):
                            db.execute('INSERT INTO refs VALUES (?, ?, ?, ?)', (name, line, target, previous.get((name, target), fingerprint(root / target))))
    print('Indexed %d sections and %d explicit file mentions.' % (
        db.execute('SELECT count(*) FROM sections').fetchone()[0], db.execute('SELECT count(*) FROM refs').fetchone()[0]))


def require_index(root):
    if not (root / '.vista-docs/index.sqlite3').is_file():
        raise SystemExit('No index found. Run index first.')
    return connect(root)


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
        print(f'{path}:{line} — {title}\n{body[:1200]}\n')
    if not matches:
        print('No matching sections.')


def stale(root):
    db = require_index(root)
    changes = [(doc, line, target) for doc, line, target, old in db.execute('SELECT doc, line, target, hash FROM refs')
               if fingerprint(root / target) != old]
    for doc, line, target in changes:
        print(f'{doc}:{line} — referenced file changed or disappeared: {target}')
    if not changes:
        print('No changes to explicitly referenced files detected; other changes may affect documentation.')


def acknowledge(root):
    db = require_index(root)
    with db:
        for doc, line, target in db.execute('SELECT doc, line, target FROM refs').fetchall():
            db.execute('UPDATE refs SET hash = ? WHERE doc = ? AND line = ? AND target = ?',
                       (fingerprint(root / target), doc, line, target))
    print('Reference baseline updated.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['index', 'search', 'stale', 'acknowledge'])
    parser.add_argument('root', type=Path)
    parser.add_argument('query', nargs='?')
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error('root must be an existing directory')
    if args.command == 'search':
        if not args.query:
            parser.error('search needs a query')
        search(root, args.query)
    elif args.command == 'index':
        index(root)
    elif args.command == 'stale':
        stale(root)
    else:
        acknowledge(root)


if __name__ == '__main__':
    main()
