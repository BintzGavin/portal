
"""Isolated native fixed-width prototype: consistent checked semantics, no implicit coercion."""
import re
WIDTHS=('u8','u16','u32','u64','i8','i16','i32')
CTYPES={w:("uint" if w[0]=="u" else "int")+w[1:]+"_t" for w in WIDTHS}
ALL=(*WIDTHS,'i64')
SIGNATURES={}
for w in WIDTHS:
    SIGNATURES['parse_'+w]=(['str'],'result<'+w+'>')
    SIGNATURES['try_'+w]=(['i64'],'result<'+w+'>')
    SIGNATURES[w+'_text']=([w],'str')
    SIGNATURES['try_'+w+'_i64']=([w],'result<i64>')
    SIGNATURES['__g_width_literal_'+w]=(['str'],w)
    for op in ('add','sub','mul'):SIGNATURES['wrap_'+op+'_'+w]=([w,w],w)
for d in ALL:
    for s in ALL:
        if d!=s or d!='i64':SIGNATURES['try_'+d+'_from_'+s]=([s],'result<'+d+'>')
def limits(t):
    b=int(t[1:]);return (-(1<<(b-1)),(1<<(b-1))-1) if t[0]=='i' else (0,(1<<b)-1)
def contains_numeric(t,records,targets,seen=()):
    # Shared traversal for bounded native scalar types; inspect nominal field
    # trees and generic applications, not substrings of generated identifiers.
    if t in targets:return True
    if t in seen:return False
    visited=(*seen,t)
    # Frozen arrays materialize as a record containing only backing bytes.
    # Inspect the semantic payload before that implementation record.
    for prefix in ('__g_array_','__g_presence_'):
        if t.startswith(prefix):return contains_numeric(t[len(prefix):],records,targets,visited)
    if t in records:return any(contains_numeric(x,records,targets,visited) for x in records[t].values())
    if '<' in t:
        from portal_types import split_type_app
        base,args=split_type_app(t)
        return any(contains_numeric(x,records,targets,visited) for x in (base,*args))
    return False
def has_width(t,records,seen=()):
    return contains_numeric(t,records,(*WIDTHS,'f32'),seen)
def suffix(raw):return re.search(r'(u8|u16|u32|u64|i8|i16|i32)$',raw)
def literal(raw,negative,error):
    m=suffix(raw);t=m.group();digits=raw[:m.start()];radix=10
    if digits[:2].lower() in ('0x','0b','0o'):radix={'0x':16,'0b':2,'0o':8}[digits[:2].lower()];digits=digits[2:]
    pattern={10:'[0-9]',16:'[0-9a-fA-F]',2:'[01]',8:'[0-7]'}[radix]
    if not re.fullmatch(pattern+'(?:_?'+pattern+')*',digits):raise error('invalid fixed-width literal')
    clean=digits.replace('_','').lstrip('0') or '0'
    if len(clean)>64:raise error(t+' literal overflow')
    v=int(clean,radix);v=-v if negative else v
    lo,hi=limits(t)
    if not lo<=v<=hi:raise error(t+' literal overflow')
    return ('call','__g_width_literal_'+t,[('str',str(v))])
def lower_call(e,n,a,types,error):
    p,rt=e.sig[n]
    if len(a)!=len(p):raise error(n+': wrong argument count')
    if n.startswith('__g_width_literal_'):
        if a[0][0]!='str' or not re.fullmatch(r'-?[0-9]+',a[0][1]):raise error('fixed-width literal requires fixed decimal constant')
        raw=a[0][1].lstrip('-0') or '0'
        if len(raw)>20:raise error(rt+' literal overflow')
        v=int(raw)*(-1 if a[0][1].startswith('-') else 1);lo,hi=limits(rt)
        if not lo<=v<=hi:raise error(rt+' literal overflow')
        return rt,f'(({types[rt]})'+(f'UINT64_C({v})' if v>=0 else f'(-INT64_C({-v}))')+')',[]
    args=[];pre=[]
    for x,t in zip(a,p):
        at,ac,ap=e.materialize(e.expr(x));e.need(at,t);args.append(ac);pre+=ap
    if n.endswith('_text'):return 'str',f'lt_width_text_{p[0][0]}({args[0]})',pre
    if n.startswith('wrap_'):return rt,f'lt_width_{rt}_wrap_{n.split("_")[1]}({args[0]},{args[1]})',pre
    e.typecheck(rt,False);r=e.fresh();v=rt[7:-1]
    pre.append(f'{types[rt]} {r}={{0}};')
    if n.startswith('parse_'):
        tmp=e.fresh();signed=v[0]=='i';bits=v[1:];tmp_type='int64_t' if signed else 'uint64_t'
        expression=f'lt_width_parse_signed({args[0]},INT{bits}_MIN,INT{bits}_MAX,&{tmp})' if signed else f'lt_width_parse_unsigned({args[0]},UINT{bits}_MAX,&{tmp})'
        pre += [f'{tmp_type} {tmp}=0;',f'{r}.ok={expression};',f'if({r}.ok) {r}.value=({types[v]}){tmp};']
    else:
        x=args[0];src=p[0];dl,dh=limits(v);sl,sh=limits(src)
        checks=[]
        if sl<dl:checks.append(f'((int64_t){x} >= INT64_C({dl}))')
        if sh>dh:checks.append(f'((uint64_t){x}<=UINT64_C({dh}))' if dh>=0 and (src[0]=='u' or v[0]=='u') else f'((int64_t){x}<=INT64_C({dh}))')
        check=' && '.join(checks) or 'true'
        pre += [f'{r}.ok=({check});',f'if({r}.ok) {r}.value=({types[v]}){x};']
    pre.append(f'if(!{r}.ok) {r}.error=lt_s("integer range or format",23);')
    return rt,r,pre
