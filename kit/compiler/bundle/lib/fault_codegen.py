"""Opt-in typed result metadata. Resolve the layout once across the whole program."""
from pathlib import Path

OPS=('__g_fault_number','__g_fault_tag','__g_fault_load')
def active(functions):
    def scan(node):
        if not isinstance(node,(tuple,list)):return False
        if isinstance(node,tuple) and node and node[0]=='call' and node[1] in OPS:return True
        return any(scan(x) for x in node)
    return any(scan(body) for _,_,_,body in functions)

def lower(em,n,args,types,Error):
    if not em.faults:raise Error('unresolved fault layout')
    if len(args)!=(1 if n==OPS[0] else 2):raise Error('fault operation arity')
    t,v,pre=em.materialize(em.expr(args[0]))
    if n==OPS[2]:
        em.need(t,'str')
        ty,cap,init=em.materialize(em.expr(args[1]));em.need(ty,'i64')
        rt='result<str>';em.typecheck(rt,False);out=em.fresh();em.fault_load=True
        pre+=init+[f'{types[rt]} {out}={{0}};',
            f'{out}.ok=lt_fault_load({v},{cap},&{out}.value,&{out}.error,&{out}.code);']
        return rt,out,pre
    if not t.startswith('result<'):raise Error('fault operation requires result<T>')
    if n==OPS[0]:return 'i64',f'({v}.ok?0:({v}.code?{v}.code:-1))',pre
    ty,number,init=em.materialize(em.expr(args[1]));em.need(ty,'i64')
    return t,v,pre+init+[f'if(!{v}.ok){v}.code={number}?{number}:-1;']

def runtime():
    return Path(__file__).with_name('fault_runtime.h').read_text()
