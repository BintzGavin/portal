"""Bounded region-owned byte FIFO; contextually installed native type."""
from pathlib import Path
import source_locations as hints

TYPE='byte_ring'
CTYPE='LTByteRing *'
OPS={
 'byte_ring_new':(('i64',),'result<byte_ring>'),
 'byte_ring_length':((TYPE,),'i64'),
 'byte_ring_space':((TYPE,),'i64'),
 'byte_ring_append':((TYPE,'str'),'result<i64>'),
 'byte_ring_peek':((TYPE,'i64'),'result<str>'),
 'byte_ring_take':((TYPE,'i64'),'result<str>'),
 'byte_ring_discard':((TYPE,'i64'),'result<i64>'),
 'byte_ring_byte':((TYPE,'i64'),'result<i64>'),
 'byte_ring_find':((TYPE,'i64','i64'),'result<i64>'),
}
QUALIFIED={'__m_intrinsic_'+n:n for n in OPS}
CONFLICT='byte ring intrinsic conflicts with a user declaration of byte_ring; rename the declaration or avoid the intrinsic'

def clear_type(types):
    if types.get(TYPE)==CTYPE:
        types.pop(TYPE)
        types.pop('result<'+TYPE+'>',None)

def activate(records,functions,foreign,types,error,opaque=()):
    local={n.split('<',1)[0] for n,_ in records}|{n.split('<',1)[0] for n,_,_,_ in functions}|set(foreign)
    selected=False
    pending=[body for _,_,_,body in functions]
    while pending:
        x=pending.pop()
        if not isinstance(x,(tuple,list)):continue
        if isinstance(x,tuple) and len(x)>=2 and x[0]=='call':
            n=x[1]
            if n in QUALIFIED or (n in OPS and n not in local):
                selected=True
        pending.extend(x)
    if not selected:return
    if TYPE in local or TYPE in opaque:raise error(CONFLICT)
    types[TYPE]=CTYPE

def resolve(name,local):
    if name in OPS and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    if types.get(TYPE)!=CTYPE:raise error(CONFLICT)
    if em.policy_module:raise error('byte ring unavailable in live policy modules')
    op=QUALIFIED.get(name,name);params,result=OPS[op]
    if len(args)!=len(params):raise hints.call_arity(error(op+': wrong argument count'),name,params,result,len(args))
    values=[];before=[]
    for i,arg in enumerate(args):
        t,v,lines=em.materialize(em.expr(arg))
        hints.argument_need(em,t,params[i],name,i,params,result)
        values.append(v);before+=lines
    em.byte_ring_used=True
    em.typecheck(result,False)
    joined=','.join(values)
    if result=='i64':return result,f'lt_{op}({joined})',before
    v=em.fresh()
    return result,v,before+[f'{types[result]} {v}={{0}};',f'{v}.ok=lt_{op}({joined},&{v}.value,&{v}.error);']

def runtime():
    return Path(__file__).with_name('byte_ring_runtime.h').read_text()
