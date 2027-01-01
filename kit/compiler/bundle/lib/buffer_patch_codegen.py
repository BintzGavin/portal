"""Fixed-size checked byte-buffer overwrite; preserve local declarations."""
from pathlib import Path
import source_locations as hints

NAME='buffer_patch'
QUALIFIED='__m_intrinsic_'+NAME
PARAMS=('buffer','i64','str')
RESULT='result<i64>'

def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED

def lower(em,name,args,types,error):
    if len(args)!=len(PARAMS):raise hints.call_arity(error(NAME+': wrong argument count'),name,PARAMS,RESULT,len(args))
    vals=[];pre=[]
    for i,arg in enumerate(args):
        t,v,lines=em.materialize(em.expr(arg))
        hints.argument_need(em,t,PARAMS[i],name,i,PARAMS,RESULT)
        vals.append(v);pre.extend(lines)
    em.buffer_patch_used=True
    em.typecheck(RESULT,False);r=em.fresh()
    return RESULT,r,pre+[f'{types[RESULT]} {r}={{0}};',f'{r}.ok=lt_buffer_patch({",".join(vals)},&{r}.value,&{r}.error);']

def runtime():return Path(__file__).with_name('buffer_patch_runtime.h').read_text()
