"""Finite nominal record materialization; no runtime boxing or source rewriting."""
import hashlib
import payload_enums
import portal_core as portal_compiler
import presence
import frozen_arrays as arrays
from portal_types import P,SCALARS,split_type_app,type_app,intern_signature
from source_locations import carry
def materialize_records(recs,fs,templates,signatures):
    # Concrete nominal record applications have deterministic generated names.
    # Traverse field/value dependencies in topological order; reject inline cycles.
    ordinary={n:m for n,m in recs if '<' not in n}
    affected=payload_enums.record_payload_types(list(ordinary.items()))|{n for n,m in ordinary.items() if any(payload_enums.is_payload(t) for _,t in m)}
    if set(ordinary)&set(templates):raise portal_compiler.Error('generic and ordinary record name conflict')
    if len(ordinary)!=sum('<' not in n for n,_ in recs):raise portal_compiler.Error('duplicate record')
    instances={};names=set(ordinary);active=[];done=set();ordered=[]
    def replace_params(t,env):
        if arrays.is_array(t):return arrays.wrap(replace_params(arrays.inner(t),env))
        if presence.optional(t):return presence.wrap(replace_params(presence.inner(t),env))
        if t in env:return env[t]
        if t in signatures:
            a,r=signatures[t]
            return intern_signature(signatures,[replace_params(x,env) for x in a],replace_params(r,env))
        if '<' in t:
            n,args=split_type_app(t)
            return type_app(n,[replace_params(x,env) for x in args])
        return t
    def instantiate(n,args):
        params,fields=templates[n]
        if len(params)!=len(args):raise portal_compiler.Error(f'generic record {n}: expected {len(params)} type arguments, got {len(args)}')
        def valid(t):
            if payload_enums.contains(t,affected):return False
            if presence.optional(t) or arrays.is_array(t):
                x=t
                while presence.optional(x) or arrays.is_array(x):
                    x=presence.inner(x) if presence.optional(x) else arrays.inner(x)
                return x in SCALARS or x in ordinary or x in names
            return t in SCALARS or t in signatures or t in ordinary or t in names
        if not all(valid(t) for t in args):
            raise portal_compiler.Error('generic record type arguments require plain scalar/record/callable values')
        key=(n,tuple(args))
        if key in instances:
            label=instances[key]
            if label in active:raise portal_compiler.Error('recursive inline generic record '+n)
            return label
        if len(instances)>=1024:raise portal_compiler.Error('generic record specialization limit exceeded (1024)')
        # Reject polymorphic recursive aggregate expansion rather than
        # generating unbounded layouts.
        if any(other[0]==n and label in active for other,label in instances.items()):
            raise portal_compiler.Error('polymorphic recursive generic record '+n)
        label=P+'record_'+hashlib.sha256(repr(key).encode()).hexdigest()[:32]
        if label in names:raise portal_compiler.Error('generic record nominal identity collision')
        names.add(label);instances[key]=label
        active.append(label)
        try:
            env=dict(zip(params,args))
            concrete=[(f,rewrite(replace_params(t,env),True)) for f,t in fields]
            ordered.append((label,concrete));done.add(label)
        finally:active.pop()
        return label
    def visit(n):
        if n in done:return
        if n in active:
            cycle=active[active.index(n):]+[n]
            if any(t in affected for t in cycle):raise portal_compiler.Error('cyclic nominal payload declaration dependency: '+' -> '.join(cycle))
            raise portal_compiler.Error('recursive inline record '+n)
        active.append(n)
        try:
            if portal_compiler.enum_decl(ordinary[n]):
                fields=[(v,payload_enums.mark(rewrite(payload_enums.unmark(t),True)) if payload_enums.is_payload(t) else t) for v,t in ordinary[n]]
                ordered.append((n,fields))
            else:ordered.append((n,[(f,rewrite(t,True)) for f,t in ordinary[n]]))
            done.add(n)
        finally:active.pop()
    def rewrite(t,inline=False):
        if arrays.is_array(t):return arrays.wrap(rewrite(arrays.inner(t),inline))
        if presence.optional(t):return presence.wrap(rewrite(presence.inner(t),inline))
        if t in signatures:
            a,r=signatures[t]
            return intern_signature(signatures,[rewrite(x) for x in a],rewrite(r))
        if '<' in t:
            n,args=split_type_app(t);args=[rewrite(x) for x in args]
            if n in ('vec','map','result','__g_imap'):
                if len(args)!=1:raise portal_compiler.Error('collection type argument count')
                return type_app(n,args)
            if n not in templates:raise portal_compiler.Error('unknown generic record '+n)
            return instantiate(n,args)
        if t in templates:raise portal_compiler.Error('generic record requires explicit type arguments '+t)
        if t in ordinary and inline:visit(t)
        if t in SCALARS or t in ordinary or t in names or t in portal_compiler.TYPES or t==portal_compiler.namespace_codegen.PATCH_RESULT:return t
        raise portal_compiler.Error('unknown concrete type '+t)
    def expr(e):
        if e is None:return None
        k=e[0]
        if k=='pc_lambda':
            _,caps,params,r,sig,body=e
            return carry(e,(k,caps,[(n,rewrite(t)) for n,t in params],rewrite(r),rewrite(sig),block(body)))
        if k=='call':
            n=e[1]
            if '<' in n:n=rewrite(n)
            return (k,n,[expr(x) for x in e[2]])
        if k=='gcall':return (k,e[1],rewrite(e[2]),[expr(x) for x in e[3]])
        if k=='field':return (k,expr(e[1]),e[2])
        if k=='try':return (k,expr(e[1]))
        if k=='un':return (k,e[1],expr(e[2]))
        if k=='bin':return (k,e[1],expr(e[2]),expr(e[3]))
        return e
    def block(ss):
        out=[]
        for s in ss:
            k=s[0]
            if k=='def':q=(k,s[1],s[2],rewrite(s[3]),expr(s[4]))
            elif k=='set':q=(k,s[1],expr(s[2]))
            elif k=='set_field':q=(k,s[1],s[2],expr(s[3]))
            elif k=='arena':q=(k,block(s[1]))
            elif k=='if':q=(k,expr(s[1]),block(s[2]),block(s[3]))
            elif k=='while':q=(k,expr(s[1]),block(s[2]))
            elif k in ('return','expr','defer'):q=(k,expr(s[1]))
            elif k=='match':q=(k,expr(s[1]),[[rewrite(en),v,block(b)] for en,v,b in s[2]])
            else:q=s
            out.append(carry(s,q))
        return out
    for n in ordinary:visit(n)
    result=[]
    for f in fs:
        n,p,r,b=f
        result.append(carry(f,(n,[(v,rewrite(t)) for v,t in p],rewrite(r),block(b))))
    return ordered,result

