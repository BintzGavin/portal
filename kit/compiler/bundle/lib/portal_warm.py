"""Bounded graph build reuse for a trusted, single-writer Linux workspace.

Only the parent retains dependency identities. Every changed graph still uses
the canonical project transaction and an isolated compiler. No AST survives.
"""
import portal_layout as layout_names
import hashlib, json, os, pathlib, shutil, stat, subprocess, tempfile
from types import SimpleNamespace
from portal_resident import Results, source_id
import portal_native_session as prepared

P = pathlib.Path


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


class GraphSession:
    def __init__(self, base, cc, revalidate, entries=16, kib=8192):
        import portal_local_closure, incremental  # preload trusted compiler only
        self.base = base
        driver = shutil.which(cc)
        if not driver:
            raise ValueError('C compiler not found: '+cc)
        self.cc = os.path.abspath(driver)
        self.revalidate = revalidate
        self.results = Results(entries, kib)
        self.jobs = 1
        self.store = None
        # Capture watch identities in the second full content pass.
        self.sdk_files = base.verify_sdk(stamp)

    def verify_sdk(self):
        if not same(self.sdk_files):
            raise ValueError('installed SDK changed; restart build session')

    def watch(self, path):
        path = os.path.join(os.getcwd(), path) if not os.path.isabs(path) else path
        self.current['paths'][path] = identity(path)

    def compiler(self, identify):
        if self.previous:
            saved = self.previous['compiler']
            self.current['paths'].update(saved['tools'])
        else:
            fingerprint = identify(self.cc) + self.tools()
            saved = dict(identity=fingerprint, tools=dict(self.current['paths']))
        self.current['compiler'] = saved
        return saved['identity']

    def tools(self):
        # Include actual assembler/compiler identity in object keys even if
        # the replacement has the original size and modification time.
        tools = {self.cc: identity(self.cc)}
        def query(arg):
            return subprocess.check_output([self.cc, arg], text=True).strip()
        for name in ('cc1', 'as', 'ld', 'collect2', 'lto-wrapper'):
            program = query('-print-prog-name='+name)
            full = shutil.which(program)
            if full:
                tools[os.path.abspath(full)] = identity(full)
        for path in tools:
            self.watch(path)
        for line in query('-print-search-dirs').splitlines():
            if ': =' in line:
                for folder in line.split(': =', 1)[1].split(os.pathsep):
                    if folder:
                        self.watch(folder)
        for name in ('PATH','LIBRARY_PATH','COMPILER_PATH','LD_LIBRARY_PATH'):
            if name in os.environ:
                for folder in os.environ[name].split(os.pathsep):
                    self.watch(folder or '.')
        for path in ('/var/lib/dpkg/status','/etc/ld.so.cache'):
            self.watch(path)
        return json.dumps(tools, sort_keys=True)

    def includes(self, trace):
        # Existing dependencies alone cannot see a new earlier shadow header.
        # Capture search directories from this exact invocation, including
        # nonexistent locations. Watch the directory structure under each.
        pending = []
        active = ended = False
        for line in trace.splitlines():
            if line.startswith('ignoring nonexistent directory "'):
                self.watch(line.split('"')[1])
            if line.startswith('#include <...> search starts here:'):
                active = True
            elif active and line.startswith('End of search list.'):
                ended = True
                break
            elif active:
                pending.append(os.path.join(os.getcwd(), line.strip()))
        if not ended or not pending:
            self.current['cacheable'] = False
        seen = set()
        while pending:
            path = pending.pop()
            self.watch(path)
            entry = self.current['paths'][path]
            if entry is None:
                raise ValueError('include path disappeared during build')
            key = tuple(entry[:2])
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > 8192:
                self.current['cacheable'] = False
                return
            with os.scandir(path) as entries:
                for ent in entries:
                    if ent.is_dir():
                        pending.append(ent.path)
                    elif ent.is_symlink():
                        self.watch(ent.path)

    def linked(self, trace, objects):
        links = 0
        local = set(objects)
        for path in trace.splitlines():
            if path in local:
                continue
            if not os.path.isabs(path) or not os.path.isfile(path):
                self.current['cacheable'] = False
                continue
            self.watch(path)
            links += 1
        if not links:
            self.current['cacheable'] = False

    def accepts(self, inputs):
        if not self.previous or self.previous['inputs'] != inputs:
            return False
        self.current['paths'].update(self.previous['paths'])
        self.save(inputs, *self.previous['dependencies'])
        return True

    def save(self, inputs, dependencies, count):
        self.current.update(inputs=inputs, dependencies=[dependencies, count])

    def compile(self, portal, root, source, opts, output):
        import incremental
        cache = root/layout_names.cache(root)/'graph-incremental'
        if cache.is_symlink():
            raise ValueError('incremental cache must not be a symlink')
        args = ['--edition','graph-v1','build',str(source),'--source-root',str(root),
                '--incremental-dir',str(cache),'--opt',opts.opt,'--cc',self.cc,'-o',str(output)]
        if self.receipt is not None:
            args += ['--native-receipt', self.receipt[0]]
        def read(path):
            if str(path.resolve()) not in self.sources:
                raise ValueError('graph session requires .portal sources in the project: '+str(path))
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != self.sources[str(path.resolve())]:
                raise ValueError('source changed during build; retry')
            return data.decode('utf8').replace('\r\n', '\n').replace('\r', '\n')
        # Revalidation uses exactly the normal native dependency and link
        # path. No trace scanning or tool snapshot is needed for this mode.
        incremental.session = None if self.revalidate else self
        try:
            status = portal.cli(args, read_source=read,
                                session_receipt=self.receipt[0] if self.receipt else None, jobs=self.jobs) or 0
        except SystemExit as exc:
            status = exc.code or 0
        if not status:
            self.verify_sdk()
            if (tree(root) != self.sources or not same(self.current['paths'])
                    or not self.receipt_unchanged(root, self.current)):
                raise ValueError('inputs changed during build; retry')
            self.current['output'] = digest(output)
            self.journal.write(json.dumps(self.current).encode())
            self.journal.flush()
        return SimpleNamespace(returncode=status)

    def managed(self, project, opt, manifest, export):
        from portal_objects import exclusive, artifact
        root = self.base._inside(self.base.workspace/P(project))
        with exclusive(root):
            # Serialize from validation through commit and optional snapshot.
            # The compiler inherits this lock across fork.
            result = self.build(str(root), opt, manifest)
            if not result.returncode:
                result.artifact = artifact(root, self.published, export)
            return result

    def receipt_unchanged(self, root, state):
        if self.receipt is None:
            return 'prepared' not in state
        if prepared.receipt_id(root, self.receipt[0]) != self.receipt:
            return False
        # Revalidation uses the canonical one-shot verification and linker.
        return self.revalidate or ('prepared' in state and prepared.matches(root, state))

    def build(self, project, opt='O2', manifest=None, receipt=None):
        try:
            return self._build(project, opt, manifest, receipt)
        finally:
            self.receipt = self.sources = self.previous = self.current = None

    def restore(self, root, out, entry, previous, current):
        # Replace only a known other profile on the same source snapshot.
        # Missing, damaged or foreign outputs go through the ordinary link.
        if hashlib.sha256(entry.image).hexdigest() != entry.output:
            raise ValueError('resident executable identity mismatch; restart')
        with tempfile.TemporaryDirectory(prefix='portal-profile-', dir=out.parent) as tmp:
            stage = P(tmp)/out.name
            stage.write_bytes(entry.image)
            stage.chmod(0o755)
            self.verify_sdk()
            if (tree(root) != self.sources or not same(previous['paths'])
                    or not self.receipt_unchanged(root, previous)
                    or digest(out) != current or digest(stage) != entry.output):
                raise ValueError('inputs changed during profile switch; retry')
            os.replace(stage, out)

    def _build(self, project, opt, manifest, receipt):
        import portal_workspace, native_project
        if manifest is not None:
            raise ValueError('graph-v1 does not support native manifests')
        self.verify_sdk()
        root = self.base._inside(self.base.workspace/P(project))
        self.sources = tree(root)
        self.receipt = prepared.receipt_id(root, receipt)
        try:
            if portal_workspace.manifest_data(root).get('edition') != 'graph-v1':
                raise ValueError('graph session requires graph-v1')
            name, _, _, native = portal_workspace.read_manifest(root, graph=True, with_native=True)
            if native is not None:
                raise ValueError('graph session does not accept native source configuration')
        except (portal_workspace.ProjectError, native_project.NativeError, AttributeError) as e:
            raise ValueError('invalid graph manifest: '+str(e)) from e
        out = root/layout_names.cache(root)/self.base.output_dir.rsplit('/',1)[-1]/name
        self.published = out
        key = (root, opt)
        self.previous = None
        source = source_id([self.sources, self.receipt] if self.receipt else self.sources)
        entry = self.results.items.get(key)
        if entry is not None:
            previous = entry.unpack()
            if same(previous['paths']):
                self.previous = previous
                if (entry.source == source and out.is_file()
                        and stat.S_IMODE(out.stat().st_mode) == 0o755
                        and self.receipt_unchanged(root, previous)):
                    current = digest(out)
                    restored = False
                    if (current != entry.output and entry.image and
                            self.results.prior_profile(key, source, current)):
                        self.restore(root, out, entry, previous, current)
                        restored = True
                    if current == entry.output or restored:
                        self.results.items.move_to_end(key)
                        info = dict(executable_reused=True, profile_restored=restored,
                                    compiled=[], reused=[], header_count=previous['dependencies'][1])
                        if self.receipt:
                            info['native_lock_sha256'] = previous['prepared']['lock']
                        action = 'Restored ' if restored else 'Reused '
                        msg = json.dumps(info)+'\n'+action+str(out.relative_to(root))+'\n'
                        return subprocess.CompletedProcess(['graph-reuse'], 0, msg.encode(), b'')
        self.current = dict(paths={}, cacheable=not self.revalidate)
        with tempfile.TemporaryFile() as self.journal:
            result = self.base.build(project, opt, graph=self)
            if not result.returncode:
                self.journal.seek(0)
                observed = json.load(self.journal)
                try:
                    self.results.commit(key, source, observed, out)
                except OSError:
                    # Publication already succeeded. A failed optional read
                    # must not report the build itself as failed.
                    self.results.remove(key)
            return result
