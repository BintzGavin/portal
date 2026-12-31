"""Explicit binary input path, preserving user declarations and existing process_run."""
NAME='process_communicate'
QUALIFIED='__m_intrinsic_'+NAME
def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED
def lower(em,args,types,error):
    params=['str','vec_str','str','i64','i64']
    if len(args)!=len(params):raise error(NAME+': wrong argument count')
    vals=[];pre=[]
    for x,t in zip(args,params):
        got,val,lines=em.materialize(em.expr(x))
        em.need(got,t);vals.append(val);pre+=lines
    rt='result<ProcessResult>'
    em.typecheck(rt,False)
    em.process_input=True
    v=em.fresh()
    pre.extend([f'{types[rt]} {v}={{0}};',f'{v}.ok=lt_process_communicate({",".join(vals)},&{v}.value,&{v}.error);'])
    return rt,v,pre
