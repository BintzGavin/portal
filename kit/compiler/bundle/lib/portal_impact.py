"""Graph-v1 source impact. No execution without --run, no stored verdict cache."""
import portal_layout as layout_names
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import portal_workspace
import portal_project
import portal_core as core
import portal_packages as packages
import portal
from contextlib import chdir, redirect_stdout
from portal_frontend import compiler_session, lower_callable_project, PackageContext
from portal_local_closure import LocalEmit

def sha(data):
    return hashlib.sha256(data).hexdigest()

def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'))

def fingerprint(obj):
    return sha(encode(obj).encode())

def fail(message):
    raise ValueError(message)

def snapshot(root, destination=None):
    """Copy compiler inputs only. Preserve exact bytes before newline decoding."""
    out = {}
    total = 0
    manifest, lock, vendor = layout_names.project(root), layout_names.lock(root), layout_names.vendor(root)
    def raise_error(exc):
        raise exc
    for folder, dirs, files in os.walk(root, onerror=raise_error):
        parent = Path(folder)
        if parent == root:
            dirs[:] = [d for d in dirs if d not in (*layout_names.CACHES, '.git')]
        for d in dirs:
            if (parent/d).is_symlink():
                fail('source directory symlink unsupported: '+str(parent/d))
        for f in files:
            path = parent/f
            rel = path.relative_to(root).as_posix()
            if not (f.endswith(layout_names.SOURCES) or rel in (manifest, lock)
                    or rel.startswith(vendor+'/')):
                continue
            if path.is_symlink() or not path.is_file():
                fail('regular project source required: '+rel)
            remaining = 64*1024*1024-total
            if len(out) >= 10000 or path.stat().st_size > remaining:
                fail('project exceeds 10000 files or 64 MiB of source')
            with path.open('rb') as stream:
                data = stream.read(remaining+1)
            total += len(data)
            if len(data) > remaining:
                fail('source grew during capture')
            out[rel] = sha(data)
            if destination:
                p = destination/rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
    return out

def analyze(root, path):
    # The qualified graph-v1 emit-c path. No projected AST or guessed call graph.
    used = set()
    def read(p):
        p = p.resolve()
        used.add(p.relative_to(root).as_posix())
        return p.read_text(encoding='utf-8')
    with compiler_session():
        foreign = {}
        program = lower_callable_project(path, root, read, foreign)
        emitter = LocalEmit(program, foreign)
        emitted = emitter.compile()
        effects = core.effect_report.report(emitter, root)
        # Include even unreachable functions. Dynamic dispatch cannot exclude an
        # operation whose source the checker attributed to a different function.
        conservative = set(effects['effects'])
        for fn in effects['functions']:
            conservative.update(fn['direct'])
        if foreign:
            conservative.add('foreign')
        return dict(c_sha256=sha(emitted.encode()), inputs=sorted(used),
                    effects=sorted(conservative))

def previous(path):
    if not path:
        return {}
    if path.stat().st_size > 32*1024*1024:
        fail('previous report too large')
    data = json.loads(path.read_text(encoding='utf8'), object_pairs_hook=packages.unique)
    if not isinstance(data, dict) or data.get('schema') != 'portal-impact-1':
        fail('expected an impact report')
    check = data.pop('digest', None)
    if fingerprint(data) != check or fingerprint(data.get('files')) != data.get('revision'):
        fail('previous report is incomplete or changed')
    data['digest'] = check
    return data

def inspect(root, old, *, entry_cases=False):
    meta = portal_workspace.manifest_data(root)
    if not isinstance(meta,dict) or meta.get('edition') != 'graph-v1':
        fail('impact requires a graph-v1 project')
    name, entry, tests, native = portal_workspace.read_manifest(root, with_native=True, graph=True)
    if native is not None:
        fail('native configurations require full project tests')
    if not tests and not entry_cases:
        fail('manifest has no tests; supply --cases for entry-only validation')
    if old and old.get('project') != name:
        fail('previous report belongs to another project')
    package = PackageContext()
    package.verify(root)
    results = {}
    for src in [entry,*tests]:
        key = src.relative_to(root).as_posix()
        try:
            results[key] = analyze(root,src)
        except (core.Error,ValueError) as exc:
            fail(key+': '+str(exc))
    return name, entry.relative_to(root).as_posix(), results

