"""Explicit read-only process environment lookup, preserving local declarations."""
from pathlib import Path
import source_locations as hints

NAME='env_get'
QUALIFIED='__m_intrinsic_'+NAME
PARAMS=('str',)
RESULT='result<str>'

def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED

def lower(em,name,args,types,error):
    if em.policy_module:raise error('environment lookup unavailable in live policy modules')
    if len(args)!=len(PARAMS):raise hints.call_arity(error(NAME+': wrong argument count'),name,PARAMS,RESULT,len(args))
    t,v,pre=em.materialize(em.expr(args[0]))
    hints.argument_need(em,t,PARAMS[0],name,0,PARAMS,RESULT)
    em.environment_used=True
    em.typecheck(RESULT,False);r=em.fresh()
    return RESULT,r,pre+[f'{types[RESULT]} {r}={{0}};',f'{r}.ok=lt_env_get({v},&{r}.value,&{r}.error);']

def runtime():return Path(__file__).with_name('environment_runtime.h').read_text()
