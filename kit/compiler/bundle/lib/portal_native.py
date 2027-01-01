"""Explicit trusted developer-provided, pinned C object ABI dependencies.
No network, shell commands, automatic C compilation or arbitrary linker flags.
This is an authorization and deterministic staging boundary, not native sandboxing.
"""
import portal_layout as layout_names
import hashlib,json,pathlib,re,stat,os
IDENT=re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')
SCOPE=re.compile(r'pkg:[A-Za-z_][A-Za-z_0-9-]*\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
TYPES={'i64','f64','bool','str'}
SYNC_CALLBACK='fn(i64)->i64'
MAX_HEADER=256*1024
MAX_OBJECT=16*1024*1024
def strict_pairs(items):
    d={}
    for k,v in items:
        if k in d:raise ValueError('duplicate native manifest field '+k)
        d[k]=v
    return d
def digest(b):return hashlib.sha256(b).hexdigest()
def pinned_bytes(root,rel,limit,suffix):
    if not isinstance(rel,str):raise ValueError('native path must be relative string')
    q=pathlib.PurePosixPath(rel)
    if q.is_absolute() or any(p in ('','..','.') for p in q.parts) or q.as_posix()!=rel or q.suffix!=suffix:
        raise ValueError('invalid native path '+rel)
    p=root
    for part in q.parts:
        p=p/part
        if p.is_symlink():raise ValueError('native dependency symlink '+rel)
    if not p.is_file() or not p.resolve().is_relative_to(root):raise ValueError('missing native dependency '+rel)
    with p.open('rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>limit:raise ValueError('native dependency exceeds bound '+rel)
        data=f.read(limit+1)
        after=os.fstat(f.fileno())
        if len(data)>limit or (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('native dependency changed during read '+rel)
    return data
def artifact(root,rec,suffix,limit):
    if not isinstance(rec,dict) or set(rec)!={'path','sha256'} or not isinstance(rec['sha256'],str) or not HEX.fullmatch(rec['sha256']):raise ValueError('invalid native artifact record')
    data=pinned_bytes(root,rec['path'],limit,suffix)
    if digest(data)!=rec['sha256']:raise ValueError('native artifact drift: '+rec['path'])
    return data
class NativeBundle:
    def __init__(self,root,manifest,lock,*,expected=None,shared_limit=32,shared_prepared=False):
        self.root=root.resolve();self.used=set()
        manifest=pathlib.Path(manifest)
        if not manifest.is_absolute():manifest=pathlib.Path.cwd()/manifest
        if not manifest.is_relative_to(self.root):raise ValueError('native manifest must be under project root')
        raw=pinned_bytes(self.root,manifest.relative_to(self.root).as_posix(),MAX_HEADER,'.json')
        if expected is not None and digest(raw)!=expected:raise ValueError('native lock changed during load')
        meta=json.loads(raw,object_pairs_hook=strict_pairs)
        if not isinstance(meta,dict) or set(meta)!={'format','bindings'} or type(meta['format']) is not int or meta['format'] not in (1,2,3,4,5) or not isinstance(meta['bindings'],list) or not (1<=len(meta['bindings'])<=16):
            raise ValueError('invalid native manifest')
        self.entries={};self.symbols=set();self.resources={};self.drop_symbols=set();total=0
        self.shared=None
        if meta['format']==5 and len(meta['bindings'])!=1:raise ValueError('retained callback pilot requires one binding')
        if meta['format']==3:
            from portal_shared import SharedSet
            self.shared=SharedSet(max_items=shared_limit,prepared=shared_prepared)
        for e in meta['bindings']:
            keys={'scope','package_sha256','header','object','symbols'}
            if meta['format'] in (2,3,4,5):keys.add('resources')
            if meta['format']==3:keys.add('shared')
            if not isinstance(e,dict) or set(e)!=keys:raise ValueError('invalid native binding entry')
            scope=e['scope']
            if not isinstance(scope,str) or (scope!='project' and not SCOPE.fullmatch(scope)) or scope in self.entries:raise ValueError('duplicate or invalid native binding scope')
            if scope=='project':
                if e['package_sha256'] is not None:raise ValueError('project native binding has no package SHA')
            else:
                alias=scope[4:];rec=(lock or {}).get('packages',{}).get(alias)
                if rec is None or e['package_sha256']!=rec['sha256']:raise ValueError('native package identity drift: '+scope)
            h=artifact(self.root,e['header'],'.h',MAX_HEADER)
            try:h.decode('utf8')
            except UnicodeDecodeError as exc:raise ValueError('native header requires UTF-8') from exc
            o=artifact(self.root,e['object'],'.o',MAX_OBJECT)
            total+=len(h)+len(o)
            if total>64*1024*1024:raise ValueError('native binding aggregate exceeds bound')
            resources=e.get('resources',{})
            if not isinstance(resources,dict) or len(resources)>16:raise ValueError('invalid opaque resource registry')
            for t,spec in resources.items():
                if not re.fullmatch(r'Native[A-Z][A-Za-z0-9_]*',t) or t in self.resources or not isinstance(spec,dict) or set(spec)!=({'tag','drop','close'} if meta['format']==5 else {'tag','drop'}) or any(not isinstance(v,str) or not IDENT.fullmatch(v) for v in spec.values()):
                    raise ValueError('invalid opaque resource declaration '+t)
                if spec['drop'] in self.symbols or spec['drop'] in self.drop_symbols:
                    raise ValueError('duplicate or directly exposed native destructor')
                self.drop_symbols.add(spec['drop']);self.resources[t]={**spec,'scope':scope}
            allowed=TYPES|set(resources)
            if meta['format']==5 and len(resources)!=1:raise ValueError('retained callback pilot requires one registration resource')
            parameter_types=allowed|({SYNC_CALLBACK} if meta['format'] in (4,5) else set())
            symbols=e['symbols']
            if not isinstance(symbols,dict) or not symbols or len(symbols)>256:raise ValueError('invalid native symbol table')
            for n,s in symbols.items():
                if not IDENT.fullmatch(n) or n in self.symbols or n in self.drop_symbols:raise ValueError('duplicate or invalid native symbol '+n)
                if not isinstance(s,dict) or set(s)!={'parameters','result'} or not isinstance(s['parameters'],list) or len(s['parameters'])>16 or any(not isinstance(t,str) or t not in parameter_types for t in s['parameters']) or not isinstance(s['result'],str) or s['result'] not in {'result<'+t+'>' for t in allowed}:
                    raise ValueError('unsupported native scalar/byte ABI signature '+n)
                if SYNC_CALLBACK in s['parameters']:
                    if meta['format']==5 and (s['parameters']!=[SYNC_CALLBACK] or s['result'][7:-1] not in resources):raise ValueError('retained callback requires exact function constructor returning registration')
                    if meta['format']==4 and (s['parameters'].count(SYNC_CALLBACK)!=1 or any(t not in ('i64',SYNC_CALLBACK) for t in s['parameters']) or s['result']!='result<i64>'):
                        raise ValueError('synchronous callback binding requires one fn(i64)->i64, i64 scalar arguments and result<i64>')
                if s['result'][7:-1] in resources and any(t in resources for t in s['parameters']):
                    raise ValueError('opaque open cannot borrow other native handles')
                self.symbols.add(n)
            for t in resources:
                if not any(s['result']=='result<'+t+'>' for s in symbols.values()):
                    raise ValueError('opaque resource has no pinned constructor '+t)
                if meta['format']==5:
                    constructors=[v for v in symbols.values() if v['result']=='result<'+t+'>']
                    if len(constructors)!=1 or constructors[0]['parameters']!=[SYNC_CALLBACK] or symbols.get(resources[t]['close'])!={'parameters':[t],'result':'result<bool>'}:raise ValueError('retained constructor/close ABI invalid')
            if self.shared is not None:self.shared.add_binding(e['shared'])
            self.entries[scope]=(symbols,h,o)
    def scope(self,path):
        rel=path.resolve().relative_to(self.root)
        if rel.parts[0] in layout_names.VENDORS:
            if len(rel.parts)<3:raise ValueError('invalid vendored native declaration path')
            return 'pkg:'+rel.parts[1]
        return 'project'
    def authorize(self,path,key,signature_types=None):
        scope=self.scope(path);name=key[1];symbols=self.entries.get(scope,({},b'',b''))[0]
        spec=symbols.get(name)
        signature_types=signature_types or {}
        def wire(t):
            if signature_types.get(t)==(('i64',),'i64'):return SYNC_CALLBACK
            return t
        if spec is None or [wire(t) for t in key[2]]!=spec['parameters'] or key[3]!=spec['result']:
            raise ValueError('native declaration not pinned to source scope/signature: '+scope+'::'+name)
        self.used.add((scope,name))
    def finalize(self):
        expected={(scope,n) for scope,(symbols,_,_) in self.entries.items() for n in symbols}
        if self.used!=expected:raise ValueError('native manifest declaration set differs from selected graph: '+str(sorted(expected-self.used)))
    def stage(self,directory):
        self.finalize()
        # Header and object bytes are snapshotted at validation. Link the staged
        # copies, never unverified originals. Headers must be self-contained
        # (installed system includes allowed, no project-relative include pass).
        h=directory/'lt_local_binding.h'
        h.write_bytes(b'\n'.join(self.entries[s][1] for s in sorted(self.entries))+b'\n')
        objects=[]
        for i,s in enumerate(sorted(self.entries)):
            p=directory/('portal-native-'+str(i)+'.o')
            p.write_bytes(self.entries[s][2]);objects.append(str(p))
        return objects+(self.shared.stage(directory) if self.shared is not None else [])

