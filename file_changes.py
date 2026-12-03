"""Confirmed file creation/copy/move/rename. No overwrite or permanent deletion."""
import json
import os
import shutil
import uuid
import hashlib
from pathlib import Path
from file_actions import permitted
from task_control import checkpoint, confirm


def change_file(argument, session):
    data = json.loads(argument)
    operation = data.get('operation')
    if operation not in {'copy','move','rename','mkdir'}:
        raise ValueError('Supported changes: copy, move, rename, mkdir. Deletion is unavailable.')
    destination = Path(data.get('destination', '')).expanduser()
    if not destination.is_absolute():
        raise ValueError('Destination must be a full path.')
    # Validate all ancestors, including junctions and custom exclusions.
    ancestor = destination.parent
    while not ancestor.exists() and ancestor != ancestor.parent:
        ancestor = ancestor.parent
    if not permitted(ancestor) or not permitted(destination.parent) or destination.name.startswith('.'):
        raise ValueError('Destination is unavailable or excluded. Use an existing permitted parent folder.')
    if destination.exists():
        raise ValueError('Destination already exists. No files were overwritten.')
    if any(word in destination.name.casefold() for word in ('password','secret','credential','token','private')):
        raise ValueError('That destination name is excluded by the privacy policy.')
    if not any(destination.resolve().is_relative_to(p.resolve()) for p in session.drive_roots):
        raise ValueError('Destination must be on a permitted local drive.')
    source = None
    original = None
    if operation != 'mkdir':
        ref = data.get('source', 'selected')
        index = session.selected if ref == 'selected' else int(ref)-1
        if index is None or not 0 <= index < len(session.results):
            raise ValueError('Search and select a source file first.')
        source = session.results[index]
        if not source.is_file() or not permitted(source) or not permitted(source.resolve()):
            raise ValueError('The source file is unavailable or excluded.')
        if not any(source.resolve().is_relative_to(p.resolve()) for p in session.drive_roots):
            raise ValueError('Source is outside permitted drives.')
        stat = source.stat()
        original = (stat.st_size,stat.st_mtime_ns)
        if operation == 'rename' and destination.parent.resolve() != source.parent.resolve():
            raise ValueError('Rename must stay in the same folder. Use move to change folders.')
    preview = f'{operation.upper()}\n' + (f'From: {source}\n' if source else '') + f'To: {destination}\nNo overwrite. Approve only if this is the intended target.'
    if not confirm(preview):
        return 'File change was not approved. Nothing changed.'
    checkpoint()
    if destination.exists() or not permitted(destination.parent):
        raise ValueError('Destination changed. Please request the action again.')
    if source and ((source.stat().st_size,source.stat().st_mtime_ns)!=original or not permitted(source)):
        raise ValueError('Source changed during confirmation; request the action again.')
    if operation == 'mkdir':
        destination.mkdir()
    elif operation in {'move','rename'} and source.drive.casefold() == destination.drive.casefold():
        # Windows rename never replaces an existing file; cross-drive moves use exclusive copy first.
        os.rename(source,destination)
    else:
        temporary=destination.parent/('.jarvis-partial-'+uuid.uuid4().hex)
        created=False
        try:
            digest=hashlib.sha256()
            with source.open('rb') as src, temporary.open('xb') as dst:
                created=True
                while True:
                    checkpoint()
                    chunk=src.read(1024*1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    dst.write(chunk)
            with temporary.open('rb') as verify:
                actual=hashlib.file_digest(verify,'sha256').digest()
            if actual != digest.digest() or (source.stat().st_size,source.stat().st_mtime_ns)!=original:
                raise OSError('Verification failed; original was preserved.')
            checkpoint()
            os.rename(temporary,destination)
        finally:
            if created and temporary.exists():
                temporary.unlink()
        if operation in {'move','rename'}:
            source.unlink()
    if source is not None:
        session.results=[destination]
        session.selected=0
    return f'Completed {operation}: {destination.name}\n{destination}'
