"""Explicit local static native preparation, for trusted graph-v1 projects only."""
import portal_layout as layout_names
import portal_native_prepare as prep
from portal_native import NativeBundle
from portal_local_closure import LocalEmit

class PreparedEmit(LocalEmit):
    prepared=True

def inspect(root,rel,*,allow_shared=True):
    # Keep the ordinary prepare helper's file bounds, origins and path checks.
    path=prep.project_path(root,rel,'.json')
    receipt=prep.verified_receipt(root,path)
    if type(receipt['format']) is not int or receipt['toolchain']['target']!='x86_64-linux-gnu':
        raise ValueError('graph native preparation requires x86_64-linux-gnu')
    source=prep.project_path(root,receipt['project_spec'],'.json')
    spec=prep.json_file(source)
    lock=receipt['native_lock']
    if lock['path']!=receipt['destination']+'/native-lock.json':
        raise ValueError('native receipt names a different lock location')
    manifest=prep.project_path(root,lock['path'],'.json')
    meta=prep.json_file(manifest)
    if type(meta['format']) is not int or meta['format'] not in (1,2,3):
        raise ValueError('graph native requires a prepared format 1, 2 or 3')
    if not allow_shared and meta['format']==3:raise ValueError('prepared shared cannot retain an executable')
    linkage=spec.get('linkage','static')
    if linkage not in ('static','shared') or (meta['format']==3)!=(linkage=='shared'):
        raise ValueError('native preparation linkage mismatch')
    inputs=receipt['inputs']
    if len(inputs)!=7 or inputs[0]!=prep.snap(root,source) or any(x['scope']!='system' for x in inputs[1:]):
        raise ValueError('incomplete preparation inputs')
    n=len(receipt['bindings'])
    if not n or n!=len(meta['bindings']) or n!=len(spec['bindings']):
        raise ValueError('inconsistent prepared binding count')
    for src,record,binding in zip(spec['bindings'],receipt['bindings'],meta['bindings']):
        if (src['scope']!=record['scope'] or src['scope']!=binding['scope']
            or any(src[k]!=binding[k] for k in ('symbols','package_sha256'))
            or src.get('resources',{})!=binding.get('resources',{})
            or any(record[k]!=binding[k] for k in ('header','object'))):
            raise ValueError('native scope, symbols or artifacts differ from preparation')
        files=record['input_files']
        project={x['path']:x['sha256'] for x in files if x['scope']=='project'}
        system={x['path'] for x in files if x['scope']=='system'}
        if linkage=='shared':
            if (not src['pkg_config'] or src.get('static_libraries') or record['static_archives']!=[]
                or record['shared']!=binding['shared']
                or not {x['path'] for x in binding['shared']}<=system
                or not {'/usr/bin/readelf','/usr/sbin/ldconfig'}<=system):
                raise ValueError('missing or inconsistent shared native input pin')
        required={src['source'],src['header'],*src['objects']}
        if src['scope']!='project':required.add(layout_names.lock(root))
        if (not required<=project.keys() or project[src['header']]!=binding['header']['sha256']
            or not set(record['static_archives'])<=system):
            raise ValueError('missing native input pin')
    return manifest,lock['sha256'],prep.sha(prep.json_bytes(receipt))

class Prepared(NativeBundle):
    prepared=True
    def __init__(self,root,rel,lock):
        self.rel=rel
        try:
            self.original=inspect(prep.root_path(root),rel)
            manifest,digest,_=self.original
            super().__init__(root,manifest,lock,expected=digest,shared_limit=64,shared_prepared=True)
        except (TypeError,KeyError,IndexError,AttributeError,RecursionError) as exc:
            raise ValueError('malformed native preparation receipt') from exc
    def recheck(self):
        try:
            if inspect(self.root,self.rel)!=self.original:
                raise ValueError('native preparation changed during build')
            if self.shared is not None:self.shared.recheck()
        except (TypeError,KeyError,IndexError,AttributeError,RecursionError) as exc:
            raise ValueError('malformed native preparation receipt') from exc
    def target(self,target):
        if target.triple not in ('x86_64-linux-gnu','x86_64-pc-linux-gnu','x86_64-unknown-linux-gnu'):
            raise ValueError('prepared native target mismatch: '+target.triple)

def export_wrapper(name,text):
    # Promote only the definition emitted by the scalar or opaque ABI renderer.
    # The caller header contains the same prototype without native C includes.
    prefix='static bool lt_ffi_local_'+name+'('
    checks,sep,body=text.rpartition('\n')
    if not sep or not body.startswith(prefix) or '){' not in body:
        raise ValueError('unknown prepared C wrapper')
    definition=body.removeprefix('static ')
    return definition.split('{',1)[0]+';',checks+'\n'+definition
