"""Commit complete array values only after validating the document."""
import frozen_arrays as arrays

def has_array(em,t):
    return arrays.is_array(t) or any(has_array(em,x) for x in em.records.get(t,{}).values())

def publish(em,t,path):
    if arrays.is_array(t):
        yield f'{path}.m___g_storage=tj_publish(&tmp,{path}.m___g_storage);'
    elif t=='str':
        yield f'{path}=lt_copy_in(tmp.parent,{path});'
    else:
        for key,child in em.records.get(t,{}).items():
            yield from publish(em,child,path+'.m_'+key)

# Only outermost decoded array storage qualifies. A string may refer to
# input bytes, an interior substring or a scanner scratch buffer. Never
# transfer those, array elements, empty values, reused cells or user data.
TRANSFER=r"""
static S tj_publish(Region *tmp,S s){
 /* Keep the runtime's small string slab policy. A complete large array
    already has an exclusive dedicated Block in this exact scratch region. */
 if(s.n<=16384)return lt_copy_in(tmp->parent,s);
 Block *b=(Block *)(void *)s.p-1;Region *owner=tmp->parent;
 if(!owner||b->h.owner!=tmp||b->h.drop)lt_panic("invalid JSON array owner");
 if(b->h.prev)b->h.prev->h.next=b->h.next;else tmp->head=b->h.next;
 if(b->h.next)b->h.next->h.prev=b->h.prev;
 b->h.owner=owner;b->h.next=owner->head;b->h.prev=NULL;
 if(owner->head)owner->head->h.prev=b;
 owner->head=b;return s;
}
"""

def needed(em):
    # A single concrete array type can also appear at document root.
    # Use one decoder for it; the live array nesting controls publication.
    out=set()
    def walk(t,enclosed):
        if arrays.is_array(t):
            e=arrays.inner(t)
            if enclosed or has_array(em,e):out.add(t)
            walk(e,True)
        else:
            for child in em.records.get(t,{}).values():walk(child,enclosed)
    for op,t in em.json_ops:
        if op in ('json_decode','json_append'):walk(t,False)
    return out

POOL=r"""
typedef struct TJPage {struct TJPage *prev;size_t room;unsigned char bytes[];} TJPage;
"""
HELPERS=r"""
/* Only private, unfinished arrays can point into this pool. Each span is at
   most the already charged packed size. Keep one small page across siblings. */
static unsigned char *tj_span(TJ *j,size_t n){
 TJPage *p=j->page;
 if(!p||n>p->room){
  size_t cap=n<16384?16384:n;
  TJPage *next=lt_alloc(sizeof(TJPage)+cap);
  next->room=cap;next->prev=p;j->page=p=next;
  if(!p->prev&&cap==16384)j->spare=p;
 }
 p->room-=n;return p->bytes+p->room;
}
static void tj_reset(TJ *j){
 while(j->page!=j->spare){TJPage *p=j->page;j->page=p->prev;lt_release(p);}
 if(j->spare)j->spare->room=16384;
}
#define TJ_PENDING UINT32_C(0x80000000)
"""
def with_pool(text):
    old='JDParser p;'
    if text.count(old)!=1:raise RuntimeError('unexpected JSON parser state')
    return POOL+text.replace(old,old+'TJPage *page,*spare;size_t arrays;')+HELPERS

def leaves(em,t,path=''):
    if arrays.is_array(t):yield t,path+'.m___g_storage'
    elif t in em.records:
        for n,child in em.records[t].items():
            yield from leaves(em,child,path+'.m_'+n)
    else:yield t,path

def decoder(em,t,types):
    e=arrays.inner(t);ct=types[e]
    slots=list(leaves(em,e))
    width=[];measure=[];write=[]
    for kind,path in slots:
        v='x'+path
        if kind=='str' or arrays.is_array(kind):
            width.append('8')
            measure.append(f'if({v}.n>budget-total)return false;total+={v}.n;')
            if kind=='str':write.append(f'fa_string_write(p,at,&h,{v});')
            else:
                child=arrays.inner(kind)
                write.append(f"""{{
 uint32_t off=(uint32_t)*at,len=(uint32_t){v}.n;
 memcpy(h,&off,4);memcpy(h+4,&len,4);h+=8;
 if(len)tj_emit_{child}(p+off,{v});
 *at+=len;}}""")
        else:
            w='sizeof('+types[kind]+')';width.append(w)
            write.append(f'memcpy(h,&{v},{w});h+={w};')
    step='+'.join(width)
    sizing=('for(size_t i=0;i<n;i++){const '+ct+' x=items[i];'+''.join(measure)+'}') if measure else ''
    # Unaligned private spans hold either a finished child or a tagged count
    # and a shallow copy of the typed items. The latter may refer only to
    # the live input, scanner scratch or earlier, stable pool spans.
    delayed=f"""
 if(j->arrays>1 && n<=(total-4)/sizeof(*items)){{
  unsigned char *raw=tj_span(j,4+n*sizeof(*items));
  count|=TJ_PENDING;memcpy(raw,&count,4);memcpy(raw+4,items,n*sizeof(*items));
  *out=(S){{raw,total}};return true;
 }}""" if measure else ''
    replay=f"""
 uint32_t count;memcpy(&count,s.p,4);
 if(count&TJ_PENDING){{
  count&=~TJ_PENDING;memcpy(p,&count,4);size_t at=4+(size_t)count*({step});
  for(size_t i=0;i<count;i++){{
   {ct} x;memcpy(&x,s.p+4+i*sizeof(x),sizeof(x));
   tj_write_{e}(p,p+4+i*({step}),&at,x);
  }}
  return;
 }}""" if measure else ''
    functions=f"""
static inline void tj_write_{e}(unsigned char *p,unsigned char *h,size_t *at,{ct} x){{
 {''.join(write)}
}}
static void tj_emit_{e}(unsigned char *p,S s){{
 {replay}
 memcpy(p,s.p,s.n);
}}
static bool tj_pack_{e}(TJ *j,S *out,const {ct} *items,size_t n){{
 if(!n){{*out=lt_s("",0);return true;}}
 const size_t width={step};size_t budget=FA_LIMIT-j->packed;
 if(budget<4||n>FA_COUNT||n>(budget-4)/width)return false;
 size_t total=4+n*width;{sizing}
 uint32_t count=(uint32_t)n;
 {delayed}
 unsigned char *p=j->arrays>1?tj_span(j,total):lt_alloc(total);
 size_t at=4+n*width;memcpy(p,&count,4);
 for(size_t i=0;i<n;i++)tj_write_{e}(p,p+4+i*width,&at,items[i]);
 *out=(S){{p,total}};return true;
}}
static bool tj_get_{t}(TJ *j,{types[t]} *out){{"""
    return functions+''.join(arrays.decoder(t,types,True,len(slots)<=8))
