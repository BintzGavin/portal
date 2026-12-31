"""Explicit monolithic link and root scheduling options for trusted projects."""
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from functools import partial
from pathlib import Path


def parse(args):
    compact = static = False
    roots = None
    while args and args[0] in ('--compact', '--static-pie', '--roots'):
        flag, *args = args
        if flag == '--static-pie' and not (static or compact):
            static = True
        elif flag == '--compact' and not (static or compact):
            compact = True
        elif flag == '--roots' and roots is None and args[:1] and args[0] in ('1','2','3','4'):
            roots = int(args.pop(0))
        else:
            raise ValueError('choose --compact or --static-pie and optionally --roots 1..4 once')
    if args[:1] == ['compiler']:
        raise ValueError('build options require a graph-v1 project')
    return Pipeline(compact, roots, static), args


def compact_link(base, flags, output, links, source, target):
    if (target.os, target.libc) != ('linux','gnu') or not target.triple.startswith('x86_64-'):
        raise ValueError('--compact requires GNU/Linux x86_64')
    # Keep the existing compiler flags and language semantics. Preserve
    # separate executable pages. Never retry with another linker on error.
    subprocess.run([*base, *flags, '-fuse-ld=lld', '-Wl,--threads=1,-z,separate-code',
                    '-o', str(output), *links], check=True)


class Pipeline:
    def __init__(self, compact, roots, static=False):
        self.driver = compact_link if compact else None
        if static:
            from portal_static import link
            self.driver = link
        self.compact = compact
        self.roots = roots

    def configure(self, opts):
        if (not opts.graph or opts.command not in ('build','test') or opts.incremental
                or opts.native_manifest is not None or opts.native_receipt is not None
                or getattr(opts, 'jobs', None) is not None):
            raise ValueError('--compact/--static-pie/--roots require graph-v1 full build or test without native bindings')
        if self.roots is not None and not getattr(opts, 'keep_build', False):
            raise ValueError('--roots requires test --cases FILE --keep-build')
        if self.compact:
            if not shutil.which('ld.lld'):
                raise ValueError('--compact requires ld.lld on PATH')
        if self.driver:
            opts.isolated = partial(opts.isolated, full_driver=self.driver)

    @contextmanager
    def prepare(self, root, opts, tests, entry, name, tmp, compile_source):
        from portal_fast import preload, spawn
        from portal_keep import artifact
        compiler = preload(graph=True)
        original = opts.isolated
        # Build command lines through the project's normal argument builder.
        plan = []
        try:
            opts.isolated = lambda root, args, capture: args
            for i, source in enumerate([*tests, entry]):
                out = tmp / (str(i) if i < len(tests) else name)
                args = compile_source(root, source, 'build', opts, out)
                plan.append((args, out))
        finally:
            opts.isolated = original

        with tempfile.TemporaryDirectory(prefix='portal-roots-', dir=tmp.parent) as sd:
            staged = {}
            driver = self.driver
            # Fixed-size waves bound live children and parent file descriptors.
            for start in range(0, len(plan), self.roots):
                active = {}
                try:
                    for args, out in plan[start:start + self.roots]:
                        folder = Path(sd) / out.name
                        folder.mkdir()
                        candidate = folder / 'program'
                        cmd = args.copy()
                        cmd[cmd.index('-o')+1] = str(candidate)
                        with (folder/'stdout.log').open('xb') as so, (folder/'stderr.log').open('xb') as se:
                            pid = spawn(compiler, root, cmd, so, se, None, driver)
                            active[pid] = (args, out, candidate)
                    while active:
                        pid = next(iter(active))
                        _, status = os.waitpid(pid, 0)
                        args, out, candidate = active.pop(pid)
                        rc = os.waitstatus_to_exitcode(status)
                        seal = None if rc else artifact(candidate)
                        staged[tuple(args)] = rc, out, candidate, seal
                finally:
                    for pid in active:
                        try:
                            os.waitpid(pid, 0)
                        except ChildProcessError:
                            pass

            def replay(directory, args, capture):
                if directory != root or capture or tuple(args) not in staged:
                    raise ValueError('unexpected compile request during ordered tests')
                rc, out, candidate, seal = staged.pop(tuple(args))
                for log, stream in [('stdout.log',sys.stdout), ('stderr.log',sys.stderr)]:
                    stream.flush()
                    with (candidate.parent/log).open('rb') as f:
                        shutil.copyfileobj(f, stream.buffer)
                    stream.buffer.flush()
                if not rc:
                    if artifact(candidate) != seal:
                        raise ValueError('staged executable changed before use')
                    os.replace(candidate, out)
                return subprocess.CompletedProcess(args, rc)

            try:
                opts.isolated = replay
                yield
            finally:
                opts.isolated = original
