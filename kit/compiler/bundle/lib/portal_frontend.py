"""Typed Portal extension frontend: parser, record materialization and callable lowering."""
import int_map_codegen
import payload_enums
import portal_layout as layout_names
import hashlib,collections,pathlib
from contextlib import contextmanager
import portal_core as portal_compiler
import source_locations as hints
import presence
import frozen_arrays as arrays
from portal_generic_core import specialize as specialize_generic
from portal_types import split_type_app,type_app
import portal_packages
from source_locations import carry, Located, diagnostic_label

from portal_types import P,SCALARS,intern_signature
import fixed_widths as fw
from portal_callable_widths import CALLABLE_SCALARS
import box_codegen
from portal_records import materialize_records

def specialize_callables(program,signatures,foreign=None):
    recs0,fs0=program
    record_templates={}
    for n,m in recs0:
        base,params=portal_compiler.split_template(n)
        if params:
            if base in record_templates or len(params)!=len(set(params)):raise portal_compiler.Error('duplicate generic record '+base)
            if any(p in portal_compiler.TYPES or p in ('vec','map','result') or p in {portal_compiler.split_template(rn)[0] for rn,_ in recs0} for p in params):raise portal_compiler.Error('generic record type parameter shadows builtin '+base)
            record_templates[base]=(params,m)
    if any(portal_compiler.split_template(f[0])[0] in record_templates for f in fs0):raise portal_compiler.Error('generic record/function name conflict')
    (recs,fs),labels=specialize_generic(program,portal_compiler.TYPES,{**portal_compiler.BUILTINS,**{n:(portal_compiler.ffi_local.signature(key) if key[0]=="local" else portal_compiler.FOREIGN_ABI[key]) for n,key in (foreign or {}).items()}},portal_compiler.Error,
        signatures=signatures,intern=lambda args,r:intern_signature(signatures,args,r),
        record_templates=record_templates,split=split_type_app,app=type_app)
    if record_templates:
        recs,fs=materialize_records(recs,fs,record_templates,signatures)
    # Abstract templates are removed. Retain only signatures actually present
    # in concrete emitted ASTs, plus recursively referenced signatures.
    active={}
    def keep(t):
        if t in signatures and t not in active:
            active[t]=signatures[t]
            args,r=active[t]
            for x in (*args,r):keep(x)
        elif isinstance(t,str) and '<' in t and t.endswith('>'):
            keep(t[t.index('<')+1:-1])
    def walk(x):
        if isinstance(x,str):keep(x)
        elif isinstance(x,(tuple,list)):
            for item in x:walk(item)
    walk((recs,fs))
    for key in (foreign or {}).values():
        if key[0]=='local':
            for t in key[2]:keep(t)
    recs=presence.materialize(recs,fs,portal_compiler.Error,active)
    return (recs,fs),active,labels

