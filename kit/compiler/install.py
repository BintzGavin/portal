#!/usr/bin/env python3
"""Copy verified offline Portal bundle to an explicitly fresh directory."""
from pathlib import Path
import argparse,hashlib,shlex,shutil,sys
SOURCE=Path(__file__).resolve().parent/"bundle"
def verify(root):
    entries={}
    for line in (root/"SHA256SUMS").read_text().splitlines():
        sha,rel=line.split("  ",1)
        p=Path(rel)
        if len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha) or p.is_absolute() or ".." in p.parts or p.as_posix()!=rel or rel in entries or rel=="SHA256SUMS":
            raise ValueError("malformed manifest")
        entries[rel]=sha
    files=set()
    for p in root.rglob("*"):
        if p.is_symlink():raise ValueError(f"symlink in bundle: {p}")
        if p.is_file():files.add(p.relative_to(root).as_posix())
        elif not p.is_dir():raise ValueError(f"non-regular entry: {p}")
    if files!=set(entries)|{"SHA256SUMS"}:
        raise ValueError("manifest coverage mismatch")
    for rel,sha in entries.items():
        if hashlib.sha256((root/rel).read_bytes()).hexdigest()!=sha:
            raise ValueError(f"checksum differs: {rel}")
    return len(entries)
VERSION='1.22.0-rc.100'
def main():
    p=argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("destination",type=Path)
    profile=p.add_mutually_exclusive_group()
    profile.add_argument('--precompile',action='store_true',help='require a verified local CPython frontend image')
    profile.add_argument('--auto-precompile',action='store_true',help='build the verified local image only on compatible CPython')
    args=p.parse_args()
    # Resolve only parent; reject existing path including dangling symlink.
    dest=args.destination.expanduser().absolute()
    try:
        if dest.exists() or dest.is_symlink():raise ValueError(f"destination already exists: {dest}")
        if not dest.parent.is_dir():raise ValueError("destination parent must exist")
        checked=verify(SOURCE)
        if ("VERSION="+repr(VERSION)) not in (SOURCE/'bin/portal').read_text().splitlines():
            raise ValueError("installer and SDK version mismatch")
        dest.mkdir() # reserve exact destination exclusively
        shutil.copytree(SOURCE,dest,dirs_exist_ok=True)
        if verify(dest)!=checked:raise ValueError("destination verification mismatch")
        if args.precompile or args.auto_precompile:
            sys.dont_write_bytecode=True
            sys.path.insert(0,str(dest/'lib'))
            from portal_image import compatible, prepare
            # In auto mode, unsuitable interpreters keep the exact verified
            # source bundle. Unexpected image creation/verification failure
            # remains an install failure; never activate an incomplete slot.
            if args.precompile or compatible():
                prepare(dest)
                checked=verify(dest)
        print(f"Installed Portal {VERSION} with {checked} verified files to {dest}\nRun: {shlex.quote(str(dest/'bin/portal'))} doctor")
        return 0
    except (OSError,ValueError) as e:
        print(f"install: {e} (if a partial destination was created, inspect it before retry)",file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
