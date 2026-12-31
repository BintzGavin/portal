"""Optional JSON edits. Existing scalar-set and insert-only operations are unchanged."""
from pathlib import Path
OPS={'jdoc_replace':['json_doc','i64','i64','str'],
     'jdoc_put':['json_doc','i64','str','i64','str'],
     'jdoc_replace_from':['json_doc','i64','json_doc','i64']}
QUALIFIED={'__m_intrinsic_'+k:k for k in OPS}
def resolve(name,local):
    if name in OPS and name not in local:return '__m_intrinsic_'+name
def lower(em,name,args,types,error):
    n=QUALIFIED.get(name,name)
    if len(args)!=len(OPS[n]):raise error(n+': wrong argument count')
    vals=[];pre=[]
    for arg,t in zip(args,OPS[n]):
        got,x,lines=em.materialize(em.expr(arg))
        em.need(got,t);vals.append(x);pre+=lines
    em.jdoc_used=True;em.tree_edits=True
    rt='result<i64>';em.typecheck(rt,False)
    v=em.fresh()
    return rt,v,pre+[f'{types[rt]} {v}={{0}};',f'{v}.ok=lt_{n}({",".join(vals)},&{v}.value,&{v}.error);']
def runtime():return Path(__file__).with_name('tree_edits.h').read_text()
