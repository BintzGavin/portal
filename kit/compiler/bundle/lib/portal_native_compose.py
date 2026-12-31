"""Explicit, no-build composition of trusted project-local static native manifests."""
import portal_layout as layout_names
import argparse, hashlib, json, os, pathlib, re, sys, tempfile
from portal_native import NativeBundle, pinned_bytes, strict_pairs, MAX_HEADER
from portal_native_prepare import root_path, project_path
from portal_frontend import PackageContext, portal_compiler

def compose(a):
    root=root_path(a.project)
    if not 2<=len(a.manifest)<=16:raise ValueError('provide 2..16 explicit manifests')
    out=project_path(root,a.out,'.json',exist=False)
    if out.exists() or out.is_symlink() or not out.parent.is_dir():raise ValueError('output must be absent with existing parent')
    lock=None
    if (root/layout_names.lock(root)).exists() or (root/layout_names.vendor(root)).exists():
        lock=PackageContext().verify(root)
    entries=[];formats=[];seen_inputs=set();seen_objects=set();seen_object_paths=set();seen_guards=set();receipts=[]
    with tempfile.TemporaryDirectory(prefix='.native-compose-',dir=root) as td:
        tmp=pathlib.Path(td)
        for i,rel in enumerate(a.manifest):
            source=project_path(root,rel,'.json')
            if source in seen_inputs:raise ValueError('duplicate manifest input')
            seen_inputs.add(source)
            raw=pinned_bytes(root,source.relative_to(root).as_posix(),MAX_HEADER,'.json')
            data=json.loads(raw,object_pairs_hook=strict_pairs)
            if not isinstance(data,dict) or type(data.get('format')) is not int or data['format'] not in (1,2,4):
                raise ValueError('composition supports only static manifest formats 1, 2, 4; shared format 3 is not supported')
            f=tmp/f'input-{i}.json';f.write_bytes(raw)
            part=NativeBundle(root,f,lock)  # Validate the exact input snapshot before normalization.
            formats.append(data['format'])
            for binding in data['bindings']:
                obj=binding['object'];digest=obj['sha256'];path=obj['path']
                if digest in seen_objects or path in seen_object_paths:raise ValueError('duplicate linked object across manifest bindings')
                seen_objects.add(digest);seen_object_paths.add(path)
                # The existing compiler concatenates headers. Detect conventional
                # include guards that would silently suppress a later header.
                header=part.entries[binding['scope']][1].decode('utf-8')
                clean=re.sub(r'/\*.*?\*/|//[^\n]*','',header,flags=re.S)
                guard=re.match(r'\s*#\s*ifndef\s+([A-Za-z_][A-Za-z0-9_]*)\s*\n\s*#\s*define\s+\1(?:\s|$)',clean)
                if guard:
                    name=guard.group(1)
                    if name in seen_guards:raise ValueError('duplicate conventional native header guard: '+name)
                    seen_guards.add(name)
                entries.append(dict(binding))
            receipts.append({'path':rel,'sha256':hashlib.sha256(raw).hexdigest()})
        target=max(formats)
        if target!=1:
            for binding in entries:binding.setdefault('resources',{})
        combined={'format':target,'bindings':sorted(entries,key=lambda e:e['scope'])}
        content=(json.dumps(combined,sort_keys=True,indent=2)+'\n').encode()
        f=tmp/'combined.json';f.write_bytes(content)
        NativeBundle(root,f,lock)  # Reuse compiler guard against collisions/identity/artifact drift.
        for rec in receipts:
            if hashlib.sha256(pinned_bytes(root,rec['path'],MAX_HEADER,'.json')).hexdigest()!=rec['sha256']:
                raise ValueError('input manifest drift during composition')
        # Entire validated file becomes visible atomically; never overwrite output.
        os.link(f,out)
    print(json.dumps({'format':target,'bindings':len(entries),'manifest':a.out,'sha256':hashlib.sha256(content).hexdigest(),'inputs':receipts},sort_keys=True))

def main(argv=None):
    p=argparse.ArgumentParser(prog='portal native compose',description=__doc__)
    p.add_argument('--project',required=True)
    p.add_argument('--manifest',action='append',required=True,help='existing project-relative JSON manifest; repeat explicitly')
    p.add_argument('--out',required=True,help='fresh project-relative JSON output')
    try:compose(p.parse_args(argv));return 0
    except (ValueError,OSError,TypeError,KeyError,PackageContext.PackageError,portal_compiler.Error) as exc:
        print('portal native compose:',exc,file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
