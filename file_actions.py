"""Bounded document search and session-scoped result selection."""
import os
import re
import time
import string
import json
from pathlib import Path
from task_control import checkpoint

EXTENSIONS = {'.pdf', '.txt', '.md', '.docx', '.xlsx', '.csv', '.pptx', '.png', '.jpg', '.jpeg', '.mp3', '.mp4'}
EXTENSIONS |= {'.py', '.js', '.html', '.css', '.json', '.xml', '.log', '.doc', '.xls', '.ppt', '.odt', '.ods', '.rtf', '.wav', '.mkv', '.webp', '.gif'}
BLOCKED_DIRS = {'windows', 'program files', 'program files (x86)', 'programdata', 'appdata',
                '$recycle.bin', 'system volume information', 'node_modules', '__pycache__',
                'private', 'secrets', 'credentials', 'passwords', 'venv', 'recovery', 'config.msi'}


def permitted(path):
    path = Path(path)
    if any(part.startswith('.') or part.casefold() in BLOCKED_DIRS for part in path.parts):
        return False
    if re.search(r'(?:password|secret|credential|token|private[_ -]?key|id_rsa|id_ed25519)', path.name, re.I):
        return False
    if path.suffix.casefold() in {'.pem', '.key', '.pfx', '.kdbx', '.env'}:
        return False
    try:
        policy = json.loads((Path(__file__).parent/'privacy_config.json').read_text(encoding='utf-8'))
        if any(path.resolve().is_relative_to(Path(p).expanduser().resolve()) for p in policy.get('excluded_paths', [])):
            return False
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError):
        return False  # Do not search when the user's privacy policy is unreadable.
    # Skip other Windows users' profiles.
    parts = path.parts
    for i, part in enumerate(parts[:-1]):
        if part.casefold() == 'users' and i+1 < len(parts) and parts[i+1].casefold() != Path.home().name.casefold():
            return False
    # Never follow junctions or symlinks into excluded locations.
    try:
        if path.is_symlink() or getattr(path.stat(), 'st_file_attributes', 0) & 0x400:
            return False
    except OSError:
        return False
    return True


