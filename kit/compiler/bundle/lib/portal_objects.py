"""Managed native objects for cooperative local Linux graph sessions."""
import portal_layout as layout_names
import fcntl
import hashlib
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

UNIT = re.compile(r'[a-f0-9]{64}\.unit\Z')
MAX_ENTRIES = 4096
MAGIC = b'Portal native object v1\n'


@contextmanager
def exclusive(folder):
    """The forked compiler inherits the open description until it exits."""
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        # No explicit unlock. A killed parent must leave a live worker locked.
        os.close(fd)


def regular(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_uid != os.getuid():
        raise ValueError('expected private regular object-store file: '+str(path))
    return s


def charge(s):
    return max(s.st_size, s.st_blocks * 512)


def signature(key, raw):
    return hashlib.sha256(MAGIC + bytes.fromhex(key) + raw).digest()


class ObjectStore:
    def __init__(self, path, kib, base):
        if not 1 <= kib <= 1024 * 1024:
            raise ValueError('object-kib must be 1..1048576')
        if not path.is_absolute() or path.is_symlink():
            raise ValueError('object-dir must be an absolute private directory, not a symlink')
        self.root = path.resolve()
        for protected in (base.sdk, base.workspace):
            if protected.is_relative_to(self.root) or self.root.is_relative_to(protected):
                raise ValueError('object directory, workspace and SDK must be disjoint')
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.limit = kib * 1024
        self.marker = self.root/'.portal-object-cache'
        self.config = MAGIC + str(kib).encode() + b' KiB\n'
        self.pending = self.root/'.pending'
        with self.locked(create=True):
            inventory = self.inventory()
            self.trim(inventory, 0, 0)

    @contextmanager
    def locked(self, create=False):
        with exclusive(self.root):
            s = self.root.stat()
            if s.st_uid != os.getuid() or s.st_mode & 0o077:
                raise ValueError('object-dir must be owned by you with mode 0700')
            if create and not self.marker.exists():
                if any(self.root.iterdir()):
                    raise ValueError('refusing to initialize a nonempty object directory')
                with self.marker.open('xb') as f:
                    f.write(self.config)
            if regular(self.marker).st_size != len(self.config) or self.marker.read_bytes() != self.config:
                raise ValueError('object store format or budget mismatch')
            if self.pending.exists() or self.pending.is_symlink():
                regular(self.pending)
                self.pending.unlink()
            yield

    def inventory(self):
        rows = {}
        for p in self.root.iterdir():
            if p == self.marker:
                continue
            if not UNIT.fullmatch(p.name):
                raise ValueError('unexpected file in managed object directory: '+p.name)
            s = regular(p)
            rows[p] = (s.st_mtime_ns, charge(s))
        return rows

    def trim(self, rows, new_size, new_count):
        import heapq
        size = sum(row[1] for row in rows.values())
        if size + new_size <= self.limit and len(rows) + new_count <= MAX_ENTRIES:
            return 0
        cold = [(mtime, p) for p, (mtime, _) in rows.items()]
        heapq.heapify(cold)
        evicted = 0
        while size + new_size > self.limit or len(rows) + new_count > MAX_ENTRIES:
            _, victim = heapq.heappop(cold)
            victim.unlink()
            size -= rows.pop(victim)[1]
            evicted += 1
        return evicted

    def read(self, p):
        try:
            s = regular(p)
        except FileNotFoundError:
            return None
        if 32 < s.st_size <= self.limit:
            data = p.read_bytes()
            if signature(p.stem, data[32:]) == data[:32]:
                return data[32:]
        # Discard only an invalid managed unit while holding the directory lock.
        p.unlink()
        return None

    def fetch(self, objects):
        # Materialize independent inputs before unlocking. No active link
        # relies on the presence or inode of a shared cache entry.
        missing = []
        with self.locked():
            for dest in objects:
                p = self.root/(dest.stem+'.unit')
                raw = self.read(p)
                if raw is None:
                    missing.append(dest)
                else:
                    dest.write_bytes(raw)
                    os.utime(p, None)
        return missing

    def publish(self, missing):
        summary = dict(inserted=0, evicted=0, bypassed=0, raced=0)
        if not missing:
            return summary
        with self.locked():
            rows = self.inventory()
            for src in missing:
                target = self.root/(src.stem+'.unit')
                if target in rows:
                    if self.read(target) is not None:
                        summary['raced'] += 1
                        continue
                    rows.pop(target)
                if src.stat().st_size + 32 > self.limit:
                    summary['bypassed'] += 1
                    continue
                raw = src.read_bytes()
                try:
                    with self.pending.open('xb') as f:
                        f.write(signature(src.stem, raw))
                        f.write(raw)
                    s = self.pending.stat()
                    cost = charge(s)
                    if cost > self.limit:
                        summary['bypassed'] += 1
                        continue
                    summary['evicted'] += self.trim(rows, cost, 1)
                    os.replace(self.pending, target)
                    rows[target] = (s.st_mtime_ns, cost)
                    summary['inserted'] += 1
                finally:
                    self.pending.unlink(missing_ok=True)
        return summary


def artifact(root, out, export):
    """Describe the publication and optionally create a stable caller-owned copy."""
    data = out.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    result = dict(path=str(out.relative_to(root)), sha256=digest, bytes=len(data))
    if export:
        folder = root/layout_names.cache(root)/'artifacts'
        dest = folder/digest
        try:
            folder.mkdir(mode=0o700, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                staged = Path(tmp)/'program'
                staged.write_bytes(data)
                staged.chmod(0o555)
                try:
                    os.link(staged, dest)
                except FileExistsError:
                    if (not stat.S_ISREG(dest.lstat().st_mode) or
                            stat.S_IMODE(dest.stat().st_mode) != 0o555 or dest.read_bytes() != data):
                        raise ValueError('existing export differs; refusing to overwrite')
            result['snapshot'] = str(dest.relative_to(root))
        except (OSError, ValueError) as e:
            # Publication has succeeded independently of the optional export.
            result['export_error'] = str(e)
    return result
