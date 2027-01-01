"""Native scalar and stable literal-field ordering. No copies of string payloads."""
import hashlib
import fixed_widths as fw

KEYS = ('str','i64','f64','f32',*fw.WIDTHS)

def field_symbol(element,path):
    return "lt_order_field_"+hashlib.sha256((element+"\0"+path).encode()).hexdigest()

def field_lower(emitter,args,error):
    vt,v,pre = emitter.materialize(emitter.expr(args[0]))
    if not vt.startswith("vec<") or not emitter.batch_result(vt):
        raise error("sort: field ordering requires a plain nominal record vector")
    if args[1][0] != "str":
        raise error("sort: expected a literal field path")
    e=vt[4:-1];path=args[1][1];t=e
    for field in path.split("."):
        if field not in emitter.records.get(t,{}):raise error("sort: unknown record field path")
        t=emitter.records[t][field]
    if t not in KEYS:raise error("sort: field key must be ordered scalar or text")
    descending="false"
    if len(args)==3:
        dt,descending,dp=emitter.materialize(emitter.expr(args[2]));emitter.need(dt,"bool");pre+=dp
    emitter.typecheck(vt,False)
    if not hasattr(emitter,"field_ordering"):emitter.field_ordering=set()
    emitter.field_ordering.add((e,path,t))
    cells=f",{v}->cells" if e in emitter.reuse else ""
    return "void",f"{field_symbol(e,path)}({v}->p,{v}->n,{descending}{cells})",pre

def lower(emitter, op, args, error):
    if op == 'sort' and len(args) in (2,3):return field_lower(emitter,args,error)
    if len(args) != 1:
        raise error(op + ': wrong argument count')
    vt, v, pre = emitter.materialize(emitter.expr(args[0]))
    if vt == 'vec_str':
        return 'void', f'lt_sort_str({v})', pre
    if vt == 'vec<str>':
        kind = 'str'
    elif op == 'sort' and vt in ('vec_i64','vec<i64>'):
        kind = 'i64'
    elif op == 'sort' and vt.startswith('vec<') and vt[4:-1] in KEYS:
        kind = vt[4:-1]
    else:
        expected = 'vec_str or vec<str>' if op == 'sort_str' else 'ordered numeric or string vector'
        raise error(f'{op}: expected {expected}, got {vt}')
    emitter.typecheck(vt, False)
    if not hasattr(emitter, 'ordering'):
        emitter.ordering = set()
    emitter.ordering.add(kind)
    cells = f',{v}->cells' if kind in emitter.reuse and kind == 'str' else ''
    return 'void', f'lt_order_{kind}({v}->p,{v}->n{cells})', pre



def bound_symbol(element,path):
    return "lt_bound_"+hashlib.sha256((element+"\0"+path).encode()).hexdigest()

def bound_lower(emitter,op,args,error):
    if len(args)<2 or len(args)>4:
        raise error(op+": wrong argument count")
    vt,v,pre=emitter.materialize(emitter.expr(args[0]))
    if vt in ('vec_i64','vec_str'):element=vt[4:]
    elif vt.startswith('vec<') and vt.endswith('>'):element=vt[4:-1]
    else:raise error(op+": expected vector")
    path='';key=element;at=1
    if element not in KEYS:
        if not emitter.batch_result(vt):raise error(op+": expected ordered scalar or plain nominal record vector")
        if len(args)<3 or args[1][0]!='str':raise error(op+": expected a literal field path")
        path=args[1][1];at=2
        for field in path.split('.'):
            if field not in emitter.records.get(key,{}):raise error(op+": unknown record field path")
            key=emitter.records[key][field]
        if key not in KEYS:raise error(op+": field key must be ordered scalar or text")
    if len(args) not in (at+1,at+2):raise error(op+": wrong argument count")
    kt,k,kp=emitter.materialize(emitter.expr(args[at]));emitter.need(kt,key);pre+=kp
    reverse='false'
    if len(args)==at+2:
        dt,reverse,dp=emitter.materialize(emitter.expr(args[at+1]));emitter.need(dt,'bool');pre+=dp
    emitter.typecheck(vt,False)
    if not hasattr(emitter,'bounds'):emitter.bounds=set()
    emitter.bounds.add((element,path,key))
    upper='true' if op=='upper_bound' else 'false'
    return 'i64',f'{bound_symbol(element,path)}({v}->p,{v}->n,{k},{reverse},{upper})',pre

