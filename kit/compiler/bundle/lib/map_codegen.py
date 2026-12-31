"""Typed string-key maps with arena-owned keys and values.
No arbitrary hash callbacks or borrowed entry pointers in source.
"""
from map_storage import emit_policy

def emit(e,ct,copy,paths,erasable):
 storage,assign,observe,drop=emit_policy(paths,erasable,copy)
 key='lt_map_key' if erasable else 'lt_copy_in'
 release='lt_release((void *)m->p[h].key.p);' if erasable else ''

 n='GMap_'+e;v='GEntry_'+e;f='lt_gmap_'
 return [
 f'typedef struct {{ S key; {ct} value; {storage} }} {v};',
 f'typedef struct {{ {v} *p; size_t n,c; Region *owner; }} {n};',
 f'static {n} *{f}new_{e}(void){{{n} *m=lt_alloc(sizeof(*m));*m=({n}){{.owner=lt_region}};return m;}}',
 f'static size_t {f}slot_{e}({v} *p,size_t c,S key){{size_t i=(size_t)lt_hash(key)&(c-1);while(p[i].key.p&&!lt_eq(p[i].key,key))i=(i+1)&(c-1);return i;}}',
 f'static void {f}grow_{e}({n} *m){{size_t c=lt_grow(m->c);if(c>SIZE_MAX/sizeof({v}))lt_panic("map overflow");{v} *p=lt_alloc_in(m->owner,c*sizeof({v}));memset(p,0,c*sizeof({v}));for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)p[{f}slot_{e}(p,c,m->p[i].key)]=m->p[i];lt_release(m->p);m->p=p;m->c=c;}}',
 f'static {v} *{f}entry_{e}({n} *m,S key,bool *present){{if(!m->c){f}grow_{e}(m);size_t i={f}slot_{e}(m->p,m->c,key);*present=m->p[i].key.p!=NULL;if(!*present){{if(m->n>=m->c-m->c/4){{{f}grow_{e}(m);i={f}slot_{e}(m->p,m->c,key);}}m->p[i].key={key}(m->owner,key);m->n++;}}return &m->p[i];}}',
 f'static void {f}assign_{e}({n} *m,{v} *p,{ct} x,bool first){{{assign}p->value=x;}}',
 f'static void {f}store_{e}({n} *m,S k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);{f}assign_{e}(m,p,x,!present);}}',
 f'static bool {f}add_{e}({n} *m,S k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);if(present)return false;{f}assign_{e}(m,p,x,true);return true;}}',
 f'static bool {f}find_{e}({n} *m,S k,{ct} *x){{if(!m->c)return false;size_t i={f}slot_{e}(m->p,m->c,k);if(!m->p[i].key.p)return false;*x=m->p[i].value;{observe}return true;}}',
 f'static bool {f}erase_{e}({n} *m,S k){{if(!m->c)return false;size_t mask=m->c-1,h={f}slot_{e}(m->p,m->c,k);if(!m->p[h].key.p)return false;{drop}{release}m->n--;for(size_t j=(h+1)&mask;m->p[j].key.p;j=(j+1)&mask){{size_t home=(size_t)lt_hash(m->p[j].key)&mask;if(((j-home)&mask)>((h-home)&mask)){{m->p[h]=m->p[j];h=j;}}}}m->p[h]=({v}){{0}};return true;}}',
 f'static I {f}length_{e}({n} *m){{if(m->n>INT64_MAX)lt_panic("map too large");return (I)m->n;}}',
 f'static GVec_str *{f}keys_{e}({n} *m){{GVec_str *v=lt_vec_new_str();for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)lt_vec_push_str(v,m->p[i].key);if(v->n>1)qsort(v->p,v->n,sizeof(S),lt_sort_cmp);return v;}}',
 ]
