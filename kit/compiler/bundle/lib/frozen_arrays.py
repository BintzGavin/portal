"""Immutable packed value arrays. No native pointers are persisted in slots."""
PREFIX='__g_array_'
import group_codegen
OPS=frozenset(('group_dense','freeze','count_of','item_at','append_all'))
def is_array(t):return t.startswith(PREFIX)
def inner(t):return t[len(PREFIX):]
def wrap(t):return PREFIX+t
def contains(t):return is_array(t) or '<'+PREFIX in t or ','+PREFIX in t

def lower(em,op,t,args,types,Error):
    from presence import need
    a=wrap(t);v='vec<'+t+'>'
    params,out={'group_dense':(['i64','vec<i64>',v],'result<'+wrap(a)+'>'),'freeze':([v],'result<'+a+'>'),'item_at':([a,'i64'],'result<'+t+'>'),
                'count_of':([a],'i64'),'append_all':([v,a],'i64')}[op]
    if len(params)!=len(args):raise Error(op+' expects '+str(len(params))+' argument(s)')
    before=[];values=[]
    for node,want in zip(args,params):
        got,term,pre=em.materialize(em.expr(node))
        need(got,want,op,Error)
        before+=pre;values.append(term)
    em.typecheck(out,False);em.array_ops.add((op,t))
    if op=="group_dense":em.share_values=True
    return out,'fa_'+op+'_'+t+'('+','.join(values)+')',before

def fields(em,t,Error):
    leaves=[];pending=[(t,'',0)]
    while pending:
        typ,path,d=pending.pop()
        if d>128 or len(leaves)>=1024:raise Error('array slot exceeds 128 levels or 1024 scalar leaves')
        if typ in em.records:
            for name,child in reversed(list(em.records[typ].items())):
                pending.append((child,path+'.m_'+name,d+1))
        else:leaves.append((typ,path))
    return leaves

COMMON=r"""
#define FA_LIMIT ((size_t)67108864)
#define FA_COUNT ((size_t)262144)
static inline size_t fa_length(S s){
 uint32_t n=0;if(s.n)memcpy(&n,s.p,4);return n;
}
static inline void fa_string_write(unsigned char *p,size_t *at,unsigned char **h,S s){
 uint32_t off=(uint32_t)*at,len=(uint32_t)s.n;
 memcpy(*h,&off,4);memcpy(*h+4,&len,4);*h+=8;
 if(len)memcpy(p+off,s.p,len);
 *at+=len;
}
static inline S fa_string_read(S s,const unsigned char **h){
 uint32_t off,len;memcpy(&off,*h,4);memcpy(&len,*h+4,4);*h+=8;
 return (S){s.p+off,len};
}
"""
def layout(em,t,types,Error):
    ct=types[t]
    widths=[];length=[];write=[];read=[]
    for typ,path in fields(em,t,Error):
        v='x'+path
        if typ=='str':
            widths.append('8')
            length.append(f'if({v}.n>budget-total)return false;total+={v}.n;')
            write.append(f'fa_string_write(p,&at,&h,{v});')
            read.append(f'{v}=fa_string_read(s,&h);')
        else:
            w='sizeof('+types[typ]+')'
            widths.append(w)
            write.append(f'memcpy(h,&{v},{w});h+={w};')
            read.append(f'memcpy(&{v},h,{w});h+={w};')
    width='+'.join(widths)
    if ('group_dense',t) in em.array_ops:
        yield_group=group_codegen.render(t,ct,types['result<'+wrap(wrap(t))+'>'],width,length,write)
    else:yield_group=''
    freezing=('freeze',t) in em.array_ops
    extra=',bool permanent' if freezing else ''
    space='permanent?lt_frozen_space(total):lt_alloc(total)' if freezing else 'lt_alloc(total)'
    measure=('for(size_t i=0;i<n;i++){const '+ct+' x=items[i];'+''.join(length)+'}') if length else ''
    return yield_group+f"""
static bool fa_pack_{t}(S *out,const {ct} *items,size_t n,size_t budget{extra}){{
 if(!n){{*out=lt_s("",0);return true;}}
 const size_t width={width};
 if(budget>FA_LIMIT||budget<4||n>FA_COUNT||n>(budget-4)/width)return false;
 size_t total=4+n*width;
 {measure}
 unsigned char *p={space},*h=p+4;
 size_t at=4+n*width;uint32_t count=(uint32_t)n;memcpy(p,&count,4);
 for(size_t i=0;i<n;i++){{const {ct} x=items[i];{''.join(write)}}}
 *out=(S){{p,total}};return true;
}}
static inline {ct} fa_read_{t}(S s,size_t i){{
 const unsigned char *h=s.p+4+i*({width});{ct} x={{0}};
 {''.join(read)}
 return x;
}}
"""
def runtime(em,types,Error):
    lines=[COMMON]
    for t in sorted({t for _,t in em.array_ops}):
        lines.append(layout(em,t,types,Error))
        a=types[wrap(t)];ct=types[t];vec='GVec_'+t
        if ('freeze',t) in em.array_ops:
            r=types['result<'+wrap(t)+'>']
            lines.append(f"""static {r} fa_freeze_{t}({vec} *v){{
 {r} r={{0}};r.ok=fa_pack_{t}(&r.value.m___g_storage,v->p,v->n,FA_LIMIT,true);
 if(!r.ok)r.error=lt_s("array limit exceeded",20);return r;}}""")
        if ('item_at',t) in em.array_ops:
            r=types['result<'+t+'>']
            lines.append(f"""static inline {r} fa_item_at_{t}({a} a,I i){{
 S s=a.m___g_storage;if(i<0||(uint64_t)i>=fa_length(s))return ({r}){{.error=lt_s("array index",11)}};
 return ({r}){{.ok=true,.value=fa_read_{t}(s,(size_t)i)}};}}""")
        if ('count_of',t) in em.array_ops:
            lines.append(f'static inline I fa_count_of_{t}({a} a){{return (I)fa_length(a.m___g_storage);}}')
        if ('append_all',t) in em.array_ops:
            lines.append(f"""static I fa_append_all_{t}({vec} *v,{a} a){{
 S s=a.m___g_storage;size_t n=fa_length(s);for(size_t i=0;i<n;i++)lt_vec_push_{t}(v,fa_read_{t}(s,i));return (I)n;}}""")
    return '\n'.join(lines)