def plan(stage, files, old, profile, entry_cases=None):
    name, entry, results = inspect(stage, old, entry_cases=entry_cases is not None)
    base = old.get('files',{})
    changed = sorted(k for k in base.keys() | files.keys() if base.get(k)!=files.get(k))
    prior = old.get('tests',{})
    roots = {k:r for k,r in results.items() if k!=entry}
    revision = fingerprint(files)
    result = dict(schema='portal-impact-1', project=name, profile=profile,
                  revision=revision, previous=old.get('digest'), files=files,
                  changed=changed, entry=entry, entry_analysis=results[entry],
                  removed=sorted(prior.keys()-roots.keys()), tests=roots)
    result['entry_changed'] = (old.get('entry') != entry or
        old.get('entry_analysis',{}).get('c_sha256') != results[entry]['c_sha256'])
    for key,row in roots.items():
        before = prior.get(key,{})
        row['changed_inputs'] = sorted((set(row['inputs'])|set(before.get('inputs',[]))).intersection(changed))
        reasons = []
        if not before:
            reasons.append('new')
        elif old.get('profile') != profile:
            reasons.append('profile')
        elif before['c_sha256'] != row['c_sha256']:
            reasons.append('emission')
        elif not before.get('last_pass'):
            reasons.append('unverified')
        if row['effects']:
            reasons.append('effects')
        row['reasons'] = reasons
        row['outcome'] = 'pending' if reasons else 'not-run'
        if not reasons:
            row['last_pass'] = before['last_pass']
    result['selected'] = [k for k,row in roots.items() if row['reasons']]
    if entry_cases is not None:
        result['entry_cases'] = entry_cases
    result['plan'] = fingerprint(result)
    return result

def build_root(stage, key, exe, args):
    with chdir(stage), redirect_stdout(sys.stderr):
        try:
            return portal.cli(['--edition','graph-v1','build',str(stage/key),
                '--source-root',str(stage),'-o',str(exe),'--cc',args.cc,'--opt',args.opt])
        except SystemExit as exc:
            return exc.code


def capture_cases(root, relative):
    path = portal_workspace.contained(root, relative, 'case manifest', '.json', True)
    # The established runner limits the manifest to four MiB, even if it grows.
    limit = 4 * portal_project.CASE_LIMIT
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        fail('case manifest too large')
    return path.relative_to(root).as_posix(), data


def capture_fixtures(root, names):
    """Explicit regular data files; keep path and bytes bound to the preview."""
    if len(names) > 256:
        fail('at most 256 fixture files')
    captured = {}
    remaining = 64 * 1024 * 1024
    for name in names:
        relative = Path(name)
        if relative.is_absolute() or not relative.parts or '..' in relative.parts or relative.parts[0].startswith('.'):
            fail('fixture requires a relative project data path: '+name)
        # Reject symlink aliases, including symlinked ancestor directories.
        path = root / relative
        if path.resolve() != path or not path.is_file():
            fail('fixture must be a regular file without symlinks: '+name)
        key = relative.as_posix()
        if key in captured:
            fail('duplicate fixture: '+key)
        if path.stat().st_size > remaining:
            fail('fixtures exceed 64 MiB')
        with path.open('rb') as stream:
            body = stream.read(remaining + 1)
        remaining -= len(body)
        if remaining < 0:
            fail('fixtures exceed 64 MiB')
        captured[key] = body
    return captured


def fixture_workspace(work, fixtures):
    for key, body in fixtures.items():
        path = work / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)


def execute_cases(stage, root, result, args, cases, fixtures=None):
    record = result['entry_cases']
    exe = stage.parent/'entry-runner'
    if build_root(stage, result['entry'], exe, args):
        record['status'] = 'compile-error'
        for row in record['results']:
            row['outcome'] = 'not-run'
        return False
    record['executable_sha256'] = sha(exe.read_bytes())
    passed = True
    for case, row in zip(cases, record['results']):
        if fixtures is None:
            problem = portal_project.run_case(root, exe, case)
        else:
            with tempfile.TemporaryDirectory(prefix='entry-case-',dir=stage.parent) as folder:
                work = Path(folder)
                fixture_workspace(work, fixtures)
                problem = portal_project.run_case(work,exe,case)
        row['outcome'] = 'passed' if problem is None else 'failed'
        if problem is not None:
            row['reason'] = problem
            passed = False
    record['status'] = 'passed' if passed else 'failed'
    return passed


