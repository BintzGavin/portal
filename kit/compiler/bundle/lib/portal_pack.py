"""Pack a trusted graph-v1 project for an offline source rebuild. No program execution."""
import portal_layout as layout_names
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import portal_workspace
import native_project
import portal_core as core
import portal_packages as packages
from portal_dist import verified_sdk, SDK, lower, pack
from portal_frontend import PackageContext
from portal_impact import snapshot, encode, sha
from portal_support import PROFILE, source_id

MAX_BYTES = 64*1024*1024


def canonical(name):
    path = Path(name)
    if (not path.parts or path.is_absolute() or '..' in path.parts
            or path.as_posix()!=name or '\\' in name or any(not c.isprintable() for c in name)
            or any(x in ('.git',*layout_names.CACHES) for x in path.parts)):
        raise ValueError('expected a canonical project-relative file: '+repr(name))
    return path


def resource(root,name,remaining):
    path = canonical(name)
    if path.suffix in layout_names.SOURCES or any(part.startswith('.') for part in path.parts):
        raise ValueError('--include requires a non-hidden data file: '+name)
    p = root
    for part in path.parts:
        p = p/part
        if p.is_symlink():
            raise ValueError('symlink in data file path: '+name)
    if not p.is_file() or p.stat().st_size>remaining:
        raise ValueError('missing, non-regular or oversized data file: '+name)
    with p.open('rb') as f:
        data = f.read(remaining+1)
    if len(data)>remaining:
        raise ValueError('data exceeds archive limit')
    return data


def create(root, extra, dst):
    if dst is not None:
        dst = dst.parent.resolve(strict=True)/dst.name
        if dst.exists() or dst.is_symlink() or not dst.name.endswith('.tar.gz'):
            raise ValueError('choose a fresh .tar.gz path')
        if dst.is_relative_to(root) or dst.is_relative_to(SDK):
            raise ValueError('choose an output outside the project and SDK')
    if len(extra)>256 or len(set(extra))!=len(extra):
        raise ValueError('specify at most 256 distinct data files')
    identity,_ = verified_sdk()
    with tempfile.TemporaryDirectory(prefix='portal-input-') as temp:
        stage = Path(temp).resolve()/'project'
        if stage.is_relative_to(root):
            raise ValueError('place TMPDIR outside the project')
        lock = PackageContext().verify(root)
        captured = snapshot(root,stage)
        meta = portal_workspace.manifest_data(stage)
        if not isinstance(meta,dict) or meta.get('edition')!='graph-v1' or 'native' in meta:
            raise ValueError('pack requires graph-v1 without native configuration')
        name,entry,tests = portal_workspace.read_manifest(stage,graph=True)
        selected = {layout_names.project(stage)}
        if layout_names.lock(stage) in captured:
            selected.add(layout_names.lock(stage))
        selected.update(p for p in captured if p.startswith(layout_names.vendor(stage)+'/'))
        units = []
        for src in [entry,*tests]:
            _,record = lower(stage,src,captured)
            selected.update(record['inputs'])
            units.append(record)
        content = {rel:(stage/canonical(rel)).read_bytes() for rel in sorted(selected)}
        remaining = MAX_BYTES-sum(map(len,content.values()))
        for rel in sorted(extra):
            if rel in content:
                raise ValueError('file already included: '+rel)
            content[rel] = resource(root,rel,remaining)
            remaining -= len(content[rel])
        manifest = dict(format=1,project=name,kit=PROFILE['kit'],interfaces=PROFILE['interfaces'],
                        sdk_source_sha256=source_id(),units=units,resources=sorted(extra),
                        packages={k:dict(name=v['manifest']['name'],version=v['manifest']['version'],
                                         sha256=v['sha256'])for k,v in lock['packages'].items()},
                        files={p:sha(b)for p,b in content.items()})
        payload = {'project/'+p:b for p,b in content.items()}
        payload['PORTAL.json'] = (encode(manifest)+'\n').encode()
        payload['SHA256SUMS'] = ''.join(sha(payload[p])+'  '+p+'\n' for p in sorted(payload)).encode()
        def verify():
            if (snapshot(root)!=captured or PackageContext().verify(root)!=lock
                    or verified_sdk()[0]!=identity or any(
                        resource(root,p,len(content[p]))!=content[p] for p in extra)):
                raise ValueError('inputs changed during export')
        if dst is None:
            verify()
            return manifest
        with tempfile.TemporaryDirectory(dir=dst.parent,prefix='.portal-pack-') as work:
            output = Path(work)/'project.tar.gz'
            pack(output,name,payload)
            info = dict(format=1,project=name,files=len(content),bytes=output.stat().st_size,
                        sha256=sha(output.read_bytes()))
            verify()
            os.link(output,dst)
            return info


def main(args):
    p = argparse.ArgumentParser(description=__doc__,prog='portal pack')
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--include',action='append',default=[],metavar='DATA')
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--out',type=Path)
    choice.add_argument('--list',action='store_true',help='show selected inputs and package pins only')
    opts = p.parse_args(args)
    try:
        print(encode(create(portal_workspace.locate(opts.project),opts.include,opts.out)))
        return 0
    except (ValueError,OSError,RuntimeError,KeyError,UnicodeError,packages.PackageError,
            native_project.NativeError,portal_workspace.ProjectError,core.Error) as exc:
        print('portal pack: '+str(exc),file=sys.stderr)
        return 1
