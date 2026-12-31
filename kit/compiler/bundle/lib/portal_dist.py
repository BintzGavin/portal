"""Reproducible offline C source distribution for trusted graph-v1 projects."""
import portal_layout as layout_names
import argparse
import gzip
import io
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import portal_workspace
import native_project
import portal_core as core
import portal_packages as packages
from portal_build_session import manifest_files, verify_coverage
from portal_impact import snapshot, encode, sha
from portal_frontend import compiler_session, lower_callable_project, PackageContext
from portal_local_closure import LocalEmit
from target_profile import LINUX_LINK

LIB = Path(__file__).resolve().parent
SDK = LIB.parent

def verified_sdk():
    manifest = SDK/'SHA256SUMS'
    if manifest.is_symlink():
        raise ValueError('invalid SDK manifest')
    identity = sha(manifest.read_bytes())
    files = manifest_files(SDK)
    verify_coverage(SDK,files)
    if sha(manifest.read_bytes()) != identity:
        raise ValueError('SDK manifest changed during verification')
    return identity,files

def headers(text, verified, result, stack=()):
    for line in text.split('\n'):
        if not re.match(r'^\s*#\s*include\b',line):
            continue
        if re.fullmatch(r'\s*#\s*include\s*<[^>]+>\s*',line):
            continue
        match = re.fullmatch(r'\s*#\s*include\s*"([a-zA-Z0-9_]+\.h)"\s*',line)
        if not match:
            raise ValueError('unsupported generated include: '+line)
        name = match[1]
        if name in stack:
            raise ValueError('cyclic SDK include: '+name)
        if name in result:
            continue
        path = LIB/name
        if path not in verified:
            raise ValueError('header absent from SDK: '+name)
        data = path.read_bytes()
        if sha(data) != verified[path]:
            raise ValueError('header changed: '+name)
        result[name] = data
        headers(data.decode('utf-8'),verified,result,(*stack,name))

def lower(stage, source, captured, native=None):
    root = native.root if native else stage
    source = root/source.relative_to(stage)
    bundle = native.bundle() if native else None
    used = {}
    def read(path):
        path = path.resolve()
        rel = path.relative_to(root).as_posix()
        used[rel] = captured[rel]
        return (stage/rel).read_text(encoding='utf-8')
    try:
        with compiler_session(bundle):
            foreign = {}
            program = lower_callable_project(source,root,read,foreign,native_bundle=bundle)
            if bundle:
                from portal_prepared import PreparedEmit
                emitter = PreparedEmit(program,foreign,diagnostics=True,opaque_resources=bundle.resources)
            else:
                emitter = LocalEmit(program,foreign,diagnostics=True)
            text = emitter.compile()
            if bundle:
                bundle.finalize()
                bundle.recheck()
            links = core.system_links(emitter,foreign)
    except core.Error as exc:
        raise ValueError(f'{source.relative_to(root)}: {exc}') from exc
    flags = ['-pthread'] if text.startswith('#define LT_PARALLEL 1') else []
    data = text.encode('utf-8')
    return data,dict(source=source.relative_to(root).as_posix(),inputs=used,
                     emitted_sha256=sha(data),flags=flags,links=links)

def layout(units, includes):
    return {**units,**{'include/'+name:data for name,data in includes.items()}}

def recipe(units, payload, native=None):
    # Paths are generated or strictly validated by SourceBindings. Neither
    # source filenames nor project or package names become Make syntax.
    paths = sorted(payload)
    parents = sorted({str(Path(p).parent) for p in paths if '/' in p})
    lines = ['.PHONY: all check verify', 'all: verify']
    def start():
        setup = ['set -eu', 'd=$$(mktemp -d .parcel.XXXXXXXX)',
                 """trap 'rm -rf "$$d"' EXIT"""]
        if parents:
            setup.append('mkdir '+' '.join('"$$d/'+p+'"' for p in parents))
        # Copy only the declared C payload. A stray adjacent header or an
        # unrelated user fixture must never enter quoted include lookup.
        for path in [*paths,'manifest.json','Makefile','SHA256SUMS']:
            setup.append('cp '+path+' "$$d/'+path+'"')
        setup.append('(cd "$$d" && sha256sum --strict --quiet -c SHA256SUMS)')
        if native:
            setup.extend(native.commands())
        return setup
    def compile_one(name,dest):
        unit = units[name]
        cmd = ['$(CC)',*core.REQUIRED_C11,'-I"$$d/include"','"$$d/'+name+'"',
               *unit['flags'],'-O2',*LINUX_LINK,'-o','"$$d/'+dest+'"',*(native.objects() if native else []),*unit['links']]
        return ' '.join(cmd)
    def shell(parts):
        if native and sum(len(part)+4 for part in parts)>100000:
            raise ValueError('native distribution exceeds single recipe size limit')
        return '\t@'+('; '+chr(92)+'\n\t').join(parts)
    lines.append(shell([*start(),compile_one('program.c','app'),
                       'test ! -L bin','mkdir -p bin','mv -T "$$d/app" bin/app']))
    lines.append('verify:\n\t@sha256sum --strict --quiet -c SHA256SUMS')
    if native:
        lines.append('\t@sha256sum --strict --quiet -c system.sha256')
    lines.append('check: verify')
    tests = [n for n in units if n!='program.c']
    if not tests:
        lines.append('\t@echo "No tests packaged" >&2; exit 1')
    else:
        check = [*start(),'failed=0']
        for i,name in enumerate(tests):
            binary = 'case'+str(i)
            check.extend([compile_one(name,binary),
                'if timeout -k 1s 10s "$$d/'+binary+'"; then echo PASS '+name+
                '; else echo FAIL '+name+' >&2; failed=1; fi'])
        lines.append(shell([*check,'exit $$failed']))
    return ('\n'.join(lines)+'\n').encode()