class CallableParser(portal_compiler.Parser):
    def __init__(self,source,filename=None,signature_registry=None):
        super().__init__(source,filename)
        self.signatures=signature_registry if signature_registry is not None else {}
        if any(t.kind=='id' and t.value.startswith(P) for t in self.t):
            raise portal_compiler.Error('reserved callable-generated identifier')
    def program(self):
        result=super().program()
        uses,_,_=result
        if not getattr(self,'package_scan',False):
            for key in self.foreign.values():
                if key[0]!='local':continue
                bundle=getattr(self,'native_bundle',None)
                if bundle is None:raise portal_compiler.Error(f'{self.filename}: callable mode excludes local C bindings; approved curated bindings supported')
                try:bundle.authorize(self.filename,key,self.signatures)
                except ValueError as exc:raise portal_compiler.Error(f'{self.filename}: {exc}') from exc
        if not getattr(self,'package_scan',False) and any(not isinstance(u,tuple) for u in uses):raise portal_compiler.Error(f'{self.filename}: callable projects require explicit module aliases')
        return result
    def ident(self):
        if self.at('lambda'):raise portal_compiler.Error('lambda is a reserved keyword')
        return super().ident()
    def signature(self,args,r):
        return intern_signature(self.signatures,args,r)
    def ty(self):
        start=self.i
        t=self.presence_payload()
        layers=0
        while self.at('?') or self.at('['):
            layers+=1
            if layers>64:raise portal_compiler.Error('too many type suffixes (limit 64)')
            if self.at('?'):
                self.take('?')
                if presence.optional(t):raise portal_compiler.Error('directly nested optional values are unsupported')
                t=presence.wrap(t)
            else:
                self.take('[');self.take(']');t=arrays.wrap(t)
        return hints.authored_type(t,self,start)
    def presence_payload(self):
        if self.at('fn'):
            self.take('fn');self.take('(');args=[]
            if not self.at(')'):
                while True:
                    args.append(self.ty())
                    if not self.at(','):break
                    self.take(',')
            self.take(')');self.take('->')
            return self.signature(args,self.ty())
        t=self.ident()
        if self.at('::'):self.take();t+='::'+self.ident()
        if self.at('<'):
            self.take('<');args=[]
            while True:
                args.append(self.ty())
                if not self.at(','):break
                self.take(',')
            if self.at('>='):
                tok=self.tok();self.t[self.i]=portal_compiler.Token('op','=',tok.line,tok.column)
            else:self.take('>')
            if t=='map' and len(args)==2:return int_map_codegen.parse(args[0],args[1],portal_compiler.Error)
            if t in ('vec','map','result') and len(args)!=1:raise portal_compiler.Error('collection type requires one argument')
            return type_app(t,args)
        if t in ('vec','map','result'):raise portal_compiler.Error('collection type requires type argument')
        return t
    def expr(self,minprec=0):
        if not self.at('lambda'):return super().expr(minprec)
        origin=self.take('lambda');self.take('(');caps=[]
        if not self.at(')'):
            while True:
                caps.append(self.ident())
                if not self.at(','):break
                self.take(',')
        self.take(')');self.take('(');params=[]
        if not self.at(')'):
            while True:
                n=self.ident();self.take(':');params.append((n,self.ty()))
                if not self.at(','):break
                self.take(',')
        self.take(')');self.take('->');r=self.ty()
        sig=self.signature([t for _,t in params],r)
        return Located(('pc_lambda',caps,params,r,sig,self.block()),self.filename,origin.line,origin.column)

