"""Bounded document search and session-scoped result selection."""
import os
import re
from pathlib import Path

EXTENSIONS = {'.pdf', '.txt', '.md', '.docx', '.xlsx', '.csv', '.pptx', '.png', '.jpg', '.jpeg', '.mp3', '.mp4'}


class FileSession:
    def __init__(self, roots=None, opener=None):
        home = Path.home()
        self.roots = roots or {
            'downloads': home / 'Downloads',
            'documents': home / ('Documents' if (home / 'Documents').exists() else 'OneDrive/Documents'),
            'desktop': home / ('OneDrive/Desktop' if (home / 'OneDrive/Desktop').exists() else 'Desktop'),
        }
        self.opener = opener or os.startfile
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
        if location not in {*self.roots, 'all'} or not query.strip():
            raise ValueError('Invalid search')
        roots = list(self.roots.values()) if location == 'all' else [self.roots[location]]
        matches = {}
        count = 0
        self.selected = None
        for root in roots:
            for base, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [d for d in dirs if not d.startswith('.') and not (Path(base)/d).is_symlink()]
                for name in files:
                    count += 1
                    path = Path(base)/name
                    if query.casefold() in name.casefold() and path.suffix.casefold() in EXTENSIONS and not path.is_symlink():
                        try:
                            resolved = path.resolve()
                            if resolved.is_relative_to(root.resolve()):
                                matches[resolved] = path.stat().st_mtime
                        except OSError:
                            pass
                    if count >= 10000:
                        break
                if count >= 10000:
                    break
            if count >= 10000:
                break
        # Keep the newest five matches, so newest selection is meaningful within the scan.
        self.results = sorted(matches, key=lambda p: (-matches[p], str(p)))[:5]
        return {'files': self.snapshot()['files'], 'truncated': count >= 10000 or len(matches) > 5}

    def select_newest(self):
        available = self.snapshot()['files']
        if not available:
            return {'error': 'No available file results. Search first.'}
        newest = max(available, key=lambda f: f['modified'])
        self.selected = int(newest['id'])-1
        return {'selected': newest, 'message': f"The newest result is {newest['name']}."}

    def open_result(self, index):
        if not 0 <= index < len(self.results):
            return 'Please search for a file first, or choose a number from the results.'
        target = self.results[index]
        resolved = target.resolve()
        if target.is_symlink() or not any(resolved.is_relative_to(root.resolve()) for root in self.roots.values()):
            return 'That file is outside the permitted folders.'
        if not target.is_file() or target.suffix.casefold() not in EXTENSIONS:
            return 'That document is no longer available or its file type is unsupported.'
        try:
            self.opener(str(target))
        except OSError:
            return f'Windows could not open {target.name}. Check its default application.'
        self.selected = index
        return f'Opening {target.name}.\n{target}'

    def handle(self, text):
        text = text.casefold().strip().rstrip('.!?')
        text = re.sub(r'^(?:hey|hello) jarvis[, ]*', '', text)
        text = re.sub(r'^please ', '', text)
        prefix = re.fullmatch(r'(?:from|in|on) (?:my |the )?(downloads?|documents?|desktop)[, ]+open (.+)', text)
        if prefix:
            text = f'open {prefix.group(2)} from {prefix.group(1)}'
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
        match = re.fullmatch(r'open (?:my |the )?(.+?)(?: (?:in|from|on) (?:my |the )?(downloads?|documents?|desktop))?', text)
        if not match:
            return None
        query, location = match.groups()
        # Known applications and the existing latest-PDF command retain their handlers.
        if query in {'notepad', 'calculator', 'calc', 'browser', 'chrome', 'edge', 'vs code', 'visual studio code'} or re.search(r'\b(?:latest|newest|most recent)\b', query):
            return None
        query = re.sub(r'^file (?:called |named )?', '', query).strip()
        if not query:
            return 'What is the filename?'
        roots = [self.roots['downloads' if location in {'download', 'downloads'} else 'documents' if location in {'document', 'documents'} else location]] if location else list(self.roots.values())
        self.results = []
        self.selected = None
        count = 0
        seen = set()
        for root in roots:
            for base, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [d for d in dirs if not d.startswith('.') and not (Path(base)/d).is_symlink()]
                for name in files:
                    count += 1
                    path = Path(base)/name
                    if query in name.casefold() and path.suffix.casefold() in EXTENSIONS and not path.is_symlink():
                        resolved = path.resolve()
                        if resolved.is_relative_to(root.resolve()) and resolved not in seen:
                            self.results.append(path)
                            seen.add(resolved)
                    if count >= 10000:
                        break
                if count >= 10000:
                    break
            if count >= 10000:
                break
        self.results.sort(key=lambda p: str(p).casefold())
        self.results = self.results[:5]
        if len(self.results) == 1:
            return self.open_result(0)
        if not self.results:
            return f'No supported documents matching {query} found in the searched folders.'
        return 'Several files match. Say open number one, two, three, four, or five.\n' + '\n'.join(f'{i+1}. {p.name} ({p.parent})' for i,p in enumerate(self.results))
