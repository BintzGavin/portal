"""Explicit trusted local C source dependencies for ordinary project builds."""
import portal_layout as layout_names
import hashlib,json,pathlib,subprocess,tempfile,os
from incremental import compiler_identity,dependency_paths,sha_bytes
class NativeError(Exception):pass
def shape(root,raw):
    if raw is None:return None
    if not isinstance(raw,dict) or set(raw)!={'header','sources'}:raise NativeError('native: expected header and sources')
    def path(v,ext):
        if not isinstance(v,str) or pathlib.Path(v).is_absolute() or not v:raise NativeError('native dependency must be relative project path')
        p=(root/v).resolve()
        if not p.is_relative_to(root) or p.suffix!=ext or not p.is_file():raise NativeError('native dependency must be existing project '+ext+' file')
        return p
    if not isinstance(raw['sources'],list) or not raw['sources'] or len(raw['sources'])>64:raise NativeError('native sources: expected 1..64 local .c files')
    sources=[path(v,'.c') for v in raw['sources']]
    if len(set(sources))!=len(sources):raise NativeError('duplicate native source')
    return path(raw['header'],'.h'),sources
def prepare(root,config,cc="gcc"):
    header,sources=config;cache=root/layout_names.cache(root)/'native'
    for p in (root/layout_names.cache(root),cache):
        if p.is_symlink():raise NativeError('native cache path must not be symlink')
    cache.mkdir(parents=True,exist_ok=True)
    opts=['-std=c11','-O2','-ffunction-sections','-fdata-sections','-fno-ident','-Werror=date-time']
    compiled=[];reused=[];objects=[]
    def cmd(args):
        q=subprocess.run(args,cwd=root,capture_output=True,timeout=60)
        if q.returncode:raise NativeError(q.stderr.decode(errors='replace').strip() or 'native C command failed')
        return q.stdout
    try:
        identity=compiler_identity(cc)
        with tempfile.TemporaryDirectory(prefix='native-',dir=cache) as td:
            d=pathlib.Path(td)
            for i,src in enumerate(sources):
                deps=d/f'deps{i}';cmd([cc,*opts,'-M','-MF',str(deps),'-MT','lt_dependency_graph',str(src)])
                paths=[pathlib.Path(p).resolve() for p in dependency_paths(deps.read_text())]
                # Include the declared public header even when a C source does
                # not include it; the generated Portal bridge always uses it.
                paths=sorted(set(paths+[header,src]))
                graph=[(str(p),hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths]
                key=sha_bytes('portal-native-c-v1',identity,json.dumps(opts),json.dumps(graph))
                obj=cache/(key+'.o')
                if obj.is_symlink():raise NativeError('native cache object must not be symlink')
                rel=str(src.relative_to(root))
                if obj.is_file():reused.append(rel)
                else:
                    stage=d/f'unit{i}.o';cmd([cc,*opts,'-c',str(src),'-o',str(stage)]);os.replace(stage,obj);compiled.append(rel)
                objects.append(obj)
            combined=cache/(sha_bytes('portal-native-link-v1',identity,*[p.read_bytes() for p in objects])+'.o')
            if combined.is_symlink():raise NativeError('native cache object must not be symlink')
            if not combined.is_file():
                stage=d/'combined.o';cmd([cc,'-r','-o',str(stage),*[str(p) for p in objects]]);os.replace(stage,combined)
        print('Native C '+json.dumps({'compiled':compiled,'reused':reused},sort_keys=True),flush=True)
        return header,combined
    except (OSError,ValueError,subprocess.SubprocessError) as e:raise NativeError(str(e)) from e
