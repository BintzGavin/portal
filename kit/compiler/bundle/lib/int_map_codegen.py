"""Concrete signed i64 keys with existing typed-map owning payload policy."""
from map_storage import emit_policy

PREFIX='__g_imap<'
NAME='__g_imap_new'
def integer(t):
    return t.startswith(PREFIX) and t.endswith('>')
def value(t):
    return t[len(PREFIX):-1]
def typed(t):
    return PREFIX+t+'>'
def parse(key,element,Error):
    if key=='str':return 'map<'+element+'>'
    if key=='i64':return typed(element)
    raise Error('map key type must be concrete str or i64')

def emit(e,ct,copy,paths,erasable,ordered=False,unordered=False,identity=None):
    storage,assign,observe,drop=emit_policy(paths,erasable,copy)
    n,v,f=identity or ('GIntMap_'+e,'GIntEntry_'+e,'lt_gimap_')
    fields=" I *ordered; size_t ordered_c; bool ordered_valid;" if ordered else ""
    invalidate="m->ordered_valid=false;" if ordered else ""
    code=[
     f'typedef struct {{ I key; {ct} value; {storage} }} {v};',
     f'typedef struct {{ {v} *p; unsigned char *used; size_t n,c; Region *owner;{fields} }} {n};',
     f'static {n} *{f}new_{e}(void){{{n} *m=lt_alloc(sizeof(*m));*m=({n}){{.owner=lt_region}};return m;}}',
     f'static size_t {f}slot_{e}({v} *p,unsigned char *used,size_t c,I key){{size_t i=(size_t)lt_imap_hash(key)&(c-1);while(used[i]&&p[i].key!=key)i=(i+1)&(c-1);return i;}}',
     f'static void {f}grow_{e}({n} *m){{size_t c=lt_grow(m->c);if(c>SIZE_MAX/sizeof({v}))lt_panic("map overflow");{v} *p=lt_alloc_in(m->owner,c*sizeof({v}));unsigned char *used=lt_alloc_in(m->owner,c);memset(used,0,c);for(size_t i=0;i<m->c;i++)if(m->used[i]){{size_t j={f}slot_{e}(p,used,c,m->p[i].key);p[j]=m->p[i];used[j]=1;}}lt_release(m->p);lt_release(m->used);m->p=p;m->used=used;m->c=c;}}',
     f'static {v} *{f}entry_{e}({n} *m,I key,bool *present){{if(!m->c){f}grow_{e}(m);size_t i={f}slot_{e}(m->p,m->used,m->c,key);*present=m->used[i]!=0;if(!*present){{if(m->n>=m->c-m->c/4){{{f}grow_{e}(m);i={f}slot_{e}(m->p,m->used,m->c,key);}}m->p[i]=({v}){{.key=key}};m->used[i]=1;m->n++;{invalidate}}}return &m->p[i];}}',
     f'static void {f}assign_{e}({n} *m,{v} *p,{ct} x,bool first){{{assign}p->value=x;}}',
     f'static void {f}store_{e}({n} *m,I k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);{f}assign_{e}(m,p,x,!present);}}',
     f'static bool {f}add_{e}({n} *m,I k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);if(present)return false;{f}assign_{e}(m,p,x,true);return true;}}',
     f'static bool {f}find_{e}({n} *m,I k,{ct} *x){{if(!m->c)return false;size_t i={f}slot_{e}(m->p,m->used,m->c,k);if(!m->used[i])return false;*x=m->p[i].value;{observe}return true;}}',
     f'static bool {f}erase_{e}({n} *m,I k){{if(!m->c)return false;size_t mask=m->c-1,h={f}slot_{e}(m->p,m->used,m->c,k);if(!m->used[h])return false;{invalidate}{drop}m->n--;for(size_t j=(h+1)&mask;m->used[j];j=(j+1)&mask){{size_t home=(size_t)lt_imap_hash(m->p[j].key)&mask;if(((j-home)&mask)>((h-home)&mask)){{m->p[h]=m->p[j];h=j;}}}}m->used[h]=0;m->p[h]=({v}){{0}};return true;}}',
     f'static I {f}length_{e}({n} *m){{if(m->n>INT64_MAX)lt_panic("map too large");return (I)m->n;}}',
     f'static GVec_i64 *{f}keys_{e}({n} *m){{GVec_i64 *v=lt_vec_new_i64();for(size_t i=0;i<m->c;i++)if(m->used[i])lt_vec_push_i64(v,m->p[i].key);if(v->n>1)qsort(v->p,v->n,sizeof(I),lt_imap_order);return v;}}',
    ]
    if ordered:
        code.extend([
         f'static void {f}ordered_{e}({n} *m){{if(m->ordered_valid)return;if(m->n>m->ordered_c){{if(m->n>SIZE_MAX/sizeof(I))lt_panic("map order overflow");I *next=lt_alloc_in(m->owner,m->n*sizeof(I));lt_release(m->ordered);m->ordered=next;m->ordered_c=m->n;}}size_t j=0;for(size_t i=0;i<m->c;i++)if(m->used[i])m->ordered[j++]=m->p[i].key;if(j!=m->n)lt_panic("map order invariant");if(j>1)qsort(m->ordered,j,sizeof(I),lt_imap_order);m->ordered_valid=true;}}',
         f'static size_t {f}bound_{e}({n} *m,I key){{size_t lo=0,hi=m->n;while(lo<hi){{size_t mid=lo+(hi-lo)/2;if(m->ordered[mid]<key)lo=mid+1;else hi=mid;}}return lo;}}',
         f'static GVec_i64 *{f}range_{e}({n} *m,I low,I high){{GVec_i64 *v=lt_vec_new_i64();if(!m->n||low>=high)return v;{f}ordered_{e}(m);size_t lo={f}bound_{e}(m,low),hi={f}bound_{e}(m,high);for(size_t i=lo;i<hi;i++)lt_vec_push_i64(v,m->ordered[i]);return v;}}',
        ])
    if unordered:
        code.append(f'static GVec_i64 *{f}keys_unordered_{e}({n} *m){{GVec_i64 *v=lt_vec_new_i64();if(m->n){{v->p=lt_resize_in(v->owner,NULL,m->n,sizeof(I));v->c=m->n;}}for(size_t i=0;i<m->c;i++)if(m->used[i])lt_vec_push_i64(v,m->p[i].key);return v;}}')
    return code
