"""Bounded overwrite of an existing unnamed staged file, preserving local symbols."""
from pathlib import Path
import source_locations as hints

NAME='stage_write_at'
QUALIFIED='__m_intrinsic_'+NAME
PARAMS=('staged_writer','i64','str')
RESULT='result<i64>'

def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED

def lower(em,name,args,types,error):
    if em.policy_module:raise error('stage_write_at unavailable in live policy modules')
    if len(args)!=len(PARAMS):raise hints.call_arity(error(NAME+': wrong argument count'),name,PARAMS,RESULT,len(args))
    vals=[];pre=[]
    for i,arg in enumerate(args):
        t,v,lines=em.materialize(em.expr(arg))
        hints.argument_need(em,t,PARAMS[i],name,i,PARAMS,RESULT)
        vals.append(v);pre.extend(lines)
    em.stage_used=True
    em.stage_position_used=True
    em.typecheck(RESULT,False);r=em.fresh()
    return RESULT,r,pre+[f'{types[RESULT]} {r}={{0}};',f'{r}.ok=lt_stage_write_at({",".join(vals)},&{r}.value,&{r}.error);']

def runtime():return Path(__file__).with_name('stage_position_runtime.h').read_text()
