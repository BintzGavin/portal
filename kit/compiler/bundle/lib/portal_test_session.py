"""Session-only graph test driver. Reuse compilation, never test results."""
import base64
import io
import json
import os
import shutil
import stat
import tempfile
from types import SimpleNamespace

from portal_resident import source_id
from portal_warm import digest, same, tree


class Tested:
    def __init__(self, graph, cases, *, history=False, roots=None):
        self.pipeline = None
        if roots:
            from portal_root_batch import Batch
            self.pipeline = Batch(self, roots)
        self.use_history = history
        self.history = None
        self.graph = graph
        self.cases = cases
        self.cc = graph.cc
        self.monolithic = getattr(graph, 'monolithic', False)
        self.checked = {}
        self.remaining = graph.results.limit
        self.slots = graph.results.entries

    def run(self, project, opt):
        g = self.graph
        if opt not in ('O0','O1','O2','O3','Os'):
            raise ValueError('invalid opt')
        if self.monolithic:
            resolved = shutil.which(g.requested)
            if not resolved or os.path.abspath(resolved) != self.cc:
                raise ValueError('driver resolution changed; restart session')
        root = g.base._inside(g.base.workspace / project)
        g.verify_sdk()
        g.sources = tree(root)
        if self.use_history:
            from portal_history import History
            self.history = History(root,g.sources)
        g.receipt = None
        self.revision = source_id([str(root),g.sources])
        try:
            with tempfile.TemporaryFile() as self.log:
                result = g.base.build(project, opt, graph=self)
                if not result.returncode:
                    self.log.seek(0)
                    result.retained = self.accept(root, opt, not result.stderr)
                return result
        finally:
            g.sources = None

    def accept(self, root, opt, store):
        cache = self.graph.results
        hits = total = 0
        retained = None
        for line in self.log:
            record = json.loads(line)
            if 'kept' in record:
                retained = record['kept']
                continue
            total += 1
            key = (root / record['source'], record['key'] if self.history else opt)
            if record['hit']:
                hits += 1
                if key in cache.items:
                    cache.items.move_to_end(key)
            elif store and 'native' in record:
                cache.commit(key, self.revision, record['native'], None,
                             staged=base64.b64decode(record['image']))
        return dict(sha256=retained, roots=total, reused=hits)

    def note(self, data):
        self.log.write(json.dumps(data,separators=(',',':')).encode()+b'\n')
        self.log.flush()

    def check(self, pending):
        self.graph.verify_sdk()
        if pending.inputs[0] != self.graph.sources or not same(self.checked):
            raise ValueError('inputs changed during test request')
        # Consumed by the parent only after successful canonical commit.
        self.note(dict(kept=pending.tested[1]))

    def compile(self, portal, root, source, opts, output):
        g = self.graph
        key = (source, opts.opt)
        if self.history:
            entry, matched = self.history.choose(g.results.items,source,opts.opt)
        else:
            entry = g.results.items.get(key)
        g.previous = None
        g.current = dict(paths={}, cacheable=not g.revalidate)
        record = dict(source=str(source.relative_to(root)), hit=False)
        if not self.pipeline and tree(root) != g.sources:
            raise ValueError('sources changed during test request')
        if entry and not g.revalidate:
            if self.pipeline:
                g.previous = self.pipeline.validated_native(entry)
            elif g.check_native(entry) if self.monolithic else same(entry.unpack()['paths']):
                g.previous = entry.unpack()
            if g.previous is not None:
                exact = matched is not None if self.history else entry.source == self.revision
                if exact and entry.image:
                    if self.history:
                        record['key'] = matched
                    with output.open('xb') as f:
                        f.write(entry.image)
                    output.chmod(json.loads(entry.inputs)[1] if self.monolithic else 0o755)
                    if digest(output) != entry.output:
                        raise ValueError('staged executable identity mismatch')
                    self.observe(g.previous['paths'])
                    self.note(dict(record,hit=True))
                    return SimpleNamespace(returncode=0)
        if self.pipeline:
            return self.pipeline.submit(portal,root,source,opts,output,record)
        return self.miss(portal,root,source,opts,output,record)

    def miss(self, portal, root, source, opts, output, record):
        g = self.graph
        if self.history:
            from portal_history import Imports
            portal = Imports(portal,g.sources)
            prior = self.history.neighbor
            if g.previous is None and prior is not None and same(prior['paths']):
                # Compiler and dependency observations only. The native
                # backends still compare profiles, inputs and actual headers.
                g.previous = prior
        with io.BytesIO() as g.journal:
            result = g.compile(portal,root,source,opts,output)
            data = g.journal.getvalue()
        if not result.returncode:
            self.observe(g.current['paths'])
            # Bound transfer to parent as well as the resident payload.
            size = output.stat().st_size
            if self.history:
                if not portal.complete or str(source.resolve()) not in portal.paths:
                    record["key"] = ""
                    self.note(record)
                    return result
                record['key'] = self.history.signature(opts.opt,sorted(portal.paths))
                if data and g.current['cacheable']:
                    self.history.neighbor = g.current
            if (data and g.current['cacheable'] and self.slots > 0
                    and (self.monolithic or stat.S_IMODE(output.stat().st_mode) == 0o755)
                    and size <= min(g.results.limit//4, 1024*1024)
                    and len(data)+size+len(record.get('key','')) <= self.remaining):
                record.update(native=json.loads(data),image=base64.b64encode(output.read_bytes()).decode())
                self.remaining -= len(data)+size+len(record.get('key',''))
                self.slots -= 1
            self.note(record)
        return result

    def observe(self, paths):
        for path, expected in paths.items():
            if self.checked.setdefault(path,expected) != expected:
                raise ValueError('native inputs changed between test roots')
