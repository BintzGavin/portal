"""Finite IEEE wire-vector competitors. Explicit endian, no native ABI changes.

A: prevalidate bits, then allocate/append directly.
B: one-pass staged decode/encode, explicitly release on invalid value.
Both reject whole ranges, nonfinite wire values and representation overflow.
"""
MODE='A'
STATIC={
 'f32':'_Static_assert(sizeof(float)==4 && FLT_RADIX==2 && FLT_MANT_DIG==24 && FLT_MAX_EXP==128 && FLT_MIN_EXP==-125,"wire vector f32 requires IEEE binary32");',
 'f64':'_Static_assert(sizeof(double)==8 && FLT_RADIX==2 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && DBL_MIN_EXP==-1021,"wire vector f64 requires IEEE binary64");'
}
PREFLIGHT=r"""static bool lt_wire_float_vector_check_space(LB *b,size_t n,S *error){
 size_t max=SIZE_MAX-sizeof(Block);
 if((uint64_t)n>INT64_MAX || (uint64_t)b->n>INT64_MAX-(uint64_t)n ||
    n>max || b->n>max-n){*error=lt_s("binary vector buffer overflow",sizeof("binary vector buffer overflow")-1);return false;}
 return true;
}"""

def mask(t):return 'UINT32_C(0x7f800000)' if t=='f32' else 'UINT64_C(0x7ff0000000000000)'
def failure(t,rt,cleanup=''):
    return f'if((raw&{mask(t)})=={mask(t)}){{{cleanup}return ({rt}){{.error=lt_s("nonfinite {t} wire value",sizeof("nonfinite {t} wire value")-1)}};}}'
def branches(swap,same,portable,native):
    return f"{native}\n if(big==(__BYTE_ORDER__==__ORDER_BIG_ENDIAN__)){{{same}}}else{{{swap}}}\n#else\n {portable}\n#endif"
def loop(body):return 'for(size_t i=0;i<n;i++){'+body+'}'
def wire_loads(u,n,bits):
    raw=f'{u} raw;memcpy(&raw,p+i*{n},{n});'
    return raw,raw+f'raw=__builtin_bswap{bits}(raw);',f'{u} raw=0;for(unsigned j=0;j<{n};j++)raw=(raw<<8)|p[i*{n}+(big?j:{n}-1-j)];'

def read(t,ct,rt,n,bits,u,native):
    same,swap,portable=wire_loads(u,n,bits)
    # No C floating arithmetic or typed access into unaligned wire memory.
    # The declared float local and typed assignment establish effective type.
    store=f'{ct} x;memcpy(&x,&raw,{n});v->p[i]=x;'
    bounds=f''' if(offset<0||count<0||(uint64_t)offset>data.n||(uint64_t)count>(data.n-(size_t)offset)/{n})return ({rt}){{.error=lt_s("binary vector bounds",sizeof("binary vector bounds")-1)}};
 if((uint64_t)count>(SIZE_MAX-sizeof(Block))/{n})return ({rt}){{.error=lt_s("vector allocation overflow",sizeof("vector allocation overflow")-1)}};
 size_t n=(size_t)count;
 const unsigned char *p=n?data.p+(size_t)offset:NULL;'''
    alloc=f'GVec_{t} *v=lt_vec_new_{t}();if(n){{v->p=lt_resize_in(v->owner,NULL,n,sizeof({ct}));v->n=v->c=n;}}'
    if MODE=='A':
        validate=branches(loop(swap+failure(t,rt)),loop(same+failure(t,rt)),loop(portable+failure(t,rt)),native)
        decode=branches(loop(swap+store),loop(f'{ct} x;memcpy(&x,p+i*{n},{n});v->p[i]=x;'),loop(portable+store),native)
        body=f" if(n){{\n{validate}\n }}\n {alloc}\n if(n){{\n{decode}\n }}"
    else:
        # Invalid wire bytes never escape, and both temporary owned blocks
        # are removed from their current region before returning an error.
        fail=failure(t,rt,'lt_release(v->p);lt_release(v);')
        decode=branches(loop(swap+fail+store),loop(same+fail+store),loop(portable+fail+store),native)
        body=f" {alloc}\n if(n){{\n{decode}\n }}"
    return f'''static {rt} lt_wire_read_vector_{t}(S data,I offset,I count,bool big){{
{bounds}
{body}
 return ({rt}){{.ok=true,.value=v}};
}}'''

def write(t,ct,rt,n,bits,u,native):
    raw=f'{u} raw;memcpy(&raw,&v->p[i],{n});'
    swap=raw+f'raw=__builtin_bswap{bits}(raw);memcpy(p+i*{n},&raw,{n});'
    port=raw+f'for(unsigned j=0;j<{n};j++)p[i*{n}+(big?{n}-1-j:j)]=(unsigned char)(raw>>(8*j));'
    bounds=f''' size_t n=v->n;
 if((uint64_t)n>INT64_MAX/{n}||n>(SIZE_MAX-sizeof(Block))/{n})return ({rt}){{.error=lt_s("binary vector buffer overflow",sizeof("binary vector buffer overflow")-1)}};
 size_t bytes=n*{n};S error={{0}};
 if(!lt_wire_float_vector_check_space(out,bytes,&error))return ({rt}){{.error=error}};'''
    reserve=f'if(!lt_wire_vector_space(out,bytes,&error))return ({rt}){{.error=error}};'
    if MODE=='A':
        encode=branches(loop(swap),'memcpy(p,v->p,bytes);',loop(port),native)
        body=f" if(n){{{loop(raw+failure(t,rt))}}}\n {reserve}\n if(n){{unsigned char *p=out->p+out->n;\n{encode}\n out->n+=bytes;}}"
    else:
        fail=failure(t,rt,'lt_release(p);')
        same_body=raw+fail+f'memcpy(p+i*{n},&raw,{n});'
        swap_body=raw+fail+f'raw=__builtin_bswap{bits}(raw);memcpy(p+i*{n},&raw,{n});'
        port_body=raw+fail+f'for(unsigned j=0;j<{n};j++)p[i*{n}+(big?{n}-1-j:j)]=(unsigned char)(raw>>(8*j));'
        encode=branches(loop(swap_body),loop(same_body),loop(port_body),native)
        body=f" if(n){{unsigned char *p=lt_alloc(bytes);\n{encode}\n if(!lt_wire_vector_space(out,bytes,&error)){{lt_release(p);return ({rt}){{.error=error}};}}\n memcpy(out->p+out->n,p,bytes);out->n+=bytes;lt_release(p);}}"
    return f'''static {rt} lt_wire_buffer_write_vector_{t}(LB *out,GVec_{t} *v,bool big){{
{bounds}
{body}
 return ({rt}){{.ok=true,.value=(I)bytes}};
}}'''
