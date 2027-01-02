#!/usr/bin/env python3
"""Install Portal offline, or select an existing local SDK by manifest ID."""
import argparse, fcntl, hashlib, os, re, runpy, shlex, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
COMPILER = BASE / 'compiler'
ID = re.compile('[a-f0-9]{64}')

def digest(sdk):
    return hashlib.sha256((sdk / 'SHA256SUMS').read_bytes()).hexdigest()

def manage(home, args, verify):
    slots, active = home / 'versions', home / 'current'
    if not slots.is_dir() or slots.is_symlink():
        raise ValueError('no managed installation here')
    current = None
    if active.is_symlink():
        target = Path(os.readlink(active))
        if target.parent != Path('versions') or not ID.fullmatch(target.name):
            raise ValueError('invalid active link')
        current = target.name
    elif active.exists():
        raise ValueError('current must be the managed version link')

    def check(slot):
        if not slot.is_dir() or slot.is_symlink() or digest(slot) != slot.name:
            raise ValueError('invalid version directory or SDK manifest')
        verify(slot)
        if not os.access(slot / 'bin/portal', os.X_OK):
            raise ValueError('launcher is not executable')

    if args.uninstall_to is not None:
        # Reversible removal only. The user owns the saved installation.
        target = args.uninstall_to.expanduser().absolute()
        if target.exists() or target.is_symlink() or not target.parent.is_dir():
            raise ValueError('choose an unused destination under an existing directory')
        if target.resolve().is_relative_to(BASE) or target.resolve().is_relative_to(home.resolve()):
            raise ValueError('choose a separate destination outside the SDK and distribution')
        if not current or {p.name for p in home.iterdir()} != {'current','versions'}:
            raise ValueError('refusing to move an incomplete or mixed-use home')
        check(slots / current)
        for item in slots.iterdir():
            if not ID.fullmatch(item.name):
                raise ValueError('unmanaged version directory')
            check(item)
        home.rename(target)
        print('Uninstalled. Recoverable SDK saved at', target)
        return

    if args.list or args.use is not None:
        ids = sorted(p.name for p in slots.iterdir() if ID.fullmatch(p.name))
        if args.list:
            for key in ids:
                path = slots / key
                if path.is_symlink() or not path.is_dir():
                    raise ValueError('invalid version directory')
                profile = 'image' if (path / 'FRONTEND.bin').exists() else 'source'
                try:
                    check(path)
                    version = subprocess.check_output([path / 'bin/portal', '--version'], text=True).strip()
                except (OSError, ValueError, subprocess.CalledProcessError):
                    version = 'UNVERIFIED'
                print('*' if key == current else '-', key, profile, version)
            return
        matches = [k for k in ids if len(args.use) >= 8 and k.startswith(args.use)]
        if len(matches) != 1:
            raise ValueError('choose a unique installed ID of at least eight characters from --list')
        key = matches[0]
    elif args.verify:
        if not current:
            raise ValueError('no active SDK')
        check(slots / current)
        print('Verified', current)
        return
    with tempfile.TemporaryDirectory(dir=home, prefix='.stage-') as tmp:
        stage = Path(tmp)
        if args.use is None:
            dest = stage / 'sdk'
            cmd = [sys.executable, '-B', str(COMPILER / 'install.py')]
            if args.precompile:
                cmd.append('--precompile')
            elif not args.source_only:
                cmd.append('--auto-precompile')
            subprocess.run([*cmd, dest], check=True, stdout=subprocess.DEVNULL)
            key = digest(dest)
            slot = slots / key
            if not slot.exists() and not slot.is_symlink():
                dest.rename(slot)
        slot = slots / key
        check(slot)
        launcher = slot / 'bin/portal'
        version = subprocess.check_output([launcher, '--version'], text=True).strip()
        if args.doctor:
            subprocess.run([launcher, 'doctor', *(['--cc', args.cc] if args.cc is not None else [])], check=True)
            check(slot)
        link = stage / 'next'
        link.symlink_to(Path('versions') / key)
        os.replace(link, active)
    print('Portal', version)
    print('Active', key)
    if current and current != key:
        print('Previous', current)
    print('Run', shlex.quote(str(active / 'bin/portal')), '--help')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('home', type=Path, help='dedicated local SDK directory')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--uninstall-to', type=Path, metavar='NEW_PATH', help='move the complete verified home to a new path on this filesystem')
    group.add_argument('--list', action='store_true', help='show IDs and requested profiles')
    group.add_argument('--verify', action='store_true', help='check all active SDK files')
    group.add_argument('--use', '--rollback', metavar='ID', help='select an installed ID or unique prefix')
    group.add_argument('--upgrade', action='store_true', help='add this SDK and activate it')
    profile = p.add_mutually_exclusive_group()
    profile.add_argument('--precompile', action='store_true', help='require a verified local CPython image at installation')
    profile.add_argument('--source-only', action='store_true', help='install the source frontend without a local image (default: auto on compatible CPython)')
    p.add_argument('--doctor', action='store_true', help='run two native smoke checks before selecting')
    p.add_argument('--cc', help='trusted C driver for --doctor (default gcc)')
    args = p.parse_args()
    if args.uninstall_to is not None and (args.doctor or args.precompile or args.source_only):
        p.error('uninstall cannot use doctor or a frontend profile')
    if (args.precompile or args.source_only) and (args.list or args.verify or args.use is not None):
        p.error('frontend profiles apply only to install or upgrade')
    if args.doctor and (args.list or args.verify):
        p.error('--doctor applies only to install, upgrade or selection')
    if args.cc is not None:
        if not args.doctor:p.error('--cc requires --doctor')
        cc=shutil.which(args.cc)
        if not cc:p.error('C driver not found or not executable: '+args.cc)
        args.cc=os.path.abspath(cc)
    home = args.home.expanduser().absolute()
    if home.is_symlink() or home.resolve().is_relative_to(BASE) or BASE.is_relative_to(home.resolve()):
        raise ValueError('choose a separate real directory outside the extracted kit')
    # Trusted local distribution. Reuse the exact compiler manifest checker.
    verify = runpy.run_path(str(COMPILER / 'install.py'))['verify']
    verify(BASE)
    if not (args.list or args.verify or args.use is not None or args.upgrade or args.uninstall_to is not None):
        if home.exists():
            raise ValueError('destination already exists. For a managed home use --upgrade')
        home.mkdir()
        (home / 'versions').mkdir()
    lock = os.open(home, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manage(home, args, verify)
    finally:
        os.close(lock)

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit('portal kit: ' + str(exc))