def execute(stage, root, result, args):
    # Same monolithic native compiler and test ABI as portal test. The program
    # sees the actual working directory, never the temporary copy of its code.
    failed = False
    for i,key in enumerate(result['selected']):
        row = result['tests'][key]
        exe = stage.parent/('runner'+str(i))
        # The compiler session scopes global frontend tables and sys.argv.
        # Only one compilation can be active in this process at a time.
        status = build_root(stage, key, exe, args)
        if status:
            row['outcome'] = 'compile-error'
        else:
            try:
                proc = subprocess.run([str(exe)],cwd=root,timeout=10,stdout=sys.stderr)
                row['exit'] = proc.returncode
                row['outcome'] = 'failed' if proc.returncode else 'passed'
                if not proc.returncode:
                    row['last_pass'] = result['revision']
            except subprocess.TimeoutExpired:
                row['outcome'] = 'timeout'
        failed |= row['outcome'] != 'passed'
    return 'failed' if failed else ('selected-passed' if result['selected'] else 'nothing-selected')

def main(argv=None):
    p = argparse.ArgumentParser(prog='portal impact',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--since',type=Path,help='previous local JSON report')
    p.add_argument('--run',action='store_true',help='execute selected trusted module tests and all explicitly requested entry cases')
    p.add_argument('--cases',help='project-relative entry-process JSON cases; bind exact case bytes to the review and always run them with --run')
    p.add_argument('--fixture',action='append',default=[],help='relative data file; bind its bytes and use a fresh fixture-only working directory for each entry case (repeatable)')
    p.add_argument('--expect',help='require the exact reviewed plan hash')
    p.add_argument('--cc',default='gcc')
    p.add_argument('--opt',choices=('O0','O1','O2','O3','Os'),default='O2')
    a = p.parse_args(argv)
    try:
        root = portal_workspace.locate(a.project)
        if a.fixture and a.cases is None:
            fail('--fixture requires --cases')
        a.cc = portal_workspace.select_cc(a.cc)
        sdk = Path(__file__).resolve().parents[1]
        profile = dict(sdk=sha((sdk/'SHA256SUMS').read_bytes()),cc=a.cc,
                       driver=sha(Path(a.cc).read_bytes()),opt=a.opt)
        old = previous(a.since)
        with tempfile.TemporaryDirectory(prefix='portal-impact-') as td:
            stage = Path(td).resolve()/'source'
            if stage.is_relative_to(root):
                fail('place TMPDIR outside project')
            files = snapshot(root,stage)
            PackageContext().verify(root)
            if layout_names.project(root) not in files:
                fail('missing project manifest')
            case_capture = None
            case_rows = None
            entry_cases = None
            fixtures = capture_fixtures(root,a.fixture) if a.fixture else None
            if a.cases is not None:
                case_capture = capture_cases(root, a.cases)
                # Parse exactly the bytes hashed into the plan, not a second live read.
                case_dir = stage.parent/'cases'
                case_dir.mkdir()
                (case_dir/'manifest.json').write_bytes(case_capture[1])
                case_rows = portal_project.read_cases(case_dir, 'manifest.json')
                entry_cases = dict(path=case_capture[0], sha256=sha(case_capture[1]),
                                   status='pending', results=[dict(name=c[0],outcome='pending') for c in case_rows])
                if fixtures is not None:
                    entry_cases['fixtures'] = {key:sha(body) for key,body in sorted(fixtures.items())}
                    entry_cases['working_directory'] = 'fresh-fixture-copy-per-case'
            result = plan(stage,files,old,profile,entry_cases)

            if a.expect is not None and result['plan'] != a.expect:
                fail('reviewed plan changed; rerun impact')
            def stable():
                PackageContext().verify(root)
                if snapshot(root)!=files or snapshot(stage)!=files:
                    fail('source changed during impact; discard results')
                if case_capture is not None and capture_cases(root, a.cases) != case_capture:
                    fail('case manifest changed during impact; discard results')
                if fixtures is not None and capture_fixtures(root,a.fixture) != fixtures:
                    fail('fixtures changed during impact; discard results')
            stable()
            result['status'] = 'preview'
            if a.run:
                module_status = execute(stage,root,result,a)
                result['status'] = module_status
                if case_rows is not None:
                    result['module_status'] = module_status
                    case_passed = execute_cases(stage,root,result,a,case_rows,fixtures)
                    result['status'] = ('failed' if module_status == 'failed' or not case_passed else
                        ('selected-and-cases-passed' if result['selected'] else 'cases-passed'))
                stable()
            result['digest'] = fingerprint(result)
            print(encode(result))
            return int(result['status']=='failed')
    except (OSError,RuntimeError,ValueError,core.Error,portal_workspace.ProjectError,
            packages.PackageError,KeyError,TypeError,AttributeError) as exc:
        print('portal impact: '+str(exc),file=sys.stderr)
        return 1
