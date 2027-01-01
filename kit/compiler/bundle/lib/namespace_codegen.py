"""Explicit trusted local namespace operations, preserving local declarations."""
from pathlib import Path
import source_locations as hints

OPS={'directory_create':('str','str'),
     'entry_move':('str','str','str','str'),
     'entry_unlink':('str','str'),
     'directory_remove':('str','str')}
QUALIFIED={'__m_intrinsic_'+name:name for name in OPS}
RESULT='result<i64>'

def resolve(name,local):
    if name in OPS and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    if em.policy_module:raise error('namespace operations unavailable in live policy modules')
    op=QUALIFIED.get(name,name);params=OPS[op]
    if len(args)!=len(params):raise hints.call_arity(error(op+': wrong argument count'),name,params,RESULT,len(args))
    vals=[];pre=[]
    for i,arg in enumerate(args):
        t,v,p=em.materialize(em.expr(arg))
        hints.argument_need(em,t,params[i],name,i,params,RESULT)
        vals.append(v);pre.extend(p)
    em.namespace_used=True
    em.typecheck(RESULT,False);r=em.fresh()
    return RESULT,r,pre+[f'{types[RESULT]} {r}={{0}};',f'{r}.ok=lt_ns_{op}({",".join(vals)},&{r}.value,&{r}.error);']

def runtime():return Path(__file__).with_name('namespace_runtime.h').read_text()
