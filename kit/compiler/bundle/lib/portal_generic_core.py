"""Static generic functions: deterministic finite monomorphization before C lowering.

A template has no generated ABI and is typechecked after substitution. No runtime
boxing, dispatch, casts or type tags. Existing compiler checks run for every
reachable instantiation, including lexical arena and transitive worker effects.
"""
import int_map_codegen
import payload_enums
import box_codegen
import hashlib
from source_locations import carry


def split_template(name):
    if '<' not in name:
        return name, ()
    base, params = name[:-1].split('<', 1)
    return base, tuple(params.split(','))


def specialize(program, native_types, builtins, Error, *, signatures, intern, record_templates, split, app):
    records, functions = program
    templates = {}
    ordinary = []
    names = set(builtins) | {name for name, _ in records}
    reserved = {'main','vec','result','map','vec_new','map_new','map_store','map_add','map_find','map_erase','map_keys','map_length','map_accumulate','ok','err','push','get','try_get','set','length','same_vec','is_ok','value','error','parallel_map','parallel_read_map','parallel_try_map'}
    concrete_records = {name for name, _ in records}
    payload_types={n for n,m in records if any(payload_enums.is_payload(t) for _,t in m)} | payload_enums.record_payload_types(records)
    for function in functions:
        name, params = split_template(function[0])
        if not params:
            ordinary.append(function)
            continue
        if name in names or name in reserved or name in native_types or name.startswith('__g_'):
            raise Error('duplicate/reserved generic function '+name)
        names.add(name)
        if len(params) != len(set(params)) or any(p in native_types or p in concrete_records or p in ('vec','result','map') for p in params):
            raise Error('duplicate or shadowing generic type parameter in '+name)
        templates[name] = (params, function)
    for function in ordinary:
        if function[0] in templates:
            raise Error('generic and ordinary function name conflict '+function[0])
    # Preserve all existing compiler behavior and binary bytes when no generics are used.
    # Calls with explicit type arguments are still rejected rather than accepted as a no-op.
    emitted = []
    instances = {}
    emitted_names = set()
    active = []
    pending = []
    labels = {}
    scalars = {'i8','i16','i32','u8','u16','u32','u64','i64','bool','str'} | ({'f64'} if 'f64' in native_types else set()) | ({'f32'} if 'f32' in native_types else set()) | (concrete_records-payload_types)

    # The box profile still excludes generic records; named functions have
    # no runtime polymorphism, and their concrete types reach the same Box Plan.
    box_profile=box_codegen.active(program)
    box_nominals={n for n in concrete_records if '<' not in n and not n.startswith(('__g_','__pc_'))}
    def typearg(t):
        if box_profile:
            if box_codegen.is_box(t):return box_codegen.inner(t) in box_nominals
            if t in box_nominals:return True
            if t.startswith(('vec<','map<','__g_imap<')) and t.endswith('>'):
                item=t[t.index('<')+1:-1]
                if box_codegen.is_box(item):return box_codegen.inner(item) in box_nominals
                if item in box_nominals:return True
            if t.startswith('result<') and t.endswith('>'):
                item=t[7:-1]
                if box_codegen.is_box(item):return box_codegen.inner(item) in box_nominals
                if item in box_nominals:return True
                if item.startswith(('vec<','map<','__g_imap<')) and item.endswith('>'):return typearg(item)
        if t in payload_types:return False
        if t.startswith('__g_array_'):return typearg(t[len('__g_array_'):])
        if t.startswith('__g_presence_'):return typearg(t[len('__g_presence_'):])
        if t in scalars or t in signatures:
            return True
        if '<' in t:
            base,args=split(t)
            if base in record_templates:return len(args)==len(record_templates[base][0]) and all(typearg(x) for x in args)
        for head in ('vec','result','map','__g_imap'):
            if t.startswith(head+'<') and t.endswith('>'):
                return t[len(head)+1:-1] in scalars
        return False

    def subst(t, env):
        if t.startswith('__g_array_'):return '__g_array_'+subst(t[len('__g_array_'):],env)
        if t.startswith('__g_presence_'):return '__g_presence_'+subst(t[len('__g_presence_'):],env)
        if t in env:
            return env[t]
        if t in signatures:
            args,r=signatures[t]
            return intern([subst(x,env) for x in args],subst(r,env))
        if t.startswith('vec<') and t.endswith('>'):
            return 'vec<'+subst(t[4:-1],env)+'>'
        if t.startswith('map<') and t.endswith('>'):
            return 'map<'+subst(t[4:-1],env)+'>'
        if int_map_codegen.integer(t):return int_map_codegen.typed(subst(int_map_codegen.value(t),env))
        if t.startswith('result<') and t.endswith('>'):
            return 'result<'+subst(t[7:-1],env)+'>'
        if '<' in t:
            base,args=split(t)
            return app(base,[subst(x,env) for x in args])
        return t

    resolved_returns={}
    inference=None
    if templates:
        from generic_inference import ArgumentInference
        inference=ArgumentInference(records,ordinary,builtins,templates,resolved_returns,subst,Error,signatures=signatures,record_templates=record_templates,box_profile=box_profile)

    def instantiate(name, args):
        if name not in templates:
            raise Error('explicit type arguments on non-generic function '+name)
        params, function = templates[name]
        _,p,r,body=function
        if len(params) != len(args):
            raise Error(f'generic {name}: expected {len(params)} type arguments, got {len(args)}')
        for t in args:
            if not typearg(t):
                raise Error(f'generic {name}: unsupported concrete type argument {t}')
        key = (name, tuple(args))
        if key in instances:
            return instances[key]
        if len(instances)>=1024:
            raise Error('generic specialization limit exceeded (1024)')
        # A recursive template with a different specialization can cause unbounded
        # instantiation or ambiguous recursion. Same-type recursion is ordinary recursion.
        if any(other[0]==name and other!=key for other in active):
            raise Error('polymorphic recursion not supported in '+name)
        tag = '__g_'+hashlib.sha256(repr(key).encode()).hexdigest()[:32]
        if tag in emitted_names:
            raise Error('generic specialization symbol collision')
        emitted_names.add(tag)
        instances[key] = tag
        labels[tag] = name+'::<'+','.join(args)+'>'
        env = dict(zip(params,args))
        concrete_params=[(n,subst(t,env)) for n,t in p];concrete_return=subst(r,env)
        resolved_returns[tag]=concrete_return
        active.append(key)
        try:
            concrete = carry(function,(tag,concrete_params,concrete_return,walk_block(body,env,dict(concrete_params))))
        finally:
            active.pop()
        pending.append(concrete)
        return tag

    def expr(e,env,scope):
        if e is None:return None
        k=e[0]
        if k=='pc_lambda':
            _,caps,params,r,sig,body=e
            concrete_params=[(n,subst(t,env)) for n,t in params]
            inner={n:scope[n] for n in caps if n in scope};inner.update(concrete_params)
            return carry(e,(k,caps,concrete_params,subst(r,env),subst(sig,env),walk_block(body,env,inner)))
        if k=='call':
            if e[1] in templates:
                if e[1] in scope:raise Error('shadowed generic function '+e[1]+' requires explicit ::<Type> arguments')
                target=instantiate(e[1],inference.infer(e[1],e[2],scope,env))
                return (k,target,[expr(a,env,scope) for a in e[2]])
            if e[1] in record_templates:raise Error('generic function/record '+e[1]+' requires explicit ::<Type> arguments')
            return (k,e[1],[expr(a,env,scope) for a in e[2]])
        if k=='tcall':
            args=[subst(t,env) for t in e[2]]
            target=app(e[1],args) if e[1] in record_templates else instantiate(e[1],args)
            return ('call',target,[expr(a,env,scope) for a in e[3]])
        if k=='gcall':return (k,e[1],subst(e[2],env),[expr(a,env,scope) for a in e[3]])
        if k=='field':return (k,expr(e[1],env,scope),e[2])
        if k=='try':return (k,expr(e[1],env,scope))
        if k=='un':return (k,e[1],expr(e[2],env,scope))
        if k=='bin':return (k,e[1],expr(e[2],env,scope),expr(e[3],env,scope))
        return e

    def walk_block(ss,env,scope=None):
        scope=dict(scope or {}) if templates else {}
        out=[]
        for s in ss:
            k=s[0]
            if k=='def':
                t=subst(s[3],env)
                out.append((k,s[1],s[2],t,expr(s[4],env,scope)))
                if templates:scope[s[2]]=t
            elif k=='set':out.append((k,s[1],expr(s[2],env,scope)))
            elif k=='set_field':out.append((k,s[1],s[2],expr(s[3],env,scope)))
            elif k=='arena':out.append((k,walk_block(s[1],env,scope)))
            elif k=='if':out.append((k,expr(s[1],env,scope),walk_block(s[2],env,scope),walk_block(s[3],env,scope)))
            elif k=='match':out.append((k,expr(s[1],env,scope),[[subst(en,env),v,walk_block(body,env,inference.arm_scope(scope,subst(en,env),v) if inference else scope)] for en,v,body in s[2]]))
            elif k=='while':out.append((k,expr(s[1],env,scope),walk_block(s[2],env,scope)))
            elif k in ('return','expr','defer'):out.append((k,expr(s[1],env,scope)))
            else:out.append(s)
        return [carry(original,value) for original,value in zip(ss,out)]

    for function in ordinary:
        name,p,r,b=function
        emitted.append(carry(function,(name,p,r,walk_block(b,{},dict(p)))))
    return (records,emitted+pending),labels