class FileSession:
    def __init__(self, roots=None, opener=None):
        home = Path.home()
        self.roots = roots or {
            'downloads': home / 'Downloads',
            'documents': home / ('Documents' if (home / 'Documents').exists() else 'OneDrive/Documents'),
            'desktop': home / ('OneDrive/Desktop' if (home / 'OneDrive/Desktop').exists() else 'Desktop'),
        }
        self.opener = opener or os.startfile
        self.drive_roots = ([Path(f'{letter}:/') for letter in string.ascii_uppercase
                             if Path(f'{letter}:/').is_dir()] if roots is None else list(roots.values()))
        self.results = []
        self.selected = None
        self.history = []

    def clear(self):
        self.results = []
        self.selected = None
        self.history = []

    def remember(self, text, result):
        self.history.append({'user': text[:500], 'result': result[:1500]})
        self.history = self.history[-6:]

    def snapshot(self):
        files = []
        for i, path in enumerate(self.results):
            try:
                files.append({'id': str(i+1), 'name': path.name, 'modified': path.stat().st_mtime})
            except OSError:
                pass
        return {'files': files, 'selected': str(self.selected+1) if self.selected is not None else None,
                'recent_conversation': self.history}

    def search(self, query, location):
        checkpoint()
        if location not in {*self.roots, 'all', 'system'} or not query.strip():
            raise ValueError('Invalid search')
        roots = list(self.roots.values()) if location in {'all','system'} else [self.roots[location]]
        if location == 'system':
            roots += self.drive_roots
        matches = {}
        count = 0
        started = time.monotonic()
        limit = 200000 if location == 'system' else 10000
        self.selected = None
        for root in roots:
            for base, dirs, files in os.walk(root, followlinks=False):
                checkpoint()
                dirs[:] = [d for d in dirs if permitted(Path(base)/d)]
                for name in files:
                    if count % 100 == 0:
                        checkpoint()
                    count += 1
                    path = Path(base)/name
                    if query.casefold() in name.casefold() and path.suffix.casefold() in EXTENSIONS and permitted(path):
                        try:
                            resolved = path.resolve()
                            if resolved.is_relative_to(root.resolve()):
                                matches[resolved] = path.stat().st_mtime
                        except OSError:
                            pass
                    if count >= limit or time.monotonic()-started >= 30:
                        break
                if count >= limit or time.monotonic()-started >= 30:
                    break
            if count >= limit or time.monotonic()-started >= 30:
                break
        # Keep the newest five matches, so newest selection is meaningful within the scan.
        self.results = sorted(matches, key=lambda p: (-matches[p], str(p)))[:5]
        return {'files': self.snapshot()['files'], 'truncated': count >= limit or time.monotonic()-started >= 30 or len(matches) > 5}

    def select_newest(self):
        available = self.snapshot()['files']
        if not available:
            return {'error': 'No available file results. Search first.'}
        newest = max(available, key=lambda f: f['modified'])
        self.selected = int(newest['id'])-1
        return {'selected': newest, 'message': f"The newest result is {newest['name']}."}

    def open_result(self, index):
        checkpoint()
        if not 0 <= index < len(self.results):
            return 'Please search for a file first, or choose a number from the results.'
        target = self.results[index]
        resolved = target.resolve()
        if not permitted(target) or not permitted(resolved) or not any(resolved.is_relative_to(root.resolve()) for root in [*self.roots.values(), *self.drive_roots]):
            return 'That file is outside the permitted folders.'
        if not target.is_file() or target.suffix.casefold() not in EXTENSIONS:
            return 'That document is no longer available or its file type is unsupported.'
        try:
            if target.suffix.lower() in {'.py','.js','.html','.css','.json','.xml'} and self.opener == os.startfile:
                from desktop_tools import launch_app
                result = launch_app('vs code', target)
                if not result.startswith('Opening '):
                    return result
            else:
                self.opener(str(target))
        except OSError:
            return f'Windows could not open {target.name}. Check its default application.'
        self.selected = index
        return f'Opening {target.name}.\n{target}'

    def handle(self, text):
        text = text.casefold().strip().rstrip('.!?')
        text = re.sub(r'\s*&\s*', ' and ', text)
        text = re.sub(r'^(?:hey|hello) jarvis[, ]*', '', text)
        text = re.sub(r'^please ', '', text)
        prefix = re.fullmatch(r'(?:from|in|on) (?:my |the )?(downloads?|documents?|desktop|system|computer|pc)[, ]+open (.+)', text)
        if prefix:
            text = f'open {prefix.group(2)} from {prefix.group(1)}'
        if re.search(r'\b(?:and|then)\s+(?:open|search|write|create|find|switch|type)\b', text):
            return None  # Let the planner handle an actual multi-action request.
        if text in {"that's all", 'that is all', 'stop listening', 'quit', 'exit'}:
            self.clear()
            return None
        selection = re.fullmatch(r'open (?:number |the )?(first|second|third|fourth|fifth|one|two|three|four|five|[1-5])(?: one| file)?', text)
        if selection:
            word = selection.group(1)
            names = ['first', 'second', 'third', 'fourth', 'fifth'] if word in {'first', 'second', 'third', 'fourth', 'fifth'} else ['one', 'two', 'three', 'four', 'five']
            index = int(word)-1 if word.isdigit() else names.index(word)
            return self.open_result(index)
        if text in {'open it', 'open that', 'open that one'}:
            if self.selected is not None:
                return self.open_result(self.selected)
            if len(self.results) == 1:
                return self.open_result(0)
            return 'Which file? Say open number one, two, three, four, or five.' if self.results else 'Please name the file you want me to find first.'
        if text in {'which is newest', 'which is the newest', 'which one is newest', 'which one is the newest', 'which one is latest'}:
            result = self.select_newest()
            return result.get('message', result.get('error'))
        match = re.fullmatch(r'open (?:my |the )?(.+?)(?: (?:in|from|on) (?:my |the )?(downloads?|documents?|desktop|system|computer|pc))?', text)
        if not match:
            return None
        query, location = match.groups()
        # Known applications and the existing latest-PDF command retain their handlers.
        if query in {'notepad', 'calculator', 'calc', 'browser', 'chrome', 'edge', 'vs code', 'visual studio code'} or re.search(r'\b(?:latest|newest|most recent)\b', query):
            return None
        query = re.sub(r'^file (?:called |named )?', '', query).strip()
        if not query:
            return 'What is the filename?'
        location = ('downloads' if location in {'download','downloads'} else 'documents' if location in {'document','documents'} else 'system' if location in {'system','computer','pc'} else location) or 'system'
        result = self.search(query, location)
        if len(self.results) == 1:
            return self.open_result(0)
        if not self.results:
            return f'No supported documents matching {query} found in the searched folders.'
        return 'Several files match. Say open number one, two, three, four, or five.\n' + '\n'.join(f'{i+1}. {p.name} ({p.parent})' for i,p in enumerate(self.results))
