"""Run the real Windows PowerShell 5.1 exporter against temporary fixtures."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'ivent'


def write(root: Path, path: str, content: bytes) -> None:
    destination = root / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)


def export(source: Path, output: Path, *flags: str, expect_ok: bool = True) -> Path | None:
    output.mkdir(parents=True)
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
         '-File', str(ROOT / 'pz_export_local.ps1'), '-Name', NAME,
         '-Source', str(source), '-Output', str(output), *flags],
        check=False,
    )
    assert (result.returncode == 0) == expect_ok, f'Unexpected exit code: {result.returncode}'
    archives = list(output.glob('*.zip'))
    assert not list(output.glob('*.part')), 'Unfinished archive remains'
    if not expect_ok:
        assert not archives, 'Failed export published an archive'
        return None
    assert len(archives) == 1, archives
    return archives[0]


def verify(archive: Path, source: Path, mode: str, components: set[str], expected: set[str]) -> None:
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        manifest = json.loads(z.read('manifest.json'))
        assert manifest['format_version'] == 1
        assert manifest['server'] == NAME and manifest['mode'] == mode
        assert set(manifest['components']) == components
        records = {entry['path']: entry for entry in manifest['files']}
        assert len(records) == len(manifest['files'])
        assert set(records) == expected
        assert set(z.namelist()) == expected | {'manifest.json'}
        for key, record in records.items():
            data = z.read(key)
            assert len(data) == record['size']
            assert hashlib.sha256(data).hexdigest() == record['sha256']
            assert data == (source / key).read_bytes()


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / 'Zomboid'
        files = {
            'Server/ivent.ini': b'Mods=\nWorkshopItems=\n',
            'Server/ivent_SandboxVars.lua': b'SandboxVars = {}',
            'Server/ivent_spawnregions.lua': b'return {}',
            'Saves/Multiplayer/ivent/map.bin': b'map',
            'Saves/Multiplayer/ivent/new/nested/chunk.bin': b'chunk',
            'Saves/Multiplayer/ivent_player/players.bin': b'player',
        }
        for key, value in files.items():
            write(source, key, value)
        write(source, 'Server/ivent_other.ini', b'other server')
        write(source, 'Server/ivent_other_SandboxVars.lua', b'other sandbox')
        write(source, 'Saves/Multiplayer/ivent_other/map.bin', b'other world')
        db = source / 'db/ivent.db'
        db.parent.mkdir()
        conn = sqlite3.connect(db)
        try:
            conn.execute('CREATE TABLE test (id INTEGER)')
            conn.commit()
        finally:
            conn.close()
        all_files = set(files) | {'db/ivent.db'}
        archive = export(source, root / 'full')
        verify(archive, source, 'full', {'configs', 'database', 'world', 'players'}, all_files)
        archive = export(source, root / 'partial', '-ConfigsOnly', '-DatabaseOnly')
        verify(archive, source, 'partial', {'configs', 'database'},
               {key for key in all_files if key.startswith(('Server/', 'db/'))})
        (source / 'Server/ivent_SandboxVars.lua').unlink()
        export(source, root / 'incomplete', expect_ok=False)
    print('Windows PowerShell export smoke tests passed')


if __name__ == '__main__':
    main()