def collect(stage,original,with_tests,identity,verified,native=None):
    meta = portal_workspace.manifest_data(stage)
    if not isinstance(meta,dict) or meta.get('edition')!='graph-v1':
        raise ValueError('dist requires an explicit graph-v1 project')
    if 'native' in meta:
        raise ValueError('native source configurations cannot be distributed')
    project,entry,tests = portal_workspace.read_manifest(stage,graph=True)
    PackageContext().verify(stage)
    units,inputs,includes = {},{},{}
    if native:
        includes["lt_local_binding.h"] = native.header
    roots = [('program.c',entry)]
    if with_tests:
        roots.extend((f'tests/t{i:04d}.c',src) for i,src in enumerate(tests))
    for label,src in roots:
        data,row = lower(stage,src,original,native)
        headers(data.decode('utf-8'),verified,includes)
        units[label] = data
        inputs[label] = row
    payload = layout(units,includes)
    manifest = dict(format=1,project=project,sdk_sha256=identity,
                    manifest_sha256=original[layout_names.project(stage)],lock_sha256=original.get(layout_names.lock(stage)),
                    target='x86_64-linux-gnu',units=inputs,
                    headers={k:sha(v) for k,v in includes.items()})
    if native:
        manifest['format'] = 2
        manifest['native'] = native.info
        payload.update(native.files)
    payload['Makefile'] = recipe(inputs,payload,native)
    payload['manifest.json'] = (encode(manifest)+'\n').encode()
    payload['SHA256SUMS'] = ''.join(sha(payload[p])+'  '+p+'\n' for p in sorted(payload)).encode()
    return project,payload

def pack(out, project, payload):
    with out.open('xb') as raw, gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0,compresslevel=9) as gz:
        with tarfile.open(fileobj=gz,mode='w|',format=tarfile.USTAR_FORMAT) as archive:
            for name in sorted(payload):
                body = payload[name]
                info = tarfile.TarInfo(project+'/'+name)
                info.mode,info.size = 0o644,len(body)
                archive.addfile(info,io.BytesIO(body))

def export(root,output,with_tests,receipt=None):
    dst = output.parent.resolve(strict=True)/output.name
    if not dst.name.endswith('.tar.gz') or dst.exists() or dst.is_symlink():
        raise ValueError('choose a new .tar.gz output file')
    if dst.is_relative_to(SDK) or dst.is_relative_to(root/layout_names.vendor(root)):
        raise ValueError('output inside SDK or project vendor tree')
    identity,verified = verified_sdk()
    with tempfile.TemporaryDirectory(prefix='portal-dist-') as temp:
        stage = Path(temp).resolve()/'project'
        if stage.is_relative_to(root):
            raise ValueError('place TMPDIR outside the project')
        original = snapshot(root,stage)
        PackageContext().verify(root)
        native = None
        if receipt is not None:
            from portal_dist_native import SourceBindings
            try:
                native = SourceBindings(root,receipt)
            except (AttributeError,TypeError,IndexError,KeyError,RecursionError) as exc:
                raise ValueError('malformed native distribution inputs') from exc
        project,payload = collect(stage,original,with_tests,identity,verified,native)
        with tempfile.TemporaryDirectory(dir=dst.parent,prefix='.parcel-') as work:
            archive = Path(work)/'dist.tar.gz'
            pack(archive,project,payload)
            digest = sha(archive.read_bytes())
            PackageContext().verify(root)
            if snapshot(root)!=original or verified_sdk()[0]!=identity:
                raise ValueError('source or SDK changed during export')
            if native:
                native.prepared.recheck()
            os.link(archive,dst)
    return digest

def main(argv=None):
    p = argparse.ArgumentParser(prog='portal dist',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--with-tests',action='store_true',help='include generated C for declared tests, without fixtures')
    p.add_argument('--native-receipt',help='include trusted local C adapters from a verified static preparation')
    a = p.parse_args(argv)
    try:
        digest = export(portal_workspace.locate(a.project),a.out,a.with_tests,a.native_receipt)
        print(digest+'  '+str(a.out))
        return 0
    except (ValueError,OSError,RuntimeError,KeyError,packages.PackageError,
            native_project.NativeError,portal_workspace.ProjectError,core.Error) as exc:
        print('portal dist: '+str(exc),file=sys.stderr)
        return 1
