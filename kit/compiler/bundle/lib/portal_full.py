"""Opt-in, single-writer graph-v1 resident full builds, with no object cache."""
import portal_layout as layout_names
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from types import SimpleNamespace

from portal_resident import source_id
from portal_warm import GraphSession, digest, same, tree


class Guard:
    """One bounded notification set. An event or uncertainty forces a complete check."""
    def __init__(self):
        self.fd = -1
        self.key = None
        self.extra = {}
        self.count = 0

    def clear(self):
        if self.fd >= 0:
            os.close(self.fd)
        self.fd = -1
        self.key = None
        self.extra = {}
        self.count = 0

    def stable(self, key):
        # An edit can re-create precisely the same serialized dependency set.
        # Byte equality keeps its existing watches across that replacement.
        if self.fd >= 0 and self.key == key:
            try:
                os.read(self.fd, 4096)
            except BlockingIOError:
                return same(self.extra)
            except OSError:
                pass
            # Includes queue overflow, unmount and ignored watches.
            self.clear()
        return False

    def arm(self, key, paths, required=()):
        self.clear()
        if len(paths) > 4096:
            return False
        try:
            libc = ctypes.CDLL(None, use_errno=True)
            self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
            if self.fd < 0:
                return False
            # MODIFY ATTRIB CLOSE_WRITE MOVED_FROM/TO CREATE DELETE DELETE_SELF MOVE_SELF
            mask = 0x00000fce
            for p, stamp in paths.items():
                if stamp is None:
                    self.extra[p] = stamp
                    continue
                if p in required or stat.S_ISDIR(stamp[2]):
                    # Verify resolved dependency and directory identities even
                    # without events, including redirects through path aliases.
                    self.extra[p] = stamp
                    continue
                if libc.inotify_add_watch(self.fd, os.fsencode(p), mask) < 0:
                    self.clear()
                    return False
                self.count += 1
            self.key = key
            return True
        except (AttributeError, OSError):
            self.clear()
            return False


def sha(path):
    with open(path, 'rb') as f:
        if os.fstat(f.fileno()).st_size <= 131072:
            return hashlib.sha256(f.read()).hexdigest()
        return hashlib.file_digest(f, 'sha256').hexdigest()


