"""Compile a trusted graph test snapshot first, then run it in manifest order."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

from portal_keep import artifact
from portal_warm import same, tree


class Batch:
    stage_single = True

    def __init__(self, tested, width):
        self.tested = tested
        self.roots = width
        self.active = {}
        self.ready = {}
        self.validated = {}

    def configure(self, opts):
        if not opts.graph or not opts.keep_build:
            raise ValueError('root batch needs retained graph tests')

    def validated_native(self, entry):
        # This memo exists only before the first test. Exact same compiler,
        # paths and dependency bytes. Never share inputs or executable identity.
        if entry.native not in self.validated:
            graph = self.tested.graph
            if self.tested.monolithic:
                if not graph.check_native(entry):
                    return None
                obs = graph.last[1]
            else:
                obs = entry.unpack()
                if not same(obs['paths']):
                    return None
            self.validated[entry.native] = {k: obs[k] for k in ('compiler','paths','dependencies')}
        return dict(self.validated[entry.native], inputs=entry.inputs, output=entry.output)

    def submit(self, portal, root, source, opts, out, record):
        t = self.tested
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if not pid:
            try:
                with (out.parent.parent/'out').open('xb') as stdout, (out.parent.parent/'err').open('xb') as stderr:
                    os.dup2(stdout.fileno(), 1)
                    os.dup2(stderr.fileno(), 2)
                t.log = io.BytesIO()
                t.checked = {}
                if not t.monolithic:
                    # One object budget per worker. Equal object keys take
                    # the same request-local lock before the existence check.
                    import incremental
                    incremental.root_locks = self.locks
                slots = t.slots
                result = t.miss(portal,root,source,opts,out,record)
                if not result.returncode:
                    raw = t.log.getvalue()
                    # A cacheable receipt already contains the observed paths.
                    # Transfer the raw record directly, including any image.
                    if t.slots == slots:
                        item = json.loads(raw)
                        item['checked'] = t.checked
                        raw = json.dumps(item,separators=(',',':')).encode()
                    (out.parent.parent/'receipt').write_bytes(raw)
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(int(bool(result.returncode)))
            except BaseException as exc:
                print('portal: root worker:',exc,file=sys.stderr,flush=True)
                os._exit(1)
        self.active[pid] = source, out
        if len(self.active) == self.roots:
            self.collect()

    def collect(self):
        pid = next(iter(self.active))
        _,status = os.waitpid(pid,0)
        source,out = self.active.pop(pid)
        rc = os.waitstatus_to_exitcode(status)
        if not rc:
            t = self.tested
            receipt = out.parent.parent/'receipt'
            raw = receipt.read_bytes()
            receipt.unlink()
            item = json.loads(raw)
            if 'native' in item:
                native = item['native']
                t.observe(native['paths'])
                if t.history:
                    t.history.neighbor = native
                # Concurrent workers inherited copies of the remaining
                # budget. Charge actual transfer once, in the coordinator.
                size = len(raw)
                if t.slots and size <= t.remaining:
                    t.remaining -= size
                    t.slots -= 1
                else:
                    del item['native'],item['image']
            else:
                t.observe(item.pop('checked'))
            if 'native' in item:
                t.log.write(raw)
                t.log.flush()
            else:
                t.note(item)
        self.ready[source] = out,rc,None if rc else artifact(out),True

    @contextmanager
    def prepare(self, root, opts, tests, entry, name, tmp, compile_source):
        t = self.tested
        with tempfile.TemporaryDirectory(prefix='portal-stage-',dir=tmp.parent) as folder:
            self.locks = Path(folder)/'locks'
            self.locks.mkdir()
            try:
                for i,source in enumerate([*tests,entry]):
                    # Keep the output basename (part of a full receipt).
                    base = Path(folder)/str(i)
                    base.mkdir()
                    out = base/'bin'/(str(i) if i<len(tests) else name)
                    out.parent.mkdir()
                    status = t.compile(t.graph.base.portal,root,source,opts,out)
                    if status is not None:
                        self.ready[source] = out,0,artifact(out),False
                while self.active:
                    self.collect()
            finally:
                for pid in self.active:
                    os.waitpid(pid,0)
            self.validated.clear()
            t.graph.verify_sdk()
            if tree(root) != t.graph.sources or not same(t.checked):
                raise ValueError('inputs changed during root batch')
            t.compile = self.replay
            try:
                yield
            finally:
                del t.compile

    def replay(self, portal, root, source, opts, output):
        if tree(root) != self.tested.graph.sources:
            raise ValueError('sources changed during ordered tests')
        path,rc,seal,logs = self.ready.pop(source)
        if logs:
            for name,stream in [('out',sys.stdout), ('err',sys.stderr)]:
                stream.flush()
                with (path.parent.parent/name).open('rb') as f:
                    shutil.copyfileobj(f,stream.buffer)
                stream.buffer.flush()
        if not rc:
            if artifact(path) != seal:
                raise ValueError('staged executable changed before use')
            os.replace(path,output)
        return SimpleNamespace(returncode=rc)
