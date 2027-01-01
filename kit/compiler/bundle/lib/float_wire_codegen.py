"""Explicit local finite IEEE floating-point wire operations."""
SIGNATURES={name:(['str','i64'],'result<'+kind+'>') for kind in ('f32','f64') for name in ('read_'+kind+'_le','read_'+kind+'_be')}
SIGNATURES.update({'buffer_write_'+kind:(['buffer',kind,'bool'],'result<i64>') for kind in ('f32','f64')})
QUALIFIED={"__m_intrinsic_"+name:name for name in SIGNATURES}
def resolve(name,local):
    if name in SIGNATURES and name not in local:return "__m_intrinsic_"+name
def lower(em,n,args,types,Error):
    n=QUALIFIED.get(n,n)
    params,rt=SIGNATURES[n]
    if len(args)!=len(params):raise Error(n+': wrong argument count')
    vals=[];pre=[]
    for x,t in zip(args,params):
        at,v,p=em.materialize(em.expr(x));em.need(at,t);vals.append(v);pre+=p
    em.typecheck(rt,False);out=em.fresh()
    em.float_wire_used=True
    pre += [f'{types[rt]} {out}={{0}};',f'{out}.ok=lt_{n}('+','.join(vals)+f',&{out}.value,&{out}.error);']
    return rt,out,pre