class Lower:
    def __init__(self,parser,program):
        uses,self.user_records,self.fs=program
        if uses or parser.foreign or parser.exports:
            raise portal_compiler.Error('prototype supports one private module, no import/extern/pub')
        if any('<' in f[0] for f in self.fs):
            raise portal_compiler.Error('prototype excludes generic function declarations')
        self.parser=parser
        self.sig=parser.signatures
        self.functions={n:(p,r) for n,p,r,b in self.fs}
        self.aggregate_fields={n:m for n,m in self.user_records if not portal_compiler.enum_decl(m)}
        self.payload_enums={n:dict(m) for n,m in self.user_records if any(payload_enums.is_payload(t) for _,t in m)}
        self.enum_variants={n:tuple(v for v,_ in m) for n,m in self.user_records if portal_compiler.enum_decl(m) and n not in self.payload_enums}
        self.groups=collections.defaultdict(list)
        self.generated=[]
        self.named={}
        self.next_id=0
        self.origins={}
        self.fn_origins={f[0]:f for f in self.fs}
    def is_data(self,t,stack=()):
        if t in CALLABLE_SCALARS or t in self.enum_variants or t in self.sig or t=="frozen_i64":return True
        if t in stack:return False
        return t in self.aggregate_fields and all(self.is_data(x,stack+(t,)) for _,x in self.aggregate_fields[t])
    def is_callable_value(self,t):
        if self.is_data(t):return True
        return t.startswith('result<') and t.endswith('>') and self.is_data(t[7:-1])
    def capture_slots(self,t):
        if t in self.sig:return 2
        if t in CALLABLE_SCALARS or t in self.enum_variants or t in ('vec<i64>','frozen_i64'):return 1
        return sum(self.capture_slots(x) for _,x in self.aggregate_fields[t])
    def variant(self,sig,caps,target,origin):
        n=self.next_id;self.next_id+=1
        v=(n,caps,target)
        self.groups[sig].append(v)
        self.origins[n]=origin
        return P+'make_'+str(n)
    def named_ref(self,n):
        if n=='main':raise portal_compiler.Error('main cannot be a callable value')
        if n not in self.named:
            p,r=self.functions[n]
            s=self.parser.signature([t for _,t in p],r)
            self.named[n]=self.variant(s,[],n,self.fn_origins[n])
        return ('call',self.named[n],[])
    def expr(self,e,env,blocked):
        if e is None:return None
        k=e[0]
        if k=='pc_lambda':
            _,captures,params,r,sig,body=e
            pending=list(body)
            while pending:
                node=pending.pop()
                if isinstance(node,(tuple,list)):
                    if isinstance(node,tuple) and node and node[0]=='defer':
                        raise portal_compiler.Error('defer unavailable in lambda body')
                    pending.extend(node)
            pnames=[n for n,_ in params]
            if len(set(captures))!=len(captures) or len(set(pnames))!=len(pnames) or set(captures)&set(pnames):
                raise portal_compiler.Error('duplicate/shadowed lambda capture or parameter')
            caps=[]
            for n in captures:
                if n not in env:raise portal_compiler.Error('unknown lambda capture '+n)
                t,mutable=env[n]
                if mutable:raise portal_compiler.Error('mutable capture forbidden: use an immutable value snapshot '+n)
                if self.native_bound and fw.has_width(t,{n:dict(fields) for n,fields in self.aggregate_fields.items()}):raise portal_compiler.Error('prototype excludes fixed-width callable captures')
                if not self.is_data(t) and t!='vec<i64>':raise portal_compiler.Error('owned/reference capture forbidden '+n+': '+t)
                caps.append((n,t))
            helper=P+'body_'+str(self.next_id)
            construct=self.variant(sig,caps,helper,e)
            scope={n:(t,False) for n,t in caps+params}
            forbidden=(set(env)|set(blocked))-set(scope)
            b=self.block(body,scope,forbidden)
            self.generated.append(carry(e,(helper,caps+params,r,b)))
            return ('call',construct,[('name',n) for n,_ in caps])
        if k=='name':
            n=e[1]
            if n in env:return e
            if n in blocked:raise portal_compiler.Error('uncaptured local '+n)
            if n in self.functions:return self.named_ref(n)
            return e
        if k=='call':
            n=e[1]
            if n not in env and n in blocked:raise portal_compiler.Error('uncaptured local '+n)
            # These existing builtins take syntactic named callbacks, not first-class values.
            if n=='parallel_map':
                a=e[2]
                if n in env or len(a)!=3 or a[1][0]!='name' or a[1][1] in env or a[1][1] in blocked or a[1][1] not in self.functions or a[1][1]=='main':
                    raise portal_compiler.Error('typed parallel_map requires a top-level named worker, not a captured/local callable')
                return carry(e,(k,n,[self.expr(a[0],env,blocked),a[1],self.expr(a[2],env,blocked)]))
            # The ordinary core owns all existing named callback arity, type,
            # ownership and worker-effect validation. Preserve the syntactic
            # callback name, never manufacture a first-class callable value.
            if n in ('map_accumulate','parallel_read_map','parallel_try_map'):
                a=e[2]
                count,index=(5,4) if n=='map_accumulate' else ((5,1) if n=='parallel_try_map' else (3,1))
                if n=='parallel_try_map' and len(a)==6:count=6
                if n in env or len(a)!=count or a[index][0]!='name' or a[index][1] in env or a[index][1] in blocked or a[index][1] not in self.functions or a[index][1]=='main':
                    raise portal_compiler.Error('typed '+n+' requires a top-level named callback, not a captured/local callable')
                params,result=self.functions[a[index][1]]
                def extension_type(t,seen=()):
                    # Internal callable environment records and frozen snapshots
                    # are not ordinary named-worker values. Do not broaden
                    # callback payloads merely because lowering makes them records.
                    if t in self.sig or t.startswith(P) or t=='frozen_i64':return True
                    if t in seen:return False
                    if t in self.aggregate_fields:
                        return any(extension_type(v,seen+(t,)) for _,v in self.aggregate_fields[t])
                    _,args=split_type_app(t)
                    return any(extension_type(v,seen+(t,)) for v in args)
                if any(extension_type(t) for t in [*(t for _,t in params),result]):
                    raise portal_compiler.Error('typed '+n+' callback requires ordinary data types, not callable or frozen payloads')
                return carry(e,(k,n,[x if i==index else self.expr(x,env,blocked) for i,x in enumerate(a)]))
            args=[self.expr(a,env,blocked) for a in e[2]]
            if n in env:
                typ,_=env[n]
                if typ not in self.sig:raise portal_compiler.Error('non-callable local '+n)
                return ('call',typ+'_call',[('name',n)]+args)
            return (k,n,args)
        if k in ('gcall','tcall'):return (k,e[1],e[2],[self.expr(a,env,blocked) for a in e[3]])
        if k=='bin':return (k,e[1],self.expr(e[2],env,blocked),self.expr(e[3],env,blocked))
        if k=='un':return (k,e[1],self.expr(e[2],env,blocked))
        if k=='field':return (k,self.expr(e[1],env,blocked),e[2])
        if k=='try':return (k,self.expr(e[1],env,blocked))
        return e
    def block(self,ss,env,blocked):
        env=env.copy();out=[]
        for s in ss:
            try:
                k=s[0]
                if k=='def':
                    _,mut,n,t,e=s
                    q=(k,mut,n,t,self.expr(e,env,blocked))
                    env[n]=(t,mut=='var')
                elif k=='defer':
                    target=s[1][1]
                    if target in env or target in blocked or target not in self.functions:
                        raise portal_compiler.Error('defer requires a named Portal void function')
                    q=(k,self.expr(s[1],env,blocked))
                elif k in ('expr','return'):q=(k,self.expr(s[1],env,blocked))
                elif k=='set':
                    if s[1] not in env and s[1] in blocked:raise portal_compiler.Error('uncaptured assignment '+s[1])
                    q=(k,s[1],self.expr(s[2],env,blocked))
                elif k=='set_field':
                    if s[1] not in env and s[1] in blocked:raise portal_compiler.Error('uncaptured assignment '+s[1])
                    q=(k,s[1],s[2],self.expr(s[3],env,blocked))
                elif k=='if':q=(k,self.expr(s[1],env,blocked),self.block(s[2],env,blocked),self.block(s[3],env,blocked))
                elif k=='while':q=(k,self.expr(s[1],env,blocked),self.block(s[2],env,blocked))
                elif k=='arena':q=(k,self.block(s[1],env,blocked))
                elif k=='match':q=(k,self.expr(s[1],env,blocked),[[a,b,self.block(c,payload_enums.arm_env(self.payload_enums,a,b,env),blocked)] for a,b,c in s[2]])
                else:q=s
            except portal_compiler.Error as exc:
                where=diagnostic_label(s)
                if where and not getattr(exc,'located',False):
                    error=portal_compiler.Error(f'{where}: {exc}');error.located=True;error.assist_anchor=s;raise error from exc
                raise
            out.append(carry(s,q))
        return out
    def lower(self, retained=False, native_bound=False):
        self.native_bound=native_bound or retained
        user=[]
        for f in self.fs:
            n,p,r,b=f
            user.append(carry(f,(n,p,r,self.block(b,{k:(t,False) for k,t in p},set()))))
        if box_codegen.active((self.user_records,self.fs)) and (self.sig or self.groups):raise portal_compiler.Error('typed box profile excludes first-class callable values')
        if native_bound:
            def contains_enum(t,seen=()):
                if t in self.enum_variants:return True
                if t in seen:return False
                seen=seen+(t,)
                if t in self.sig:
                    args,r=self.sig[t]
                    return any(contains_enum(x,seen) for x in [*args,r])
                if t in self.aggregate_fields:return any(contains_enum(x,seen) for _,x in self.aggregate_fields[t])
                _,args=split_type_app(t)
                return any(contains_enum(x,seen) for x in args)
            if any(contains_enum(t) for args,r in self.sig.values() for t in [*args,r]) or any(
                    contains_enum(t) for variants in self.groups.values() for _,caps,_ in variants for _,t in caps):
                raise portal_compiler.Error('enum callable ABI is local Portal only; native binding boundary unavailable')
        if retained:
            # Pilot9 distinguishes frozen vectors as PC_V; raw vector snapshots use PC_E.
            # Until a separately qualified retained vector representation exists,
            # reject every specialized vector capture, including other callable groups
            # which may become reachable through a nested retained closure.
            def supported(t):
                if t in SCALARS or t in self.sig:return True
                return t in self.aggregate_fields and all(supported(v) for _,v in self.aggregate_fields[t])
            for variants in self.groups.values():
                for _,caps,_ in variants:
                    for _,t in caps:
                        if not supported(t):raise portal_compiler.Error('retained callback unsupported capture payload: '+t)
        # Region-owned typed environment nodes with monotonic promotion.
        # First-class callables accept/return statically checked plain aggregate values,
        # including records, nested callables, and typed results. Captures can be
        # immutable plain records; flatten their typed fields into the DAG environment.
        # Experimental internal-only explicit mutable primitive vector arguments.
        # The ordinary core already checks argument aliases and regions; do not
        # relax capture or return types and never enable with local ABI bindings.
        borrowed_vectors={'vec<i64>','vec<f64>','vec<bool>','vec<str>'}
        # Vector results use the core's same-thread region return path.
        # Admit only plain element trees, never raw vector returns or captures.
        def plain_item(t,seen=()):
            if t in SCALARS:return True
            return t not in seen and t in self.aggregate_fields and all(
                plain_item(ft,seen+(t,)) for _,ft in self.aggregate_fields[t])
        def boundary(t):
            if self.is_callable_value(t):return True
            if t.startswith('result<vec<') and t.endswith('>>'):
                if fw.has_width(t,{n:dict(fields) for n,fields in self.aggregate_fields.items()}):raise portal_compiler.Error('prototype excludes fixed-width callable vector results')
                if native_bound:raise portal_compiler.Error('vector result callbacks unavailable with native bindings')
                if not plain_item(t[11:-2]):
                    raise portal_compiler.Error('vector result callback requires plain scalar/string or record elements')
                return True
            return False
        for s,(args,r) in self.sig.items():
            if self.native_bound and any(fw.has_width(t,{n:dict(fields) for n,fields in self.aggregate_fields.items()}) for t in [*args,r]):raise portal_compiler.Error("prototype excludes fixed-width callable signatures")
            if native_bound and any(t in borrowed_vectors for t in args):
                raise portal_compiler.Error('mutable callable vector arguments unavailable with native binding manifest')
            if not boundary(r) or any(not boundary(t) and t not in borrowed_vectors for t in args):
                raise portal_compiler.Error('concrete callable signature requires plain scalar/record/callable/result values: '+str((args,r)))
        records=[];helpers=[]
        nm=lambda x:('name',x)
        num=lambda x:('num',str(x))
        fld=lambda x,f:('field',nm(x),P+f)
        call=lambda n,*a:('call',n,list(a))
        enum_codecs={}
        def enum_codec(t):
            if t in enum_codecs:return enum_codecs[t]
            stamp=hashlib.sha256(t.encode()).hexdigest()
            pack=P+'enum_pack_'+stamp
            unpack=P+'enum_unpack_'+stamp
            enum_codecs[t]=(pack,unpack)
            variants=self.enum_variants[t]
            helpers.append(carry(self.fs[0],(pack,[('value',t)],'i64',[
                ('match',nm('value'),[[t,v,[('return',num(i))]] for i,v in enumerate(variants)])])))
            body=[('if',('bin','==',nm('ordinal'),num(i)),[('return',nm(t+'::'+v))],[])
                  for i,v in enumerate(variants)]
            body.extend([('expr',call('fail',('str','invalid captured enum ordinal'))),
                         ('return',nm(t+'::'+variants[0]))])
            helpers.append(carry(self.fs[0],(unpack,[('ordinal','i64')],t,body)))
            return pack,unpack
        def encode(t,e,buf):
            if t in self.sig:
                return [('expr',call(P+'put_i64',nm(buf),('field',e,P+'tag'))),
                        ('expr',call(P+'put_env',nm(buf),('field',e,P+'env')))]
            if t in self.enum_variants:return [('expr',call(P+'put_i64',nm(buf),call(enum_codec(t)[0],e)))]
            if t in CALLABLE_SCALARS or t=='frozen_i64':return [('expr',call(P+'put_'+t,nm(buf),e))]
            if t=='vec<i64>':return [('expr',call(P+'put_env',nm(buf),call(P+'snapshot_vec_i64',e)))]
            return [stmt for field,ft in self.aggregate_fields[t] for stmt in encode(ft,('field',e,field),buf)]
        def decode(t,fp,i):
            if t in self.sig:
                return call(t,call(P+'get_i64',fld(fp,'env'),num(i)),
                              call(P+'get_env',fld(fp,'env'),num(i+1))),i+2
            if t in self.enum_variants:return call(enum_codec(t)[1],call(P+'get_i64',fld(fp,'env'),num(i))),i+1
            if t in CALLABLE_SCALARS or t=='frozen_i64':return call(P+'get_'+t,fld(fp,'env'),num(i)),i+1
            if t=='vec<i64>':return call(P+'restore_vec_i64',call(P+'get_env',fld(fp,'env'),num(i))),i+1
            fields=[]
            for _,ft in self.aggregate_fields[t]:
                v,i=decode(ft,fp,i);fields.append(v)
            return call(t,*fields),i
        def zero(t):
            scalars={'i64':('num','0'),'f64':('float','0.0'),'bool':('bool','false'),'str':('str','')}
            if t in scalars:return scalars[t]
            if t in fw.WIDTHS:return call('__g_width_literal_'+t,('str','0'))
            if t=='f32':return call('__g_f32_literal',('str','0'))
            if t in self.enum_variants:return nm(t+'::'+self.enum_variants[t][0])
            if t=='frozen_i64':return call('frozen_i64_empty')
            if t in self.sig:return call(t,num(0),call(P+'empty'))
            if t.startswith('result<'):return ('gcall','err',t[7:-1],[('str','invalid callable tag')])
            return call(t,*[zero(ft) for _,ft in self.aggregate_fields[t]])
        for s in self.sig:
            args,r=self.sig[s]
            records.append((s,[(P+'tag','i64'),(P+'env',P+'env')]))
            p=[(P+'arg_'+str(i),t) for i,t in enumerate(args)]
            fp=P+'value';buf=P+'buf';branches=[]
            for tag,(n,caps,target) in enumerate(self.groups[s],1):
                body=[];decoded=[];i=0
                if caps:body.append(('def','let',buf,P+'env',call(P+'new',num(sum(self.capture_slots(t) for _,t in caps)))))
                for name,t in caps:
                    body.extend(encode(t,nm(name),buf))
                    arg,i=decode(t,fp,i);decoded.append(arg)
                body.append(('return',call(s,num(tag),nm(buf) if caps else call(P+'empty'))))
                helpers.append(carry(self.origins[n],(P+'make_'+str(n),caps,s,body)))
                branch=[('return',call(target,*decoded,*[nm(x) for x,_ in p]))]
                if any(t=='vec<i64>' for _,t in caps):branch=[('arena',branch)]
                branches.append(('if',('bin','==',fld(fp,'tag'),num(tag)),branch,[]))
            branches.extend([('expr',call('fail',('str','invalid callable tag'))),('return',zero(r))])
            origin=self.origins[self.groups[s][0][0]] if self.groups[s] else self.fs[0]
            helpers.append(carry(origin,(s+'_call',[(fp,s)]+p,r,branches)))
        if any(t=='vec<i64>' for variants in self.groups.values() for _,caps,_ in variants for _,t in caps):
            # The environment stores a region-owned immutable child DAG node, never a vector pointer.
            # Restore a fresh vector in each invocation's lexical arena; ordinary return promotion
            # handles nested callable/string results without leaking the restored vector.
            source = '''fn __pc_snapshot_vec_i64(v:vec<i64>)->__pc_env{
                let n:i64=length(v);
                let snap:__pc_env=__pc_new(n);
                var i:i64=0;
                while i<n{__pc_put_i64(snap,get(v,i));i=i+1;}
                return snap;
            }
            fn __pc_restore_vec_i64(snap:__pc_env)->vec<i64>{
                let n:i64=__pc_len_env(snap);
                let v:vec<i64>=vec_new<i64>();
                var i:i64=0;
                while i<n{push(v,__pc_get_i64(snap,i));i=i+1;}
                return v;
            }'''
            # Generated names are forbidden in user syntax; use the internal parser.
            parser=portal_compiler.Parser(source)
            _,_,generated=parser.program()
            helpers.extend(carry(self.fs[0],f) for f in generated)
        return records+self.user_records,user+self.generated+helpers

