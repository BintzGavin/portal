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


from portal_receipts import sha,identity

class FullSession(GraphSession):
    monolithic = True

    def __init__(self, base, cc, revalidate, entries, kib, events, generated_reuse=False):
        super().__init__(base, cc, revalidate, entries, kib)
        self.requested = cc
        self.events = events
        self.sdk_guard = Guard()
        self.native_guard = Guard()
        self.reused = False
        self.last = None
        self.hits = 0
        self.generated_reuse=generated_reuse
        self.generated_hits=0
        if events:
            self.sdk_guard.arm(self.sdk_files, self.sdk_files)
            super().verify_sdk()

    def verify_sdk(self):
        if not self.events or not self.sdk_guard.stable(self.sdk_files):
            super().verify_sdk()

    def info(self):
        result=dict(**self.results.info(), executable_reused=self.reused, event_hits=self.hits,
                    file_watches=self.sdk_guard.count+self.native_guard.count)
        if self.generated_reuse:result['generated_hits']=self.generated_hits
        return result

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
                if observed.get('generated_reused'):
                    self.reused=True
                    self.generated_hits+=1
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

    def generated_proof(self, base, flags, source):
        """Extra native preprocessor check for explicit generated reuse."""
        if source.stat().st_size > 2*1024*1024:
            return None
        # Keep actual C driver/target/optimization/include flags. Omit
        # link-only arguments; those remain bound in the native profile.
        ppflags=[f for f in flags if f!='-s' and not f.startswith('-Wl,')]
        env=dict(os.environ,TMPDIR=str(source.parent))
        try:
            p=subprocess.run([*base,*ppflags,'-E','-P'],capture_output=True,env=env)
            if p.returncode or p.stderr or len(p.stdout)>16*1024*1024:
                return None
            return dict(c=sha(source),pp=hashlib.sha256(p.stdout).hexdigest(),
                        environment=hashlib.sha256(json.dumps(dict(os.environ),sort_keys=True,separators=(',',':')).encode()).hexdigest())
        except (OSError,ValueError,subprocess.SubprocessError):
            return None

    def try_generated(self, proof, profile, output):
        """Re-stage a previously compiled identical native input, never a
        source result. The ordinary build transaction still publishes it."""
        previous=self.previous
        if proof is None or not previous or previous.get('generated')!=proof:
            return False
        if previous.get('compiler',[])[:4]!=profile:
            return False
        created=False;accepted=False
        try:
            paths=previous['paths'];hashes,headers=previous['dependencies']
            if not paths or not headers or not hashes or not same(paths):
                return False
            # Exact content of every recorded native dependency, not merely
            # the headers. Existing resolved/search path stamps catch shadows.
            if any(sha(p)!=h for p,h in hashes.items()):
                return False
            name,mode=json.loads(previous['inputs'])
            if name!=output.name or type(mode) is not int or not mode&0o100 or mode&0o7000:
                return False
            old=output.parent.parent/name
            fd=os.open(old,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'rb') as inp:
                st=os.fstat(inp.fileno())
                if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode)!=mode:
                    return False
                h=hashlib.sha256()
                with output.open('xb') as dst:
                    created=True
                    while True:
                        chunk=inp.read(1024*1024)
                        if not chunk:break
                        h.update(chunk);dst.write(chunk)
                    if h.hexdigest()!=previous['output']:
                        return False
                    os.fchmod(dst.fileno(),mode)
                if identity(old)!=[st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns] or not same(paths):
                    return False
            self.current.update(paths=paths,compiler=previous['compiler'],
                                dependencies=previous['dependencies'],generated=proof,generated_reused=True)
            accepted=True
            return True
        except (OSError,TypeError,KeyError,ValueError,AttributeError):
            return False
        finally:
            if created and not accepted:
                output.unlink(missing_ok=True)

    def observe(self, base, flags, output, links, source, target):
        """Trace the real monolithic compile and link. Never trust an incomplete scan."""
        from incremental import dependency_paths
        command = base+flags+['-o',str(output)]+links
        if (target.os,target.libc) != ('linux','gnu'):
            self.current['cacheable'] = False
            subprocess.run(command,check=True)
            return
        if self.generated_reuse:
            proof=self.generated_proof(base,flags,source)
            profile=[target.triple,[arg for arg in base if arg!=str(source)],flags,links]
            if self.try_generated(proof,profile,output):return
            if proof is not None:self.current['generated']=proof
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