def index_paths(text):
    """Keep old translation units unchanged when no array schema is requested."""
    old="lt_buffer_byte(&b,'.');tj_msg(&b,j->path[i]);"
    field='const char *path[64];'
    if old not in text or field not in text:raise RuntimeError('unexpected JSON path layout')
    return text.replace(field,field+'size_t index[64],packed,staged;').replace(old,
        "if(j->path[i]){"+old+"}else{lt_buffer_byte(&b,'[');lt_buffer_integer(&b,(I)j->index[i]);lt_buffer_byte(&b,']');}")

def decoder(t,types,planned=False,small=False,freezing=False):
    e=inner(t);ct=types[e]
    decl=(f'{ct} local[4],*items=local;' if small else f'{ct} *items=NULL;')
    grow=('''if(cap==4){
    items=lt_alloc(top*sizeof(*items));memcpy(items,local,sizeof local);
   }else if(cap)items=lt_resize(items,top,sizeof(*items));''' if small else 'items=lt_resize(items,top,sizeof(*items));')
    release='if(cap>4)lt_release(items);' if small else 'lt_release(items);'
    begin=finish=''
    extra=',false' if freezing else ''
    pack=f'fa_pack_{e}(&out->m___g_storage,items,n,FA_LIMIT-j->packed{extra})'
    if planned:
        begin='j->arrays++;'
        finish='if(!--j->arrays)tj_reset(j);'
        pack=f'tj_pack_{e}(j,&out->m___g_storage,items,n)'
    yield f"""
 {begin}JDParser *p=&j->p;
 if(!jd_take(p,'['))return tj_bad(j,"expected array");
 {decl}size_t n=0,cap=0;
 jd_ws(p);if(!jd_take(p,']'))for(;;){{
  j->path[j->depth]=NULL;j->index[j->depth++]=n;
  if(n==FA_COUNT)return tj_bad(j,"array limit exceeded");
  if(n==cap){{
   size_t top=cap?2*cap:4;
   if(top-cap>(FA_LIMIT-j->staged)/sizeof(*items))return tj_bad(j,"array staging limit exceeded");
   j->staged+=(top-cap)*sizeof(*items);
   {grow}cap=top;
  }}
  if(!tj_get_{e}(j,&items[n]))return false;
  n++;j->depth--;jd_ws(p);if(jd_take(p,']'))break;
  if(!jd_take(p,','))return tj_bad(j,"expected comma or end of array");
  jd_ws(p);
 }}
 if(!{pack})return tj_bad(j,"packed array limit exceeded");
 j->packed+=out->m___g_storage.n;
 {finish}j->staged-=cap*sizeof(*items);{release}return true;}}"""

def encoder(t,types):
    e=inner(t);ct=types[e]
    yield f"""
 S s=in->m___g_storage;size_t n=fa_length(s);
 if(!jd_char(b,'['))return false;
 for(size_t i=0;i<n;i++){{
  {ct} x=fa_read_{e}(s,i);
  if((i&&!jd_char(b,','))||!tj_put_{e}(b,&x))return false;
 }}
 return jd_char(b,']');}}"""
