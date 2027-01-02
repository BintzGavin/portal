"""Stateful Linux GNU gzip encoder; contextual native handle, no I/O."""
from pathlib import Path
import source_locations as hints

TYPE='gzip_encoder'
CTYPE='LTGzipEncoder *'
OPS={
 'gzip_encoder_begin':(('i64',),'result<gzip_encoder>'),
 'gzip_encoder_write':((TYPE,'buffer','str'),'result<i64>'),
 'gzip_encoder_finish':((TYPE,'buffer'),'result<i64>'),
 'gzip_encoder_abort':((TYPE,),'result<i64>'),
}
QUALIFIED={'__m_intrinsic_'+n:n for n in OPS}
CONFLICT='gzip encoder intrinsic conflicts with a user declaration of gzip_encoder; rename the declaration or avoid the intrinsic'

def clear_type(types):
    if types.get(TYPE)==CTYPE:
        types.pop(TYPE)
        types.pop('result<'+TYPE+'>',None)

def activate(records,functions,foreign,types,error,opaque=()):
    local={n.split('<',1)[0] for n,_ in records}|{n.split('<',1)[0] for n,_,_,_ in functions}|set(foreign)
    pending=[body for _,_,_,body in functions]
    selected=False
    while pending:
        x=pending.pop()
        if not isinstance(x,(tuple,list)):continue
        if isinstance(x,tuple) and len(x)>=2 and x[0]=='call':
            n=x[1]
            if n in QUALIFIED or (n in OPS and n not in local):selected=True
        pending.extend(x)
    if not selected:return
    if TYPE in local or TYPE in opaque:raise error(CONFLICT)
    types[TYPE]=CTYPE

def resolve(name,local):
    if name in OPS and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    if types.get(TYPE)!=CTYPE:raise error(CONFLICT)
    if em.policy_module:raise error('gzip encoder unavailable in live policy modules')
    op=QUALIFIED.get(name,name);params,result=OPS[op]
    if len(args)!=len(params):raise hints.call_arity(error(op+': wrong argument count'),name,params,result,len(args))
    values=[];before=[]
    for i,arg in enumerate(args):
        t,v,lines=em.materialize(em.expr(arg))
        hints.argument_need(em,t,params[i],name,i,params,result)
        values.append(v);before+=lines
    em.gzip_encoder_used=True
    em.typecheck(result,False)
    v=em.fresh()
    return result,v,before+[f'{types[result]} {v}={{0}};',f'{v}.ok=lt_{op}({",".join(values)},&{v}.value,&{v}.error);']

def runtime():
    return Path(__file__).with_name('gzip_encoder_runtime.h').read_text()
