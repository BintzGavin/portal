"""Three-state, inline values. Internal record fields are unspellable in source."""
import re
import frozen_arrays as arrays
import source_locations as hints

PREFIX='__g_presence_'
STATES={'missing':0,'null_field':1,'present':2}
TESTS={'is_missing':0,'is_null':1,'has_value':2}
OPS=frozenset((*STATES,*TESTS,'field_value'))
from fixed_widths import WIDTHS
BASE=('i64','f64','bool','str','f32',*WIDTHS)
def optional(t):
    return t.startswith(PREFIX)
def contains(t):
    return optional(t) or '<'+PREFIX in t or ','+PREFIX in t
def inner(t):
    return t[len(PREFIX):]
def wrap(t):
    return PREFIX+t
def readable(t):
    if arrays.is_array(t):return readable(arrays.inner(t))+'[]'
    if optional(t):return readable(inner(t))+'?'
    if t.startswith('__g_imap<'):return 'map<i64,'+readable(t[len('__g_imap<'):-1])+'>'
    if '<' in t:
        base,rest=t.split('<',1)
        return base+'<'+readable(rest[:-1])+'>'
    return re.sub(r'^__m_[0-9a-f]{24}_','',t)
def need(got,want,operation,Error):
    if got==want:return
    g,w=readable(got),readable(want)
    if g==w:g,w=got,want
    raise hints.note(Error(f'{operation}: expected {w}, got {g}'),'type.mismatch',
        getattr(operation,'path',None),getattr(operation,'first',None),expected=w,actual=g)

def materialize(records,fs,Error,signatures=None):
    """Insert dependencies before their first record use. Never inspect literal text."""
    if any(optional(n) or arrays.is_array(n) for n,_ in records):return records # already lowered for typed closures
    ordered=[];done=set();plain=set(BASE)
    def include(t):
        if t.startswith(('result<','map<','vec<','__g_imap<')):
            include(t[t.index('<')+1:-1]);return
        if t in done:return
        if arrays.is_array(t):
            x=arrays.inner(t)
            include(x)
            if x not in plain:
                raise Error('array element must be a scalar, enum, earlier plain record, optional or array, got '+readable(x))
            ordered.append((t,[('__g_storage','str')]))
            done.add(t);plain.add(t);return
        if not optional(t):return
        x=inner(t)
        if arrays.is_array(x):include(x)
        if optional(x) or x not in plain:
            raise Error('optional payload must be a scalar, enum or earlier plain record, got '+readable(x))
        ordered.append((t,[('__g_state','i64'),('__g_payload',x)]))
        done.add(t);plain.add(t)
    for n,members in records:
        for _,t in members:include(t)
        if all(t in plain or t=='__m_enum_variant' for _,t in members):plain.add(n)
        ordered.append((n,members))
    for args,r in (signatures or {}).values():
        for t in (*args,r):include(t)
    for _,params,r,body in fs:
        for _,t in params:include(t)
        include(r)
        nodes=list(body)
        while nodes:
            x=nodes.pop()
            if isinstance(x,tuple):
                if len(x)==5 and x[0]=='def':include(x[3])
                if len(x)==4 and x[0]=='gcall':
                    include(x[2])
                    if x[1] in arrays.OPS:include(arrays.wrap(x[2]))
                    if x[1]=="group_dense":include(arrays.wrap(arrays.wrap(x[2])))
                    if x[1] in OPS:include(wrap(x[2]))
            if isinstance(x,(tuple,list)):
                nodes.extend(y for y in x if isinstance(y,(tuple,list)))
    return ordered

def lower(em,op,t,args,types,Error):
    pt=wrap(t)
    if len(args)!=(0 if op in ('missing','null_field') else 1):
        raise Error(op+' expects '+('no arguments' if op in ('missing','null_field') else 'one argument'))
    pre=[];ct=types[pt]
    if args:
        arg,v,pre=em.materialize(em.expr(args[0]))
        need(arg,t if op=='present' else pt,op,Error)
    if op in STATES:
        init=',.m___g_payload='+v if op=='present' else ''
        return pt,f'(({ct}){{.m___g_state={STATES[op]}{init}}})',pre
    tag=v+'.m___g_state'
    if op in TESTS:return 'bool',f'({tag}=={TESTS[op]})',pre
    rt='result<'+t+'>'
    em.typecheck(rt,False)
    c=types[rt]
    return rt,(f'({tag}==2?({c}){{.ok=true,.value={v}.m___g_payload}}:'
               f'({c}){{.error={tag}==0?lt_s("missing value",13):lt_s("null value",10)}})'),pre
