"""Fixed scale conversions and typed literal format fields."""
import re
from pathlib import Path
from fixed_widths import WIDTHS

OPS = {'parse_fixed': (('str','i64'),'result<i64>','lt_num_parse'),
       'fixed_text': (('i64','i64'),'result<str>','lt_num_text'),
       'try_round': (('f64',),'result<i64>','lt_num_try_round'),
       'round': (('f64',),'i64','lt_num_round'),
       'format': None}
QUALIFIED = {'__m_intrinsic_'+n:n for n in OPS}

def resolve(name, local):
    if name in OPS and name not in local:
        return '__m_intrinsic_'+name

def generate(emitter):
    for key in ('numbers','render','render_unsigned'):
        if getattr(emitter, 'needs_'+key, False):
            yield Path(__file__).with_name(key+'.h').read_text()

def fields(template, error):
    pending=[]
    i=0
    while i<len(template):
        if template.startswith(('{{','}}'),i):
            pending.append(template[i]);i+=2
        elif template[i] in '{}':
            m=re.match(r'\{(?::0([1-9][0-9]{0,3}))?\}',template[i:i+8])
            if m is None or int(m[1] or 0)>1024:
                raise error('format: expected {}, {:0N} with width 1..1024, or doubled braces')
            if pending:
                yield ''.join(pending)
                pending=[]
            yield int(m[1] or 0)
            i+=len(m[0])
        else:
            pending.append(template[i]);i+=1
    if pending:
        yield ''.join(pending)

def render(emitter,args,error):
    if not args or args[0][0]!='str':
        raise error('format: expected literal template')
    if len(args)>65:raise error('format: at most 64 fields')
    pre=[];items=[];idx=1
    for field in fields(args[0][1],error):
        if isinstance(field,str):
            items.append((emitter.expr(('str',field))[1],0))
            continue
        if idx>=len(args):raise error('format: missing argument')
        t,v,before=emitter.materialize(emitter.expr(args[idx]))
        pre+=before;idx+=1
        if field and t!='i64' and t not in WIDTHS:raise error('format: zero padding requires an integer')
        if t=='i64' or (t in WIDTHS and t.startswith('i')):
            scratch=emitter.fresh()
            pre.append(f'char {scratch}[20];')
            value=f'lt_decimal_span({scratch},{v})'
        elif t in WIDTHS:
            # Never reinterpret an unsigned magnitude through signed i64.
            # Like the existing signed path, the caller owns this scratch
            # until render_parts copies the final bytes into the region.
            emitter.needs_render_unsigned=True
            scratch=emitter.fresh()
            pre.append(f'char {scratch}[20];')
            value=f'lt_unsigned_decimal_span({scratch},{v})'
        elif t=='bool':value=f'({v}?lt_s("true",4):lt_s("false",5))'
        elif t=='str':value=v
        elif t=='f64':
            temp=emitter.fresh()
            pre.append(f'S {temp}=lt_f64_text({v});')
            value=temp
        else:raise error('format: unsupported field type '+t)
        items.append((value,field))
    if idx!=len(args):raise error('format: extra argument')
    if idx==1:return 'str',items[0][0] if items else 'lt_s("",0)',[]
    emitter.needs_render=True
    parts=emitter.fresh()
    pre.append('LtFormatPart '+parts+'[]={'+','.join(f'{{{v},{w}}}' for v,w in items)+'};')
    return 'str',f'lt_render_parts({parts},{len(items)})',pre

def lower(emitter,name,args,types,error):
    op=QUALIFIED.get(name,name)
    if op=='format':return render(emitter,args,error)
    params,rt,func=OPS[op]
    if len(args)!=len(params):raise error(op+': wrong argument count')
    emitter.needs_numbers=True
    vals=[];pre=[]
    for expr,want in zip(args,params):
        t,v,before=emitter.materialize(emitter.expr(expr))
        emitter.need(t,want)
        vals.append(v);pre+=before
    if rt=='i64':return rt,f'{func}({vals[0]})',pre
    emitter.typecheck(rt,False)
    v=emitter.fresh()
    pre+=[f'{types[rt]} {v}={{0}};',f'{v}.ok={func}({",".join(vals)},&{v}.value,&{v}.error);']
    return rt,v,pre
