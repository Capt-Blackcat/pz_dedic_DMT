"""Prevent service subprocesses from inheriting inaccessible operator directories."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pz_start
import pz_import
import pz_export


class WorkingDirectoryTests(unittest.TestCase):
    def commands(self, argv):
        return (
            (pz_start, lambda: pz_start.cmd(argv)),
            (pz_import, lambda: pz_import.run(argv)),
            (pz_export, lambda: pz_export.command(*argv)),
        )

    def test_subprocesses_use_accessible_working_directory(self):
        for module, call in self.commands(['runuser', '-u', 'nobody', '--', 'pwd']):
            with self.subTest(module=module.__name__):
                with patch.object(module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '/', '')) as run:
                    call()
                    self.assertEqual(run.call_args.kwargs.get('cwd'), '/')

    @unittest.skipUnless(os.geteuid() == 0 and shutil.which('runuser') and shutil.which('find'),
                         'Requires root, runuser and find for real privilege-drop regression')
    def test_find_from_private_operator_directory(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as private, tempfile.TemporaryDirectory() as public:
            os.chmod(private, 0o700)
            os.chmod(public, 0o755)
            try:
                os.chdir(private)
                argv = ['runuser', '-u', 'nobody', '--', 'find', public, '-maxdepth', '1']
                for module, call in self.commands(argv):
                    with self.subTest(module=module.__name__):
                        result = call()
                        self.assertEqual(result.returncode, 0)
                        self.assertEqual(result.stdout.strip(), public)
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
