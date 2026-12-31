"""Finite double builtins. Only fixed math.h functions, no input linkage names."""
ARITY={f:1 for f in ('sqrt','log','log1p','log10','exp','expm1','sin','cos','floor','ceil')}
ARITY.update(hypot=2,pow=2,atan2=2)
OPS=tuple(ARITY)+tuple('try_'+n for n in ARITY)
QUALIFIED={'__m_intrinsic_'+op:op for op in OPS}
def resolve(name,local):
    if name in OPS and name not in local:
        return '__m_intrinsic_'+name
def lower(em,name,args,types,error):
    op=QUALIFIED.get(name,name)
    fn=op.removeprefix('try_')
    if len(args)!=ARITY[fn]:raise error(op+': wrong argument count')
    before=[];vals=[]
    for x in args:
        got,v,pre=em.materialize(em.expr(x))
        em.need(got,'f64')
        before+=pre;vals.append(v)
    em.math_used=True
    call=fn+'('+','.join(vals)+')'
    v=em.fresh()
    if op==fn:
        err=em.fresh()
        before+=[f'F {v};S {err};',f'if(!lt_f64_checked({call},&{v},&{err}))lt_fail({err});']
        return 'f64',v,before
    rt='result<f64>'
    em.typecheck(rt,False)
    before+=[f'{types[rt]} {v}={{0}};',f'{v}.ok=lt_f64_checked({call},&{v}.value,&{v}.error);']
    return rt,v,before