class PackageContext:
    PackageError=portal_packages.PackageError
    def parse(self,text,rel):
        try:
            parser=CallableParser(text,pathlib.Path(rel),{});parser.package_scan=True
            return parser.program()[0]
        except portal_compiler.Error as exc:raise ValueError(str(exc)) from exc
    def verify(self,root):
        return portal_packages.verify(root,self.parse)
    def verify_imports(self,root,lock,entries):
        return portal_packages.verify_imports(root,lock,entries,self.parse)
    def named_import(self,root,importer,spec,lock=None):
        return portal_packages.named_import(root,importer,spec,lock,self.parse)
    def change(self,root,path,alias=None,update=False):
        return portal_packages.change(root,path,alias,update,self.parse)


class CompilationPackageContext(PackageContext):
    """One invocation, successful exact-source imports only; verify always re-reads and hashes."""
    def __init__(self):
        self.parsed={}
        self.characters=0
    def parse(self,text,rel):
        if text in self.parsed:return list(self.parsed[text])
        imports=super().parse(text,rel)
        if len(self.parsed)<128 and len(text)<=1048576-self.characters:
            self.parsed[text]=tuple(imports)
            self.characters+=len(text)
        return imports

def lower_callable_source(source,path):
    return lower_callable_project(path,path.parent,lambda _:source)

