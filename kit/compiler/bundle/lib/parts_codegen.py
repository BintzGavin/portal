"""Emit only the requested byte sequence operations."""
from pathlib import Path

OPS={'split_whitespace':'spaces','split':'separate','try_split':'separate','join':'join',
     'replace_all':'replace_bytes','try_replace_all':'replace_bytes'}
TEXT=('replace_all','try_replace_all')
COLLECTION=tuple(k for k in OPS if k not in TEXT)
QUALIFIED={'__m_intrinsic_'+name:name for name in OPS}

def resolve(name,local):
    if name in OPS and name not in local:
        return '__m_intrinsic_'+name

class SplitCall(str):
    def __new__(cls,stem,args):
        self=super().__new__(cls,stem+'('+args+')')
        self.stem,self.args=stem,args
        return self
    def local(self,v):
        return self.stem+'_into('+v+','+self.args+')'

def lower(emitter,name,args,types,error):
    op=QUALIFIED.get(name,name)
    arity=1 if op=='split_whitespace' else 3 if OPS[op]=='replace_bytes' else 2
    if len(args)!=arity:
        raise error(op+': wrong argument count')
    before=[];vals=[]
    for i,arg in enumerate(args):
        t,v,pre=emitter.materialize(emitter.expr(arg))
        if i==0 and op=='join':
            if t not in ('vec<str>','vec_str'):
                raise error('join expects vec<str> or vec_str')
        else:
            emitter.need(t,'str')
        before+=pre
        vals.append(v)
    if not hasattr(emitter,'parts'):
        emitter.parts=set()
    emitter.parts.add(OPS[op])
    if OPS[op]=='replace_bytes':
        emitter.share_values=True
        text=','.join(vals)
        if op=='replace_all':
            return 'str',f'lt_parts_replace({text})',before
        rt='result<str>'
        emitter.typecheck(rt,False)
        v=emitter.fresh()
        before+=[f'{types[rt]} {v}={{0}};',
                 f'{v}.ok=lt_parts_try_replace({text},&{v}.value,&{v}.error);']
        return rt,v,before
    if op=='join':
        v,sep=vals
        # Observe slots only after both arguments, including effects, finish.
        return 'str',f'lt_parts_join({v}->p,{v}->n,{sep})',before
    vt='vec<str>'
    emitter.typecheck(vt,False)
    if op=='split_whitespace':
        return vt,SplitCall('lt_parts_whitespace',vals[0]),before
    s,sep=vals
    call=f'lt_parts_exact({s},{sep})'
    if op=='split':
        return vt,SplitCall('lt_parts_exact',s+','+sep),before
    rt='result<vec<str>>'
    emitter.typecheck(rt,False)
    v=emitter.fresh()
    before += [f'{types[rt]} {v}={{0}};',
               f'if({sep}.n){{{v}.ok=true;{v}.value={call};}}'
               f'else {v}.error=lt_s("empty separator",15);']
    return rt,v,before

def generate(emitter):
    ops=getattr(emitter,'parts',())
    if 'spaces' in ops or 'separate' in ops:
        yield Path(__file__).with_name('parts.h').read_text()
    if 'separate' in ops or 'replace_bytes' in ops:
        yield Path(__file__).with_name('match_bytes.h').read_text()
    for key in sorted(ops):
        yield Path(__file__).with_name(key+'.h').read_text()
