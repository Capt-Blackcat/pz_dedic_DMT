"""Integrity checks for Project Zomboid transfer archives (standard library only)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path, PurePosixPath


class ValidationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def archive_dir(parent: Path, name: str) -> Path | None:
    """Resolve structural directory names case-insensitively, rejecting collisions."""
    matches = [p for p in parent.iterdir() if p.name.casefold() == name.casefold()]
    require(len(matches) <= 1, f'Ambiguous archive directory: {parent}/{name}')
    if not matches:
        return None
    path = matches[0]
    require(path.is_dir() and not path.is_symlink(), f'Invalid directory: {path}')
    return path


def digest(path: Path) -> tuple[int, str]:
    require(path.is_file() and not path.is_symlink(), f'Not a regular file: {path}')
    sha = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(block)
            size += len(block)
    return size, sha.hexdigest()


def mapped_files(mapping: list[tuple[Path, Path]], data: Path) -> dict[str, Path]:
    result = {}
    for source, destination in mapping:
        items = [source]
        if source.is_dir():
            items = sorted(source.rglob('*'))
        for path in items:
            require(not path.is_symlink(), f'Symlink in archive: {path}')
            if path.is_dir():
                continue
            require(path.is_file(), f'Invalid archive object: {path}')
            target = destination / path.relative_to(source) if source.is_dir() else destination
            key = target.relative_to(data).as_posix()
            require(key not in result, f'Duplicate destination: {key}')
            result[key] = path
    require(bool(result), 'No files to import')
    return result


def components(keys: set[str], name: str) -> set[str]:
    prefixes = {'configs': 'Server/', 'database': 'db/',
                'world': f'Saves/Multiplayer/{name}/',
                'players': f'Saves/Multiplayer/{name}_player/'}
    return {part for part, prefix in prefixes.items() if any(k.startswith(prefix) for k in keys)}


def check_full(keys: set[str], name: str) -> None:
    critical = {f'Server/{name}.ini', f'Server/{name}_SandboxVars.lua', f'db/{name}.db'}
    missing = sorted(critical - keys)
    if 'world' not in components(keys, name):
        missing.append(f'Saves/Multiplayer/{name}/ (nonempty world)')
    require(not missing, 'Incomplete full archive: ' + ', '.join(missing))


def check_sqlite(path: Path) -> None:
    """Check a private copy so SQLite recovery never modifies the source."""
    with tempfile.TemporaryDirectory(prefix='pz-sqlite-') as folder:
        copy = Path(folder) / path.name
        shutil.copyfile(path, copy)
        for suffix in ('-wal', '-shm', '-journal'):
            sidecar = path.with_name(path.name + suffix)
            if sidecar.is_file():
                shutil.copyfile(sidecar, copy.with_name(copy.name + suffix))
        with copy.open('rb') as stream:
            require(stream.read(16) == b'SQLite format 3\x00', f'Invalid SQLite header: {path}')
        try:
            conn = sqlite3.connect(copy, timeout=10)
            try:
                require(conn.execute('PRAGMA quick_check').fetchall() == [('ok',)],
                        f'SQLite integrity check failed: {path}')
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise ValidationError(f'SQLite error: {path}: {exc}') from exc


def read_manifest(path: Path, name: str) -> tuple[dict[str, tuple[int, str]], str, set[str]]:
    require(path.is_file() and not path.is_symlink(), 'Invalid manifest.json')
    try:
        doc = json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError, OSError) as exc:
        raise ValidationError(f'Invalid manifest.json: {exc}') from exc
    require(isinstance(doc, dict) and type(doc.get('format_version')) is int
            and doc['format_version'] == 1, 'Unsupported manifest version')
    require(doc.get('server') == name, 'Manifest server does not match --name')
    mode = doc.get('mode')
    require(mode in ('full', 'partial'), 'Invalid manifest mode')
    parts = doc.get('components')
    require(isinstance(parts, list) and all(isinstance(v, str) for v in parts)
            and len(parts) == len(set(parts)), 'Invalid manifest components')
    entries = doc.get('files')
    require(isinstance(entries, list) and bool(entries), 'Invalid manifest file list')
    expected = {}
    folded = set()
    for entry in entries:
        require(isinstance(entry, dict), 'Invalid manifest entry')
        key, size, sha = entry.get('path'), entry.get('size'), entry.get('sha256')
        require(isinstance(key, str) and bool(key) and '\\' not in key and '\x00' not in key,
                'Invalid manifest path')
        p = PurePosixPath(key)
        require(not p.is_absolute() and '..' not in p.parts and p.as_posix() == key
                and key != '.' and ':' not in key and key.casefold() not in folded,
                f'Invalid or duplicate manifest path: {key}')
        require(type(size) is int and size >= 0 and isinstance(sha, str)
                and re.fullmatch(r'[0-9a-fA-F]{64}', sha) is not None,
                f'Invalid manifest digest: {key}')
        expected[key] = (size, sha.lower())
        folded.add(key.casefold())
    return expected, mode, set(parts)


def verify_source(extracted: Path, mapping: list[tuple[Path, Path]], data: Path,
                  name: str, *, require_manifest: bool = False,
                  require_full: bool = False, report=print) -> dict[str, tuple[int, str]]:
    files = mapped_files(mapping, data)
    keys = set(files)
    manifest = extracted / 'manifest.json'
    require(not require_manifest or manifest.is_file(), 'Required manifest.json is missing')
    if manifest.exists():
        expected, mode, parts = read_manifest(manifest, name)
        actual = {p.relative_to(extracted).as_posix() for p in extracted.rglob('*')
                  if p.is_file() and p != manifest}
        require(actual == set(expected),
                f'Manifest/archive mismatch: missing {sorted(set(expected)-actual)[:10]}, extra {sorted(actual-set(expected))[:10]}')
        require(keys == set(expected),
                f'Manifest/import mapping mismatch: {sorted(set(expected)^keys)[:10]}')
        require(all(files[k].relative_to(extracted).as_posix() == k for k in keys),
                'Manifest archives must use canonical paths')
        require(parts == components(keys, name), 'Manifest components do not match files')
        if mode == 'full':
            check_full(keys, name)
        elif require_full:
            raise ValidationError('Expected full export, received partial manifest')
        for key, path in files.items():
            require(digest(path) == expected[key], f'SHA-256 or size mismatch: {key}')
        report(f'[OK] Source manifest verified: {len(expected)} files ({mode})')
    else:
        if require_full:
            check_full(keys, name)
        report('[WARN] Legacy archive: no original manifest; checking extracted files and installed copies')
        mapped = set(files.values())
        ignored = sorted(p.relative_to(extracted).as_posix() for p in extracted.rglob('*')
                         if p.is_file() and p not in mapped)
        if ignored:
            report(f'[WARN] Unmapped archive files ({len(ignored)}): {ignored[:10]}')
            require(not require_full, 'Full import contains unmapped files')
        expected = {key: digest(path) for key, path in files.items()}
    for key, path in files.items():
        if key in (f'Server/{name}.ini', f'Server/{name}_SandboxVars.lua'):
            require(expected[key][0] > 0, f'Empty critical config: {key}')
        if key == f'db/{name}.db' or (key.startswith('Saves/Multiplayer/') and path.name in ('players.db', 'vehicles.db')):
            check_sqlite(path)
    report('[INFO] Selected components: ' + ', '.join(sorted(components(keys, name))))
    return expected


def verify_installed(data: Path, expected: dict[str, tuple[int, str]], report=print) -> None:
    for key, value in expected.items():
        require(digest(data / key) == value, f'Installed file hash or size mismatch: {key}')
    report(f'[OK] Installed files verified (SHA-256 + size): {len(expected)}')
