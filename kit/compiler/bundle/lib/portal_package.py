"""Export one graph-v1 library module with its verified, private dependencies."""
import argparse
import json
import os
from pathlib import Path
import posixpath
import sys
import tempfile

import portal_core as core
import portal_layout as layout
import portal_packages as packages
import portal_workspace as workspace
from portal_dist import SDK, lower, verified_sdk
from portal_frontend import CallableParser, PackageContext
from portal_impact import snapshot, encode, sha
from portal_pack import canonical, MAX_BYTES


def inspect_module(folder, entry, inputs):
    """Compile a consumer with the real resolver. Do not run any project code."""
    probe = folder/'__portal_package_probe.portal'
    while probe.exists():
        probe = probe.with_name('_'+probe.name)
    body = ('use '+json.dumps(entry)+' as portal_component;\nfn main()->i64{return 0;}\n').encode()
    probe.write_bytes(body)
    try:
        _,unit = lower(folder,probe,{**inputs,probe.name:sha(body)})
        return set(unit['inputs'])-{probe.name}
    except ValueError as exc:
        raise ValueError(str(exc).replace(str(folder)+os.sep,'').replace(probe.name+': ','')) from exc
    finally:
        probe.unlink()


def remap(data, rel, destination, stage, api, lock, names, entry):
    # Edit only import string tokens obtained from the compiler. Offsets are
    # character positions. Preserve quotes in comments, text and CRLF bytes.
    raw = data.decode('utf8')
    text = raw.replace('\r\n','\n').replace('\r','\n')
    parser = CallableParser(text,Path(rel),{})
    uses,_,_ = parser.program()
    if rel == entry and not parser.exports:
        raise ValueError(rel+': library entry has no public declarations. Choose a module with pub declarations.')
    starts = [0]
    for i,c in enumerate(raw):
        if c=='\n' or (c=='\r' and raw[i+1:i+2]!='\n'):
            starts.append(i+1)
    patches = []
    for (spec,_),token in zip(uses,parser.use_tokens,strict=True):
        if spec.startswith('pkg:'):
            target = api.named_import(stage,stage/rel,spec,lock)
        else:
            if Path(spec).is_absolute():
                raise ValueError(rel+': absolute imports are not portable')
            target = (stage/rel).parent.joinpath(spec).resolve()
        goal = names[target.relative_to(stage).as_posix()]
        if not spec.startswith('pkg:') and posixpath.normpath(posixpath.join(posixpath.dirname(destination),spec))==goal:
            continue
        path = posixpath.relpath(goal,posixpath.dirname(destination))
        start = starts[token.line-1]+token.column-1
        if not raw.startswith(token.value,start):
            raise ValueError(rel+': import token mismatch')
        patches.append((start,start+len(token.value),json.dumps(path)))
    for a,b,s in reversed(patches):
        raw = raw[:a]+s+raw[b:]
    return raw.encode('utf8')


def build(stage, captured, lock, entry, name, version, output):
    api = PackageContext()
    vendor = layout.vendor(stage)
    entry = canonical(entry).as_posix()
    if entry not in captured or not entry.endswith(layout.SOURCES) or entry.split('/')[0] in layout.VENDORS:
        raise ValueError('expected a project-local library module: '+entry)
    used = inspect_module(stage,entry,captured)
    names = {}
    pins = {}
    for rel in sorted(used):
        canonical(rel)
        if rel.startswith(vendor+'/'):
            _,alias,tail = rel.split('/',2)
            record = lock['packages'][alias]
            meta = record['manifest']
            prefix = '/'.join(('deps',alias,meta['name'],meta['version'],record['sha256']))
            pins[alias] = dict(name=meta['name'],version=meta['version'],sha256=record['sha256'],directory=prefix)
            names[rel] = prefix+'/'+tail
        else:
            names[rel] = 'modules/'+rel
    sources = {}
    written = {}
    size = 0
    for rel,dest in names.items():
        data = (stage/rel).read_bytes()
        if sha(data)!=captured[rel]:
            raise ValueError('input changed during export: '+rel)
        if not rel.startswith(vendor+'/'):
            data = remap(data,rel,dest,stage,api,lock,names,entry)
        size += len(data)
        if size>MAX_BYTES:
            raise ValueError('package exceeds 64 MiB')
        path = output/dest
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:
            f.write(data)
        written[dest] = sha(data)
        sources[rel] = dict(file=dest,source_sha256=captured[rel],export_sha256=written[dest])
    manifest = dict(name=name,version=version,entry=names[entry],files=sorted(written))
    (output/layout.PACKAGES[0]).write_text(encode(manifest)+'\n',encoding='utf8')
    rec,_ = packages.load_package(output,api.parse)
    if inspect_module(output,names[entry],written)!=set(written):
        raise ValueError('exported import closure changed')
    return dict(name=name,version=version,entry=names[entry],sha256=rec['sha256'],dependencies=pins,sources=sources)


def create(root, args):
    identity,_ = verified_sdk()
    project = workspace.manifest_data(root)
    if not isinstance(project,dict) or project.get('edition')!='graph-v1' or 'native' in project:
        raise ValueError('package needs a graph-v1 project without native bindings')
    default,_,_ = workspace.read_manifest(root,graph=True)
    name = packages.name(default if args.name is None else args.name,'package name')
    version = packages.version(args.version)
    dst = args.out
    if dst is not None:
        dst = dst.parent.resolve(strict=True)/dst.name
        if dst.is_symlink() or dst.exists() or dst.is_relative_to(root) or dst.is_relative_to(SDK):
            raise ValueError('choose a fresh output directory outside the project and SDK')
    with tempfile.TemporaryDirectory(prefix='portal-package-',dir=dst.parent if dst else None) as tmp:
        stage = Path(tmp).resolve()/'project'
        if stage.is_relative_to(root) or stage.is_relative_to(SDK):
            raise ValueError('place temporary storage outside the project and SDK')
        lock = PackageContext().verify(root)
        captured = snapshot(root,stage)
        if PackageContext().verify(stage)!=lock:
            raise ValueError('package pins changed during capture')
        output = stage.parent/'bundle'
        info = build(stage,captured,lock,args.entry,name,version,output)
        if snapshot(root)!=captured or PackageContext().verify(root)!=lock or verified_sdk()[0]!=identity:
            raise ValueError('inputs changed during export')
        if dst is not None:
            (output/'PORTAL-ORIGINS.json').write_text(encode(info)+'\n',encoding='utf8')
            if dst.exists() or dst.is_symlink():
                raise ValueError('output appeared during export')
            os.rename(output,dst)
        return info


def main(argv):
    p = argparse.ArgumentParser(prog='portal package',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--entry',required=True,help='project-relative module with public declarations')
    p.add_argument('--name',help='package name, defaults to project name')
    p.add_argument('--version',required=True,help='exact package version MAJOR.MINOR.PATCH')
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument('--list',action='store_true',help='preview files and identities without publishing a directory')
    action.add_argument('--out',type=Path,help='fresh package directory for portal add or update')
    args = p.parse_args(argv)
    try:
        info = create(workspace.locate(args.project),args)
        print(encode(info if args.list else {k:v for k,v in info.items() if k!='sources'}))
        return 0
    except (ValueError,OSError,RuntimeError,KeyError,core.Error,packages.PackageError,workspace.ProjectError) as exc:
        print('portal package: '+str(exc),file=sys.stderr)
        return 1