def lower_callable_project(path,root,read_source=None,foreign=None,package_context=None,native_bundle=None):
    path=path.resolve();root=root.resolve()
    if not path.is_relative_to(root):raise portal_compiler.Error('entry must be inside source root')
    reader=read_source or (lambda p:p.read_text(encoding='utf8'))
    signatures={}
    def factory(source,p):
        parser=CallableParser(source,p,signatures);parser.native_bundle=native_bundle;return parser
    foreign=foreign if foreign is not None else {}
    api=package_context or PackageContext()
    try:
        lock=api.verify(root) if (root/layout_names.lock(root)).exists() or (root/layout_names.vendor(root)).exists() else None
        if lock is not None:api.verify_imports(root,lock,[path])
    except api.PackageError as exc:raise portal_compiler.Error(str(exc)) from exc
    recs,fs=portal_compiler.load_project(path,root,foreign,read_source=reader,parser_factory=factory,
        portal_signatures=signatures,portal_intern=lambda args,r:intern_signature(signatures,args,r),
        package_api=api,package_lock=lock)
    if native_bundle is not None:native_bundle.finalize()
    box_codegen.precheck((recs,fs),portal_compiler.Error,signatures=signatures,native=bool(native_bundle is not None or foreign))
    (recs,fs),active,labels=specialize_callables((recs,fs),signatures,foreign)
    if native_bundle is not None and native_bundle.resources:
        from portal_opaque import validate
        validate((recs,fs),foreign,native_bundle.resources,active,portal_compiler.Error)
    p=CallableParser('',path,active)
    return Lower(p,([],recs,fs)).lower(retained=bool(native_bundle is not None and any('close' in x for x in native_bundle.resources.values())),native_bound=bool(native_bundle is not None or foreign))

