"""Real POSIX ACL regression: existing and newly created files."""
import grp
import os
import pwd
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import pz_permissions


@unittest.skipUnless(os.geteuid() == 0 and shutil.which('setfacl') and shutil.which('setpriv'),
                     'Requires root, acl and setpriv')
class ACLTests(unittest.TestCase):
    def test_existing_and_inherited_permissions(self):
        try:
            service = pwd.getpwnam('zomboid')
        except KeyError:
            subprocess.run(['useradd', '--system', '--no-create-home', 'zomboid'], check=True)
            self.addCleanup(subprocess.run, ['userdel', 'zomboid'], check=True)
            service = pwd.getpwnam('zomboid')
        operator = pwd.getpwnam('nobody')
        sudo_gid = grp.getgrnam('sudo').gr_gid

        def as_operator(*args):
            return subprocess.run(['setpriv', '--reuid', str(operator.pw_uid),
                                   '--regid', str(operator.pw_gid), '--groups', str(sudo_gid),
                                   *args], cwd='/', check=True)

        def as_service(*args):
            return subprocess.run(['setpriv', '--reuid', str(service.pw_uid),
                                   '--regid', str(service.pw_gid), '--clear-groups',
                                   *args], cwd='/', check=True)

        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            configs = home / 'Zomboid' / 'Server'
            configs.mkdir(parents=True)
            existing = configs / 'event.ini'
            existing.write_text('old')
            existing.chmod(0o600)
            outside = home / 'private'
            outside.write_text('private')
            outside.chmod(0o600)
            (configs / 'link').symlink_to(outside)
            stage = home / 'import' / '.pz-stage-private'
            stage.mkdir(parents=True)
            stage.chmod(0o700)
            pz_permissions.repair(home)
            as_operator('test', '-w', str(existing))
            as_service('test', '-w', str(existing))
            new = configs / 'created.ini'
            as_service('sh', '-c', 'umask 0002; printf new > "$1"', 'sh', str(new))
            as_operator('test', '-w', str(new))
            as_operator('sh', '-c', 'printf updated > "$1"', 'sh', str(new))
            self.assertEqual(new.read_text(), 'updated')
            self.assertEqual(outside.stat().st_mode & 0o777, 0o600)
            self.assertEqual(stage.stat().st_mode & 0o777, 0o700)
            new.chmod(0o600)
            pz_permissions.repair(home)
            as_operator('test', '-w', str(new))


if __name__ == '__main__':
    unittest.main()
