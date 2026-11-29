"""Offline regression tests: python3 -m unittest discover -s tests -v"""
import importlib.util
import hashlib
import json
import sys
from pathlib import Path
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load(filename, module_name):
    spec = importlib.util.spec_from_file_location(module_name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


imp = load('pz_import.py', 'pz_import')
exp = load('pz_export.py', 'pz_export')


class PartialImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        imp.HOME, imp.DATA, imp.INBOX, imp.BACKUPS = root, root / 'Zomboid', root / 'import', root / 'backup'
        imp.DATA.mkdir()
        imp.INBOX.mkdir()
        imp.DONE.clear()
        imp.FAILED.clear()
        imp.SKIPPED.clear()
        self.patches = [patch.object(imp.os, 'geteuid', return_value=0),
                        patch.object(imp.shutil, 'which', return_value='/usr/bin/setfacl'),
                        patch.object(imp, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')),
                        patch.object(imp, 'stop_server', return_value=None)]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def write(self, path, data):
        dest = imp.DATA / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data)
        return dest

    def archive(self, members):
        path = imp.INBOX / 'partial.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            for name, contents in members.items():
                archive.writestr(name, contents)

    def database_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'fixture.db'
            with sqlite3.connect(p) as conn:
                conn.execute('CREATE TABLE fixture (id INTEGER)')
            return p.read_bytes()

    def manifest_archive(self, members, *, mode='full', components=None, corrupt=None):
        data = {key: value.encode() if isinstance(value, str) else value for key, value in members.items()}
        manifest = {'format_version': 1, 'server': 'vzaperti', 'mode': mode,
                    'components': components or ['configs', 'database', 'world'],
                    'files': [{'path': key, 'size': len(value), 'sha256': hashlib.sha256(value).hexdigest()}
                              for key, value in data.items()]}
        if corrupt:
            data[corrupt] += b'corrupt'
        data['manifest.json'] = json.dumps(manifest)
        self.archive(data)

    def full_members(self):
        return {'Server/vzaperti.ini': 'Mods=\nWorkshopItems=\n',
                'Server/vzaperti_SandboxVars.lua': 'SandboxVars = {}',
                'db/vzaperti.db': self.database_bytes(),
                'Saves/Multiplayer/vzaperti/map.bin': 'map'}

    def test_full_archive_imports_player_and_preserves_unmentioned(self):
        self.write('Saves/Multiplayer/vzaperti/keep.bin', 'keep')
        self.write('Server/vzaperti_spawnregions.lua', 'keep config')
        self.archive({'vzaperti/Server/vzaperti.ini': 'ini',
                      'vzaperti/db/vzaperti.db': self.database_bytes(),
                      'vzaperti/Saves/Multiplayer/vzaperti/map.bin': 'map',
                      'vzaperti/Saves/Multiplayer/vzaperti_player/players.bin': 'player'})
        imp.main('vzaperti')
        self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti/keep.bin').read_text(), 'keep')
        self.assertEqual((imp.DATA / 'Server/vzaperti_spawnregions.lua').read_text(), 'keep config')
        self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti_player/players.bin').read_text(), 'player')

    def test_partial_config_import(self):
        self.write('Server/vzaperti.ini', 'existing')
        self.archive({'Server/vzaperti_spawnpoints.lua': 'points'})
        imp.main('vzaperti')
        self.assertEqual((imp.DATA / 'Server/vzaperti.ini').read_text(), 'existing')
        self.assertEqual((imp.DATA / 'Server/vzaperti_spawnpoints.lua').read_text(), 'points')

    def test_db_replacement_removes_stale_wal(self):
        self.write('db/vzaperti.db', 'old')
        self.write('db/vzaperti.db-wal', 'stale')
        self.archive({'db/vzaperti.db': self.database_bytes()})
        imp.main('vzaperti')
        self.assertFalse((imp.DATA / 'db/vzaperti.db-wal').exists())
        with tarfile.open(next(imp.BACKUPS.glob('*.tar.gz'))) as backup:
            self.assertIn('db/vzaperti.db-wal', backup.getnames())

    def test_player_only_archive(self):
        self.archive({'vzaperti_player/player.bin': 'player'})
        imp.main('vzaperti')
        self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti_player/player.bin').read_text(), 'player')

    def test_replace_saves_is_explicit(self):
        self.write('Saves/Multiplayer/vzaperti/old.bin', 'old')
        self.archive({'Saves/Multiplayer/vzaperti/new.bin': 'new'})
        imp.main('vzaperti', replace_saves=True)
        self.assertFalse((imp.DATA / 'Saves/Multiplayer/vzaperti/old.bin').exists())

    def test_rollback_preserves_other_components(self):
        self.write('Saves/Multiplayer/vzaperti/old.bin', 'old')
        self.write('Saves/Multiplayer/vzaperti_player/keep.bin', 'keep')
        self.archive({'Saves/Multiplayer/vzaperti/new.bin': 'new'})
        original = imp.permissions
        calls = [0]
        def fail_once(*args, **kwargs):
            calls[0] += 1
            if calls[0] == 1:
                raise RuntimeError('simulated failure')
            return original(*args, **kwargs)
        with patch.object(imp, 'permissions', side_effect=fail_once):
            with self.assertRaises(RuntimeError):
                imp.main('vzaperti')
        self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti/old.bin').read_text(), 'old')
        self.assertFalse((imp.DATA / 'Saves/Multiplayer/vzaperti/new.bin').exists())
        self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti_player/keep.bin').read_text(), 'keep')

    def test_lowercase_server_and_flat_db_layout(self):
        self.archive({'server/vzaperti.ini': 'ini',
                      'server/vzaperti_SandboxVars.lua': 'SandboxVars = {}',
                      'vzaperti.db': self.database_bytes(),
                      'Multiplayer/vzaperti/map.bin': 'map',
                      'Multiplayer/vzaperti_player/players.bin': 'player'})
        imp.main('vzaperti', require_full=True)
        self.assertTrue((imp.DATA / 'Server/vzaperti.ini').is_file())
        self.assertTrue((imp.DATA / 'db/vzaperti.db').is_file())
        self.assertTrue((imp.DATA / 'Saves/Multiplayer/vzaperti_player/players.bin').is_file())

    def test_nested_player_only_save(self):
        self.archive({'vzaperti_player/nested/deeper/player.bin': 'player'})
        imp.main('vzaperti')
        self.assertTrue((imp.DATA / 'Saves/Multiplayer/vzaperti_player/nested/deeper/player.bin').is_file())

    def test_full_manifest_and_verify_only(self):
        self.manifest_archive(self.full_members())
        imp.main('vzaperti', require_manifest=True, require_full=True, verify_only=True)
        imp.stop_server.assert_not_called()
        self.assertTrue((imp.INBOX / 'partial.zip').exists())
        self.assertFalse((imp.DATA / 'Server').exists())
        imp.main('vzaperti', require_manifest=True, require_full=True)
        self.assertFalse((imp.INBOX / 'partial.zip').exists())

    def test_corrupt_manifest_file_rejected_before_stop(self):
        self.manifest_archive(self.full_members(), corrupt='Server/vzaperti.ini')
        with self.assertRaises(ValueError):
            imp.main('vzaperti')
        imp.stop_server.assert_not_called()
        self.assertTrue((imp.INBOX / 'partial.zip').exists())

    def test_missing_critical_config_rejected(self):
        data = self.full_members()
        del data['Server/vzaperti_SandboxVars.lua']
        self.manifest_archive(data)
        with self.assertRaises(ValueError):
            imp.main('vzaperti')
        imp.stop_server.assert_not_called()

    def test_partial_manifest_rejected_when_full_required(self):
        self.manifest_archive({'Server/vzaperti.ini': 'ini'}, mode='partial', components=['configs'])
        with self.assertRaises(ValueError):
            imp.main('vzaperti', require_full=True)
        imp.stop_server.assert_not_called()

    def test_invalid_sqlite_rejected_before_stop(self):
        self.archive({'db/vzaperti.db': 'not sqlite'})
        with self.assertRaises(ValueError):
            imp.main('vzaperti')
        imp.stop_server.assert_not_called()

    def test_post_copy_hash_mismatch_rolls_back(self):
        old = self.write('Server/vzaperti.ini', 'old')
        self.manifest_archive({'Server/vzaperti.ini': 'new'}, mode='partial', components=['configs'])
        original = imp.install
        def corrupt(*args, **kwargs):
            original(*args, **kwargs)
            old.write_text('corrupt')
        with patch.object(imp, 'install', side_effect=corrupt):
            with self.assertRaises(ValueError):
                imp.main('vzaperti')
        self.assertEqual(old.read_text(), 'old')
        self.assertTrue((imp.INBOX / 'partial.zip').exists())

    def test_linux_export_manifest_roundtrip(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Zomboid'
            backups = Path(tmp) / 'backup'
            backups.mkdir()
            for key, value in self.full_members().items():
                path = source / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value.encode() if isinstance(value, str) else value)
            with patch.object(exp, 'DATA', source), patch.object(exp, 'BACKUPS', backups), \
                    patch.object(exp, 'stop_if_running'), patch.object(exp, 'set_acl'), \
                    patch.object(exp.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=0, pw_gid=0)), \
                    patch.object(exp.os, 'chown'):
                archive = exp.export('vzaperti')
            with tarfile.open(archive, 'r:gz') as tar:
                self.assertIn('manifest.json', tar.getnames())
            (imp.INBOX / archive.name).write_bytes(archive.read_bytes())
            imp.main('vzaperti', require_full=True, require_manifest=True)
            self.assertEqual((imp.DATA / 'Saves/Multiplayer/vzaperti/map.bin').read_text(), 'map')

    def test_traversal_is_rejected(self):
        self.archive({'../outside': 'unsafe'})
        with self.assertRaises(imp.ImportFailure):
            imp.main('vzaperti')


class ExportTests(unittest.TestCase):
    def test_player_folder_is_in_export(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(exp, 'DATA', Path(temp)):
                for name, content in [('Server/vzaperti.ini', 'ini'),
                                      ('Saves/Multiplayer/vzaperti/map.bin', 'map'),
                                      ('Saves/Multiplayer/vzaperti_player/player.bin', 'player')]:
                    path = exp.DATA / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content)
                db = exp.DATA / 'db/vzaperti.db'
                db.parent.mkdir(parents=True, exist_ok=True)
                with sqlite3.connect(db) as conn:
                    conn.execute('CREATE TABLE t (id INTEGER)')
                names = {name for _, name in exp.collect('vzaperti')}
                self.assertIn('Saves/Multiplayer/vzaperti_player/player.bin', names)


if __name__ == '__main__':
    unittest.main()
