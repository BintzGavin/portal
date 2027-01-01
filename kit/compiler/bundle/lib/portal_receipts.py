"""Lightweight source and dependency identity checks shared by build receipts."""
import portal_layout as layout_names
import hashlib,json,os
from pathlib import Path as P

def stamp(s):
    return [s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def identity(path):
    try:
        return stamp(os.stat(path))
    except (FileNotFoundError, NotADirectoryError):
        return None


def same(paths):
    return all(identity(path) == expected for path, expected in paths.items())


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def tree(root, sdk=False):
    # Include all local .portal sources, even unused files, and the complete
    # vendor inventory, even additions that would fail package verification.
    items = {}
    def walk(path, vendor=False):
        with os.scandir(path) as entries:
            for ent in entries:
                if ent.is_symlink():
                    raise ValueError('graph build session disallows symlinks: '+ent.path)
                inside_vendor = vendor or (path == root and ent.name in layout_names.VENDORS)
                if ent.is_dir():
                    if sdk or inside_vendor:
                        items[ent.path] = stamp(ent.stat())
                    walk(ent.path, inside_vendor)
                elif sdk or inside_vendor or ent.name.endswith(layout_names.SOURCES) or (
                        path == root and ent.name in layout_names.DESCRIPTORS):
                    if not ent.is_file():
                        raise ValueError('regular file required: '+ent.path)
                    items[ent.path] = stamp(ent.stat()) if sdk else digest(ent.path)
    walk(root)
    return items


def parse_inventory(sdk,content):
  files={}
  for row in content.decode('utf8').splitlines():
   digest,rel=row.split('  ',1); r=P(rel); p=sdk/r
   if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or r.is_absolute() or '..' in r.parts or r.as_posix()!=rel or p in files or rel=='SHA256SUMS':
    raise ValueError('malformed SDK manifest')
   files[p]=digest
  return files

def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def source_id(tree):
    return hashlib.sha256(encode(tree)).digest()


def sha(path):
    with open(path, 'rb') as f:
        if os.fstat(f.fileno()).st_size <= 131072:
            return hashlib.sha256(f.read()).hexdigest()
        return hashlib.file_digest(f, 'sha256').hexdigest()