def generate(emitter):
    for kind in sorted(getattr(emitter, 'ordering', ())):
        text = kind == 'str'
        tracked = text and kind in emitter.reuse
        typ = 'S' if text else ('F' if kind == 'f64' else 'I' if kind == 'i64' else 'float' if kind == 'f32' else fw.CTYPES[kind])
        def less(a,b):
            return f'lt_cmp({a},{b})<0' if text else f'{a}<{b}'
        meta = ',LTCell **cells' if tracked else ''
        yield f'static void lt_order_{kind}({typ} *p,size_t n{meta}){{'
        if kind in ('f64','f32'):
            yield f' for(size_t i=0;i<n;i++)if(!isfinite(p[i]))lt_panic("nonfinite {kind} sort input");'
        yield ' if(n<2)return;'
        yield monotone_body(typ,less,tracked)
        yield body(typ,less,tracked)
        yield '}'

    for element,path,key in sorted(getattr(emitter,'field_ordering',())):
        tracked=element in emitter.reuse
        typ='R_'+element
        suffix=''.join('.m_'+part for part in path.split('.'))
        def less(a,b):
            a+=suffix;b+=suffix
            if key=='str':return f'(reverse ? lt_cmp({a},{b})>0 : lt_cmp({a},{b})<0)'
            return f'(reverse ? {a}>{b} : {a}<{b})'
        meta=',LTCell **cells' if tracked else ''
        yield f'static void {field_symbol(element,path)}({typ} *p,size_t n,bool reverse{meta}){{'
        if key in ('f64','f32'):yield f' for(size_t i=0;i<n;i++)if(!isfinite(p[i]{suffix}))lt_panic("nonfinite record sort key");'
        yield ' if(n<2)return;'
        yield monotone_body(typ,less,tracked)
        yield body(typ,less,tracked,stable=True)
        yield '}'

    for element,path,key in sorted(getattr(emitter,'bounds',())):
        def ctype(t):
            return 'S' if t=='str' else 'I' if t=='i64' else 'F' if t=='f64' else 'float' if t=='f32' else fw.CTYPES[t]
        typ='R_'+element if path else ctype(element)
        suffix=''.join('.m_'+part for part in path.split('.')) if path else ''
        current='p[mid]'+suffix
        def less(a,b):
            if key=='str':return f'(reverse ? lt_cmp({a},{b})>0 : lt_cmp({a},{b})<0)'
            return f'(reverse ? {a}>{b} : {a}<{b})'
        yield f'static I {bound_symbol(element,path)}(const {typ} *p,size_t n,{ctype(key)} key,bool reverse,bool upper){{'
        yield ' if(n>INT64_MAX)lt_panic("vector too large");'
        if key in ('f32','f64'):yield ' if(!isfinite(key))lt_panic("nonfinite bound key");'
        yield ' size_t lo=0,hi=n;while(lo<hi){size_t mid=lo+(hi-lo)/2;'
        if key in ('f32','f64'):yield f' if(!isfinite({current}))lt_panic("nonfinite bound element");'
        yield f' if(upper?!{less("key",current)}:{less(current,"key")})lo=mid+1;else hi=mid;}}return (I)lo;}}'

def monotone_body(t,less,tracked):
    # Already ordered inputs need neither scratch nor reordering. A completely
    # strict descending input needs only swaps, and has no equal-key ties.
    cell = 'if(cells){LTCell *c=cells[i];cells[i]=cells[j];cells[j]=c;}' if tracked else ''
    return f"""
 bool descending={less('p[1]','p[0]')};
 size_t k=2;
 while(k<n&&(({less('p[k]','p[k-1]')})==descending))k++;
 if(k==n){{
  if(descending)for(size_t i=0,j=n-1;i<j;i++,j--){{{t} x=p[i];p[i]=p[j];p[j]=x;{cell}}}
  return;
 }}
 """

def heap_body(t,less,tracked):
    def swap(a,b):
        cell = f'if(cells){{LTCell *c=cells[{a}];cells[{a}]=cells[{b}];cells[{b}]=c;}}' if tracked else ''
        return f'{{{t} x=p[{a}];p[{a}]=p[{b}];p[{b}]=x;{cell}}}'
    return f"""
 size_t start=n/2,end=n;
 while(end>1){{
  if(start)start--;else{{--end;{swap('0','end')}}}
  size_t i=start;
  while(i<end/2){{
   size_t j=2*i+1;
   if(j+1<end&&{less('p[j]','p[j+1]')})j++;
   if(!({less('p[i]','p[j]')}))break;
   {swap('i','j')}
   i=j;
  }}
 }}"""

def body(t,less,tracked,stable=False):
    # Stable runs. A cell pointer follows its value at every pass.
    def cells(s):
        return s if tracked else ''
    return f"""
 // No callback or allocation after the first move. Obtain all scratch
 // before changing the vector. {'Fail before reordering if scratch cannot be allocated.' if stable else 'Use constant space on allocation failure.'}
 {t} *tmp=n<=SIZE_MAX/sizeof(*p)?malloc(n*sizeof(*p)):NULL,*src=p,*dst=tmp;
 {cells('LTCell **aux=tmp&&cells&&n<=SIZE_MAX/sizeof(*cells)?malloc(n*sizeof(*cells)):NULL,**from=cells,**to=aux;')}
 if(!tmp{cells('||(cells&&!aux)')}){{
  free(tmp);{cells('free(aux);')}
  {'lt_panic("stable record sort scratch allocation failed");' if stable else heap_body(t,less,tracked)}
  return;
 }}
 LT_BLOCK_ADD();{cells('if(aux)LT_BLOCK_ADD();')}
 for(size_t width=1;width<n;width=width>n-width?n:width*2){{
  for(size_t l=0;l<n;){{
   size_t mid=width>n-l?n:l+width,end=width>n-mid?n:mid+width;
   size_t a=l,b=mid;
   for(size_t i=l;i<end;i++){{
    size_t j=(a==mid||(b<end&&{less('src[b]','src[a]')}))?b++:a++;
    dst[i]=src[j];{cells('if(cells)to[i]=from[j];')}
   }}
   l=end;
  }}
  {t} *swap=src;src=dst;dst=swap;
  {cells('LTCell **old=from;from=to;to=old;')}
 }}
 if(src!=p)memcpy(p,src,n*sizeof(*p));
 {cells('if(cells&&from!=cells)memcpy(cells,from,n*sizeof(*cells));if(aux){free(aux);LT_BLOCK_DROP();}')}
 free(tmp);LT_BLOCK_DROP();"""
