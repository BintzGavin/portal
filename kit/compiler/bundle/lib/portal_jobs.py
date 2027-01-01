"""Bounded, single-coordinator build of independent C translation units.

The parent session never starts threads. One isolated graph build owns all
workers. Compiler inputs, diagnostics and unfinished objects are private.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time


def parallel(cc, flags, workspace, cache, tasks, limit, *, unit_headers=None):
    if not 2 <= limit <= 8:
        raise ValueError('parallel build requires 2..8 jobs')
    # Reuse the same basenames, include order and source bytes as serial
    # compilation. No extra include flags or project search roots.
    headers = tuple(workspace.glob('*.h'))
    work = list(tasks.items())
    active = {}
    done = {}
    peak = next_job = 0
    failed = False
    with tempfile.TemporaryDirectory(prefix='.portal-jobs-', dir=cache) as tmp:
        def start(i):
            dest, source = work[i]
            unit = workspace / ('unit-' + str(i))
            unit.mkdir()
            for h in headers:
                if h.name=='program.h' and unit_headers is not None:(unit / h.name).write_text(unit_headers[dest])
                else:os.link(h, unit / h.name)
            path = unit / 'module.c'
            path.write_text(source)
            output = os.path.join(tmp, dest.name)
            with open(output, 'xb') as obj:
                os.fchmod(obj.fileno(), 0o600)
            with open(unit / 'out', 'wb') as out, open(unit / 'err', 'wb') as err:
                active[i] = subprocess.Popen([cc, *flags, '-c', str(path), '-o', output],
                                             stdout=out, stderr=err)
        try:
            while active or (not failed and next_job < len(work)):
                while not failed and next_job < len(work) and len(active) < limit:
                    start(next_job)
                    next_job += 1
                    peak = max(peak, len(active))
                for i, process in list(active.items()):
                    status = process.poll()
                    if status is not None:
                        done[i] = process
                        del active[i]
                        if status:
                            failed = True
                if active and (failed or next_job == len(work)):
                    # No more jobs to launch. No pipes to drain.
                    for i, process in active.items():
                        process.wait()
                        done[i] = process
                    active.clear()
                elif len(active) == limit:
                    time.sleep(0.002)
        finally:
            for process in active.values():
                process.wait()
        # Preserve graph order, without interleaving compiler diagnostics.
        for i in sorted(done):
            unit = workspace / ('unit-' + str(i))
            for name, stream in (('out', sys.stdout), ('err', sys.stderr)):
                with open(unit / name, 'rb') as data:
                    shutil.copyfileobj(data, stream.buffer)
                stream.flush()
        for i in sorted(done):
            p = done[i]
            if p.returncode:
                raise subprocess.CalledProcessError(p.returncode, p.args)
        for dest, _ in work:
            os.replace(os.path.join(tmp, dest.name), dest)
    return peak