@contextmanager
def compiler_session(native_bundle=None):
    """Scope extension builtins to one compilation. Canonical globals are retained
    for historical emitter compatibility, so do not run concurrent builds in one process."""
    original_types=portal_compiler.TYPES.copy();original_builtins=portal_compiler.BUILTINS.copy()
    report=portal_compiler.effect_report
    old_class=report.CLASS.copy();old_plain=report.PLAIN.copy()
    try:
        if native_bundle is not None and native_bundle.resources:
            from portal_opaque import ctype
            for t in native_bundle.resources:
                if t in portal_compiler.TYPES:raise portal_compiler.Error('opaque type collides with language type '+t)
                portal_compiler.TYPES[t]=ctype(t)
        portal_compiler.TYPES[P+'env']='PCNode *'
        portal_compiler.TYPES['frozen_i64']='PCFrozenI64 *'
        portal_compiler.BUILTINS.update({'freeze_i64':(['vec<i64>'],'frozen_i64'),
               'frozen_i64_empty':([],'frozen_i64'),
               'frozen_i64_get':(['frozen_i64','i64'],'i64'),
               'frozen_i64_length':(['frozen_i64'],'i64')})
        report.CLASS['freeze_i64']='mutable_collection'
        report.PLAIN.update(('frozen_i64_empty','frozen_i64_get','frozen_i64_length'))
        portal_compiler.BUILTINS[P+'new']=(['i64'],P+'env')
        portal_compiler.BUILTINS[P+'empty']=([],P+'env')
        portal_compiler.BUILTINS[P+'len_env']=([P+'env'],'i64')
        report.PLAIN.add(P+'len_env')
        report.CLASS[P+'new']='mutable_collection'
        report.PLAIN.add(P+'empty')
        for t in CALLABLE_SCALARS|{P+'env','frozen_i64'}:
            key=t if t in CALLABLE_SCALARS or t=='frozen_i64' else 'env'
            put=P+'put_'+key;get=P+'get_'+key
            portal_compiler.BUILTINS[put]=([P+'env',t],'void')
            portal_compiler.BUILTINS[get]=([P+'env','i64'],t)
            report.CLASS[put]='mutable_collection';report.PLAIN.add(get)
        yield
    finally:
        portal_compiler.TYPES.clear();portal_compiler.TYPES.update(original_types)
        portal_compiler.BUILTINS.clear();portal_compiler.BUILTINS.update(original_builtins)
        report.CLASS.clear();report.CLASS.update(old_class)
        report.PLAIN.clear();report.PLAIN.update(old_plain)

def emit_callable_source(source,path):
    return emit_callable_project(path,path.parent,lambda _:source)

def emit_callable_project(path,root,read_source=None):
    with compiler_session():
        foreign={}
        program=lower_callable_project(path,root,read_source,foreign)
        return portal_compiler.Emit(program,foreign).compile()