class FullSession(GraphSession):
    monolithic = True

    def __init__(self, base, cc, revalidate, entries, kib, events):
        super().__init__(base, cc, revalidate, entries, kib)
        self.requested = cc
        self.events = events
        self.sdk_guard = Guard()
        self.native_guard = Guard()
        self.reused = False
        self.last = None
        self.hits = 0
        if events:
            self.sdk_guard.arm(self.sdk_files, self.sdk_files)
            super().verify_sdk()

    def verify_sdk(self):
        if not self.events or not self.sdk_guard.stable(self.sdk_files):
            super().verify_sdk()

    def info(self):
        return dict(**self.results.info(), executable_reused=self.reused, event_hits=self.hits,
                    file_watches=self.sdk_guard.count+self.native_guard.count)

    def check_native(self, entry):
        obs = self.last[1] if self.last and self.last[0] == entry.native else entry.unpack()
        paths = obs['paths']
        hashes, headers = obs['dependencies']
        if self.events and self.native_guard.stable(entry.native):
            self.hits += 1
        else:
            if self.events:
                self.native_guard.arm(entry.native, paths, hashes)
            # Check after registering all watches to close the initial gap.
            if not same(paths):
                self.native_guard.clear()
                return False
        if any(sha(p) != hashes[p] for p in headers):
            return False
        self.last = (entry.native, obs)
        return True

    def _build(self, project, opt, manifest, receipt):
        self.reused = False
        if manifest is not None or receipt is not None:
            raise ValueError('full session does not accept native bindings')
        self.verify_sdk()
        root = self.base._inside(self.base.workspace / Path(project))
        self.sources = tree(root)
        if opt not in ('O0','O1','O2','O3','Os'):
            raise ValueError('invalid opt')
        import portal_workspace
        try:
            data = portal_workspace.manifest_data(root)
        except portal_workspace.ProjectError as exc:
            raise ValueError(str(exc)) from exc
        if not isinstance(data, dict) or data.get('edition') != 'graph-v1':
            raise ValueError('full session requires graph-v1')
        resolved = shutil.which(self.requested)
        if not resolved or os.path.abspath(resolved) != self.cc:
            raise ValueError('driver resolution changed; restart full session')
        key = (root, opt)
        source = source_id(self.sources)
        entry = self.results.items.get(key)
        if entry is not None and source == entry.source:
            name, mode = json.loads(entry.inputs)
            out = root/layout_names.cache(root)/self.base.output_dir.rsplit('/',1)[-1]/name
            if (out.is_file() and stat.S_IMODE(out.stat().st_mode) == mode
                    and digest(out) == entry.output and self.check_native(entry)):
                self.results.items.move_to_end(key)
                self.reused = True
                return subprocess.CompletedProcess(['full-reuse'], 0,
                        ('Built '+str(out.relative_to(root))+'\n').encode(), b'')
        # A miss still runs the actual driver. Candidate topology is restricted
        # to this exact project and profile and validated against the new trace.
        self.previous = None
        if entry is not None:
            self.previous = entry.unpack()
        self.current = dict(paths={}, cacheable=not self.revalidate)
        with tempfile.TemporaryFile() as self.journal:
            result = self.base.build(project, opt, graph=self)
            if result.returncode:
                return result
            self.results.remove(key)
            self.journal.seek(0)
            data = self.journal.read()
            if data and not result.stderr:
                observed = json.loads(data)
                out = root/layout_names.cache(root)/self.base.output_dir.rsplit('/',1)[-1]/json.loads(observed['inputs'])[0]
                if result.stdout == ('Built '+str(out.relative_to(root))+'\n').encode():
                    self.results.commit(key, source, observed, out, keep_image=False)
            if self.last and self.last[0] not in self.results.shared:
                self.last = None
                self.native_guard.clear()
            return result

    def compile(self, portal, root, source, opts, output):
        args = ['--edition','graph-v1','build',str(source),'--source-root',str(root),
                '--opt',opts.opt,'--cc',self.cc,'-o',str(output)]
        try:
            status = portal.cli(args, full_driver=None if self.revalidate else self.observe) or 0
        except SystemExit as exc:
            status = exc.code or 0
        if not status:
            self.verify_sdk()
            if tree(root) != self.sources or not same(self.current['paths']):
                raise ValueError('inputs changed during full build; retry')
            if self.current['cacheable'] and 'dependencies' in self.current:
                mode = stat.S_IMODE(output.stat().st_mode)
                if not mode & 0o100 or mode & 0o7000:
                    return SimpleNamespace(returncode=status)
                self.current.update(inputs=json.dumps([output.name,mode]),output=digest(output))
                self.journal.write(json.dumps(self.current).encode())
                self.journal.flush()
        return SimpleNamespace(returncode=status)

    def observe(self, base, flags, output, links, source, target):
        """Trace the real monolithic compile and link. Never trust an incomplete scan."""
        from incremental import dependency_paths
        command = base+flags+['-o',str(output)]+links
        if (target.os,target.libc) != ('linux','gnu'):
            self.current['cacheable'] = False
            subprocess.run(command,check=True)
            return
        dep = source.with_suffix('.d')
        extra = ['-MD','-MF',str(dep),'-MT','lt_dependency_graph','-Wl,-t']
        result = subprocess.run(command+extra, stdout=subprocess.PIPE,
                                env=dict(os.environ,TMPDIR=str(source.parent)))
        if result.returncode:
            raise subprocess.CalledProcessError(result.returncode, command)
        try:
            trace = result.stdout.decode('utf8').splitlines()
            headers = set()
            for filename in dependency_paths(dep.read_text(encoding='utf8')):
                p = os.path.abspath(filename)
                if p != str(source):
                    self.watch(p)
                    headers.add(p)
            linked = []
            for p in trace:
                # GCC and Clang generate one private object beside program.c.
                if Path(p).parent == source.parent and p.endswith('.o'):
                    continue
                linked.append(p)
            profile = [target.triple, [arg for arg in base if arg != str(source)], flags, links, linked]
            previous = self.previous
            if previous and previous['compiler'] == profile:
                hashes, names = previous['dependencies']
                if (sorted(headers) == names and same(previous['paths'])
                        and all(sha(p) == hashes[p] for p in names)):
                    self.current.update(paths=previous['paths'],compiler=profile,
                                        dependencies=previous['dependencies'])
                    return
            self.current['compiler'] = profile
            self.tools()
            required = {p for p,s in self.current['paths'].items() if s and stat.S_ISREG(s[2])}
            # Ask the same driver and flags for include search order, including
            # missing paths and transitive directories for earlier shadows.
            scan = subprocess.run([*base,*flags,'-E','-v','-o',os.devnull],capture_output=True)
            if scan.returncode:
                raise ValueError('unavailable search trace')
            self.includes(scan.stderr.decode('utf8'))
            self.linked('\n'.join(linked), [])
            if not self.current['cacheable'] or not headers:
                raise ValueError('incomplete trace')
            required.update(headers)
            required.update(linked)
            self.current['dependencies'] = [{p:sha(p) for p in sorted(required)},sorted(headers)]
        except (OSError, ValueError, subprocess.SubprocessError):
            self.current['cacheable'] = False
