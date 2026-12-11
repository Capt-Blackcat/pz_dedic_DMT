#!/usr/bin/env python3
"""Repair shared PZ ACLs for the Debian/Ubuntu sudo group and service account."""
import argparse
import grp
import os
import pwd
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path('/home/zomboid')
GAME_DIRS = ('Zomboid', 'pzserver', 'steamcmd', 'import', 'backup')
DIR_ACL = 'g:sudo:rwx,u:zomboid:rwx,d:g:sudo:rwx,d:u:zomboid:rwx'
FILE_ACL = 'g:sudo:rwX,u:zomboid:rwX'


def command(*args):
    subprocess.run(args, cwd='/', check=True)


def repair(home: Path = HOME):
    if home.is_symlink() or not home.is_dir():
        raise ValueError(f'Нет обычного каталога: {home}')
    grp.getgrnam('sudo')
    pwd.getpwnam('zomboid')
    command('setfacl', '-m', DIR_ACL, str(home))
    # Retire original per-user ACLs: named user entries precede group entries.
    legacy = []
    for name in ('pidor1', 'pidor2'):
        try:
            legacy.append(str(pwd.getpwnam(name).pw_uid))
        except KeyError:
            pass
    if legacy:
        command('setfacl', '-x', ','.join('u:' + uid for uid in legacy), str(home))
        command('setfacl', '-x', ','.join('d:u:' + uid for uid in legacy), str(home))
    for name in GAME_DIRS:
        root = home / name
        if root.is_symlink():
            raise ValueError(f'Символьная ссылка вместо каталога: {root}')
        if not root.exists():
            continue
        if not root.is_dir():
            raise ValueError(f'Не каталог: {root}')
        prefix = ['find', '-P', str(root), '(', '-name', '.pz-stage-*',
                  '-o', '-name', '.pz-export-*.part', ')', '-prune', '-o']
        for kind, acl in (('d', DIR_ACL), ('f', FILE_ACL)):
            command(*prefix, '-type', kind, '-exec', 'setfacl', '-m', acl, '{}', '+')
            if legacy:
                entries = ['u:' + uid for uid in legacy]
                if kind == 'd':
                    entries += ['d:u:' + uid for uid in legacy]
                command(*prefix, '-type', kind, '-exec', 'setfacl', '-x',
                        ','.join(entries), '{}', '+')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    if os.geteuid() != 0:
        print('[ERROR] Запусти через sudo', file=sys.stderr)
        return 1
    try:
        if not shutil.which('setfacl'):
            raise ValueError('Нужен пакет acl')
        repair()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f'[ERROR] ACL: {exc}', file=sys.stderr)
        return 1
    print('[OK] ACL группы sudo и пользователя zomboid восстановлены')
    return 0


if __name__ == '__main__':
    sys.exit(main())
