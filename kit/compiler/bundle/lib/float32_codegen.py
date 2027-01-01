
"""Binary32 codegen and exact decimal literal normalization."""
import re,struct
from fixed_widths import ALL,limits,contains_numeric
SIGNATURES={
    '__g_f32_literal':(['str'],'f32'),
    'parse_f32':(['str'],'result<f32>'),
    'f32_text':(['f32'],'str'),
    'f32_signbit':(['f32'],'bool'),
    'f32_to_f64':(['f32'],'result<f64>'),
    'f64_to_f32':(['f64'],'result<f32>'),
    'round_f64_to_f32':(['f64'],'result<f32>'),
    'try_f32_from_f64':(['f64'],'result<f32>'),
    'try_f64_from_f32':(['f32'],'result<f64>'),
    'i64_to_f32':(['i64'],'result<f32>'),
    'f32_to_i64':(['f32'],'result<i64>'),
}
for op in ('add','sub','mul','div'):SIGNATURES['try_f32_'+op]=(['f32','f32'],'result<f32>')
for t in ALL:
    SIGNATURES['try_f32_from_'+t]=([t],'result<f32>')
    SIGNATURES['try_'+t+'_from_f32']=(['f32'],'result<'+t+'>')
def contains(t,records,seen=()):
    return contains_numeric(t,records,('f32',),seen)
def round_even(n,d):
    q,r=divmod(n,d)
    return q+(2*r>d or (2*r==d and q&1))
def decimal_bits(raw,error):
    # Keep literal numeric effort bounded. A decimal string is normalized
    # directly to an exact rational, not a host binary64 approximation.
    if len(raw)>4096:raise error('f32 literal exceeds 4096 characters')
    m=re.fullmatch(r'(0|[1-9][0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?',raw)
    if not m:raise error('invalid f32 literal')
    integer,fraction,exponent=m.groups();fraction=fraction or ''
    digits=(integer+fraction).lstrip('0')
    if not digits:return 0
    # A huge exponent cannot be balanced by at most 4096 literal digits.
    # Saturate its *analysis*, not the resulting float: this lets a valid
    # enormous negative exponent underflow and positive exponent reject.
    es=exponent or '0';magnitude=es.lstrip('+-').lstrip('0') or '0'
    ep=1000000 if len(magnitude)>6 else int(magnitude)
    if es.startswith('-'):ep=-ep
    k=ep-len(fraction);adjusted=len(digits)-1+k
    if adjusted>38:raise error('f32 literal must be finite')
    if adjusted<-46:return 0
    # Parse in bounded pieces independent of Python's decimal-int digit cap.
    p=0
    for i in range(0,len(digits),9):
        chunk=digits[i:i+9];p=p*10**len(chunk)+int(chunk)
    if k>=0:p*=10**k;q=1
    else:q=10**(-k)
    e=p.bit_length()-q.bit_length()
    if (p<q<<e) if e>=0 else (p<<(-e)<q):e-=1
    if e<-126:
        return round_even(p<<149,q)
    shift=23-e
    sig=round_even(p<<shift,q) if shift>=0 else round_even(p,q<<(-shift))
    if sig==1<<24:sig>>=1;e+=1
    if e>127:raise error('f32 literal must be finite')
    return ((e+127)<<23)|(sig-(1<<23))
def literal(raw,error):return ('call','__g_f32_literal',[('str',str(decimal_bits(raw,error)))])
def lower_call(e,n,a,types,error):
    params,rt=e.sig[n]
    if len(a)!=len(params):raise error(n+': wrong argument count')
    if n=='__g_f32_literal':
        if a[0][0]!='str' or not re.fullmatch(r'[0-9]{1,10}',a[0][1]):raise error('invalid internal f32 literal')
        bits=int(a[0][1])
        if not 0<=bits<=0x7f7fffff:raise error('f32 literal must be finite')
        # Widening a decoded binary32 to Python binary64 is exact. Hex output
        # is a compiler literal with no second rounding.
        x=struct.unpack('>f',struct.pack('>I',bits))[0]
        return 'f32',x.hex()+'f',[]
    vals=[];pre=[]
    for x,w in zip(a,params):
        t,v,p=e.materialize(e.expr(x));e.need(t,w);pre+=p;vals.append(v)
    if n in ('f32_text','f32_signbit'):return rt,'lt_'+n+'('+vals[0]+')',pre
    e.typecheck(rt,False);r=e.fresh();dest=rt[7:-1]
    pre.append(f'{types[rt]} {r}={{0}};')
    x=vals[0];src=params[0]
    if n.startswith('try_f32_') and n.rsplit('_',1)[-1] in ('add','sub','mul','div'):
        call=f'lt_{n}({x},{vals[1]},&{r}.value,&{r}.error)'
    elif n=='parse_f32':call=f'lt_parse_f32({x},&{r}.value,&{r}.error)'
    elif dest=='f64':call=f'lt_f32_to_f64({x},&{r}.value,&{r}.error)'
    elif src=='f64':call=f'lt_f64_to_f32({x},{str(n=="round_f64_to_f32").lower()},&{r}.value,&{r}.error)'
    elif dest=='f32':
        call=f'lt_int_to_f32_{src[0]}({x},&{r}.value,&{r}.error)'
    else:
        # Convert through a checked exact 64-bit integer, then narrow using
        # destination mathematical bounds, never a signed reinterpretation.
        tmp=e.fresh();ct='uint64_t' if dest[0]=='u' else 'int64_t'
        pre.append(f'{ct} {tmp}=0;')
        call=f'lt_f32_to_int_{dest[0]}({x},&{tmp},&{r}.error)'
        pre.append(f'{r}.ok={call};')
        lo,hi=limits(dest)
        if dest not in ('i64','u64'):
            test=f'{tmp}>UINT64_C({hi})' if dest[0]=='u' else f'{tmp}<INT64_C({lo})||{tmp}>INT64_C({hi})'
            pre.append(f'if({r}.ok&&({test})){{{r}.ok=false;{r}.error=lt_s("integer range or format",23);}}')
        pre.append(f'if({r}.ok){r}.value=({types[dest]}){tmp};')
        return rt,r,pre
    pre.append(f'{r}.ok={call};')
    return rt,r,pre
