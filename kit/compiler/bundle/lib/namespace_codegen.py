"""Explicit trusted local namespace operations, preserving local declarations."""
from pathlib import Path
import source_locations as hints

OPS={'directory_create':('str','str'),
     'entry_move':('str','str','str','str'),
     'entry_unlink':('str','str'),
     'directory_remove':('str','str')}
QUALIFIED={'__m_intrinsic_'+name:name for name in OPS}
RESULT='result<i64>'
READ='read_entry_bounded'
READ_PARAMS=('str','str','i64')
READ_RESULT='result<str>'
QUALIFIED['__m_intrinsic_'+READ]=READ

def resolve(name,local):
    if (name in OPS or name==READ) and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    if em.policy_module:raise error('namespace operations unavailable in live policy modules')
    op=QUALIFIED.get(name,name);reading=op==READ;params=READ_PARAMS if reading else OPS[op];result=READ_RESULT if reading else RESULT
    if len(args)!=len(params):raise hints.call_arity(error(op+': wrong argument count'),name,params,result,len(args))
    vals=[];pre=[]
    for i,arg in enumerate(args):
        t,v,p=em.materialize(em.expr(arg))
        hints.argument_need(em,t,params[i],name,i,params,result)
        vals.append(v);pre.extend(p)
    em.namespace_used=True
    if reading:em.namespace_read_used=True
    em.typecheck(result,False);r=em.fresh()
    return result,r,pre+[f'{types[result]} {r}={{0}};',f'{r}.ok=lt_ns_{op}({",".join(vals)},&{r}.value,&{r}.error);']

def runtime(read=False):
    base=Path(__file__).with_name('namespace_runtime.h').read_text()
    return base+'\n'+Path(__file__).with_name('bounded_entry_runtime.h').read_text() if read else base
