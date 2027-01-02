"""Explicit fixed-width integer wire vectors, not C record memory images."""
import wire_float_vectors
OPS=('read_vector','buffer_write_vector')
WIDTHS=('i8','u8','i16','u16','i32','u32','i64','u64','f32','f64')

def lower(em,op,t,args,types,Error):
    if t not in WIDTHS:raise Error(op+'<T> requires an explicit fixed-width integer or finite floating type')
    if getattr(em,'policy_module',False):raise Error(op+' unavailable in live policy')
    vec='vec<'+t+'>'
    params,rt=(['str','i64','i64','bool'],'result<'+vec+'>') if op=='read_vector' else (['buffer',vec,'bool'],'result<i64>')
    if len(args)!=len(params):raise Error(op+': wrong argument count')
    vals=[];pre=[]
    for x,want in zip(args,params):
        got,v,p=em.materialize(em.expr(x));em.need(got,want);vals.append(v);pre+=p
    em.typecheck(vec,False);em.typecheck(rt,False)
    if not hasattr(em,'wire_vector_ops'):em.wire_vector_ops=set()
    em.wire_vector_ops.add((op,t))
    return rt,'lt_wire_'+op+'_'+t+'('+','.join(vals)+')',pre

# Compiler-known byte order only; fallback is explicit per-byte arithmetic,
# never host layout or unaligned pointer casts. Forced portable control uses
# the same LT_PORTABLE_READS switch as existing scalar binary operations.
NATIVE='#if !defined(LT_PORTABLE_READS) && defined(__BYTE_ORDER__) && defined(__ORDER_LITTLE_ENDIAN__) && defined(__ORDER_BIG_ENDIAN__) && (__BYTE_ORDER__==__ORDER_LITTLE_ENDIAN__ || __BYTE_ORDER__==__ORDER_BIG_ENDIAN__) && (defined(__GNUC__) || defined(__clang__))'
SPACE=r"""static bool lt_wire_vector_space(LB *b,size_t n,S *error){
 size_t max=SIZE_MAX-sizeof(Block);
 if((uint64_t)n>INT64_MAX || (uint64_t)b->n>INT64_MAX-(uint64_t)n ||
    n>max || b->n>max-n){*error=lt_s("binary vector buffer overflow",sizeof("binary vector buffer overflow")-1);return false;}
 if(!n)return true;
 size_t needed=b->n+n;
 if(needed<=b->c)return true;
 size_t cap=b->c?b->c:128;
 if(cap>max)cap=needed;
 while(cap<needed){if(cap>max/2){cap=needed;break;}cap*=2;}
 b->p=lt_builder_grow(b->owner,b->p,b->n,cap,1,&b->scratch);b->c=cap;
 return true;
}"""

def read(t,ct,rt,n,bits,u):
    # memcpy into a declared local T, then typed assignment, establishes
    # effective type in the new vector allocation. No typed dereference of
    # the wire span; no whole-typed-array memcpy from a char object.
    same=f'for(size_t i=0;i<n;i++){{{ct} x;memcpy(&x,p+i*{n},{n});v->p[i]=x;}}'
    swap=f'for(size_t i=0;i<n;i++){{{u} raw;memcpy(&raw,p+i*{n},{n});raw=__builtin_bswap{bits}(raw);{ct} x;memcpy(&x,&raw,{n});v->p[i]=x;}}'
    fast=same if n==1 else 'if(big==(__BYTE_ORDER__==__ORDER_BIG_ENDIAN__)){'+same+'}else{'+swap+'}'
    value=f'({ct})raw' if t[0]=='u' else f'(raw<=INT{bits}_MAX?({ct})raw:({ct})(-1-({ct})(UINT{bits}_MAX-raw)))'
    return f"""static {rt} lt_wire_read_vector_{t}(S data,I offset,I count,bool big){{
 if(offset<0||count<0||(uint64_t)offset>data.n||(uint64_t)count>(data.n-(size_t)offset)/{n})return ({rt}){{.error=lt_s("binary vector bounds",sizeof("binary vector bounds")-1)}};
 if((uint64_t)count>(SIZE_MAX-sizeof(Block))/{n})return ({rt}){{.error=lt_s("vector allocation overflow",sizeof("vector allocation overflow")-1)}};
 GVec_{t} *v=lt_vec_new_{t}();size_t n=(size_t)count;
 if(n){{
  const unsigned char *p=data.p+(size_t)offset;
  v->p=lt_resize_in(v->owner,NULL,n,sizeof({ct}));v->n=v->c=n;
{NATIVE}
  {fast}
#else
  for(size_t i=0;i<n;i++){{uint64_t raw=0;for(unsigned j=0;j<{n};j++)raw=(raw<<8)|p[i*{n}+(big?j:{n}-1-j)];v->p[i]={value};}}
#endif
 }}
 return ({rt}){{.ok=true,.value=v}};
}}"""

def write(t,ct,rt,n,bits,u):
    # Output is char storage, so direct same-endian memcpy from the typed
    # vector is defined; source and destination have independent ownership.
    same='memcpy(p,v->p,bytes);'
    swap=f'for(size_t i=0;i<n;i++){{{u} raw=({u})v->p[i];raw=__builtin_bswap{bits}(raw);memcpy(p+i*{n},&raw,{n});}}'
    fast=same if n==1 else 'if(big==(__BYTE_ORDER__==__ORDER_BIG_ENDIAN__)){'+same+'}else{'+swap+'}'
    return f"""static {rt} lt_wire_buffer_write_vector_{t}(LB *out,GVec_{t} *v,bool big){{
 size_t n=v->n;
 if((uint64_t)n>INT64_MAX/{n}||n>(SIZE_MAX-sizeof(Block))/{n})return ({rt}){{.error=lt_s("binary vector buffer overflow",sizeof("binary vector buffer overflow")-1)}};
 size_t bytes=n*{n};S error={{0}};
 if(!lt_wire_vector_space(out,bytes,&error))return ({rt}){{.error=error}};
 if(n){{
  unsigned char *p=out->p+out->n;
{NATIVE}
  {fast}
#else
  for(size_t i=0;i<n;i++){{uint64_t raw=({u})v->p[i];for(unsigned j=0;j<{n};j++)p[i*{n}+(big?{n}-1-j:j)]=(unsigned char)(raw>>(8*j));}}
#endif
  out->n+=bytes;
 }}
 return ({rt}){{.ok=true,.value=(I)bytes}};
}}"""

def generate(em,types):
    ops=sorted(getattr(em,'wire_vector_ops',()))
    if not ops:return []
    c=['_Static_assert(CHAR_BIT==8,"binary vector requires 8-bit bytes");']
    if any(op=='buffer_write_vector' for op,_ in ops):c.append(SPACE)
    if any(op=='buffer_write_vector' and t in ('f32','f64') for op,t in ops):c.append(wire_float_vectors.PREFLIGHT)
    for op,t in ops:
        ct=types[t];bits=int(t[1:]);n=bits//8;u='uint'+str(bits)+'_t'
        c.append(f'_Static_assert(sizeof({ct})=={n},"binary vector width");')
        rt=types['result<vec<'+t+'>>' if op=='read_vector' else 'result<i64>']
        if t in ('f32','f64'):
            c.append(wire_float_vectors.STATIC[t])
            c.append((wire_float_vectors.read if op=='read_vector' else wire_float_vectors.write)(t,ct,rt,n,bits,u,NATIVE))
        else:c.append((read if op=='read_vector' else write)(t,ct,rt,n,bits,u))
    return c
