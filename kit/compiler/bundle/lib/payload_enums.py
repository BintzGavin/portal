"""Local nominal tagged sums. Unit enums retain their existing integer ABI."""
PREFIX='__m_enum_payload:'
SCALARS={'u8','u16','u32','u64','i8','i16','i32','i64','f32','f64','bool','str'}
def mark(t):return PREFIX+t
def is_payload(t):return t.startswith(PREFIX)
def unmark(t):return t[len(PREFIX):]
def variant(v):return v[0] if isinstance(v,list) else v
def bindings(v):return {v[1]} if isinstance(v,list) else set()
def arm_env(decls,en,v,env):
    if not isinstance(v,list):return env
    t=decls.get(en,{}).get(v[0],'')
    if not is_payload(t):return env
    return {**env,v[1]:(unmark(t),False)}
def validate(em,Error):
    def plain(t,seen=()):
        if t in SCALARS:return True
        if t in em.enums:return t not in em.payload_enums
        if t in seen or t not in em.records or t in em.native_records or t.startswith(('__g_','__pc_')):return False
        return all(plain(x,seen+(t,)) for x in em.records[t].values())
    for n,m in em.payload_enums.items():
        for t in m.values():
            if t is not None and not plain(t):raise Error('payload enum requires scalar/string or plain nominal record: '+t)
def contains(t,decls):
    if t in decls:return True
    if t.startswith('__g_presence_'):return contains(t[len('__g_presence_'):],decls)
    if t.startswith('__g_array_'):return contains(t[len('__g_array_'):],decls)
    if '<' in t and t.endswith('>'):
        return any(contains(x,decls) for x in t[t.index('<')+1:-1].split(','))
    return False
def check_type(em,t,Error):
    if not em.payload_enums:return
    allowed={form for n in em.payload_enums for form in (n,'vec<'+n+'>','result<'+n+'>','result<vec<'+n+'>>')}
    if t not in allowed and contains(t,em.payload_enums):
        raise Error('payload enum wrapper/container is not supported')
def worker_uses(em,n):
    args,r=em.sig[n]
    if any(contains(t,em.payload_enums) for t in [*args,r]):return True
    def walk(x):
        if not isinstance(x,(tuple,list)):return False
        if isinstance(x,tuple) and x:
            if x[0]=='def' and contains(x[3],em.payload_enums):return True
            if x[0]=='gcall' and contains(x[2],em.payload_enums):return True
            if x[0] in ('name','call') and isinstance(x[1],str) and x[1].rsplit('::',1)[0] in em.payload_enums:return True
            if x[0]=='match' and any(a in em.payload_enums for a,_,_ in x[2]):return True
        return any(walk(y) for y in x)
    return walk(em.function_bodies[n])
def declarations(em,types,symbol):
    c=[]
    for n,m in em.payload_enums.items():
        tag='Tag_'+n
        c.append('typedef enum {'+','.join(symbol(n,v) for v in m)+'} '+tag+';')
        c.append('typedef struct {'+tag+' tag; union {'+''.join(types[t]+' v_'+v+';' for v,t in m.items() if t is not None)+'} data;} '+types[n]+';')
    return c
def construct(em,n,args,types,Error,symbol):
    t,v,pt=em.payload_constructors[n]
    if len(args)!=1:raise Error('payload enum constructor requires exactly one argument')
    at,av,pre=em.materialize(em.expr(args[0]));em.need(at,pt)
    tag=symbol(t,v)
    return t,'(('+types[t]+'){.tag='+tag+',.data={.v_'+v+'='+av+'}})',pre
def escape(em,t,v,dest,symbol):
    lines=[]
    for name,pt in em.payload_enums[t].items():
        if pt is None:continue
        copy=em.scope_return_copy(pt,v+'.data.v_'+name,dest)
        if copy:lines += [f'if ({v}.tag == {symbol(t,name)}) {{',*copy,'}']
    return lines
def match(em,t,v,arms,types,Error,symbol):
    variants=em.payload_enums[t];seen=set()
    for en,a,body in arms:
        em.need(en,t);name=variant(a)
        if name not in variants:raise Error('unknown enum variant '+en+'::'+name)
        if name in seen:raise Error('duplicate match arm '+name)
        if (variants[name] is not None)!=isinstance(a,list):raise Error('payload enum arm binding mismatch '+name)
        seen.add(name)
    missing=set(variants)-seen
    if missing:raise Error('non-exhaustive match, missing '+', '.join(sorted(missing)))
    out=[]
    for i,(en,a,body) in enumerate(arms):
        name=variant(a);pt=variants[name];cond=f'{v}.tag == {symbol(en,name)}'
        last=i==len(arms)-1
        prefix='' if len(arms)==1 else 'else ' if last else ('if ' if i==0 else 'else if ')+f'({cond}) '
        pre=[f'if (!({cond})) lt_panic("invalid payload enum tag");'] if last else []
        em.scope.append({})
        try:
            if pt is not None:
                local=em.fresh();em.scope[-1][a[1]]=(pt,False,local,em.region)
                pre.append(f'{types[pt]} {local} = {v}.data.v_{name};')
            code=em.block(body,False)
        finally:em.scope.pop()
        out.append(prefix+'{\n'+'\n'.join(pre)+'\n'+code[1:])
    return out
