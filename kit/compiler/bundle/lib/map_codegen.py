"""Typed string-key maps with arena-owned keys and values.
No arbitrary hash callbacks or borrowed entry pointers in source.
"""
from map_storage import emit_policy

NAME='map_range_keys'
QUALIFIED='__m_intrinsic_'+NAME
UNORDERED='map_keys_unordered'
QUALIFIED_UNORDERED='__m_intrinsic_'+UNORDERED

def resolve(name,local):
    if name==NAME and name not in local:return QUALIFIED
    if name==UNORDERED and name not in local:return QUALIFIED_UNORDERED

def emit(e,ct,copy,paths,erasable,ordered=False,unordered=False,identity=None):
 storage,assign,observe,drop=emit_policy(paths,erasable,copy)
 key='lt_map_key' if erasable else 'lt_copy_in'
 release='lt_release((void *)m->p[h].key.p);' if erasable else ''

 n,v,f=identity or ('GMap_'+e,'GEntry_'+e,'lt_gmap_')
 range_fields=' S *ordered; size_t ordered_c; bool ordered_valid;' if ordered else ''
 invalidate='m->ordered_valid=false;' if ordered else ''
 code=[
 f'typedef struct {{ S key; {ct} value; {storage} }} {v};',
 f'typedef struct {{ {v} *p; size_t n,c; Region *owner;{range_fields} }} {n};',
 f'static {n} *{f}new_{e}(void){{{n} *m=lt_alloc(sizeof(*m));*m=({n}){{.owner=lt_region}};return m;}}',
 f'static size_t {f}slot_{e}({v} *p,size_t c,S key){{size_t i=(size_t)lt_hash(key)&(c-1);while(p[i].key.p&&!lt_eq(p[i].key,key))i=(i+1)&(c-1);return i;}}',
 f'static void {f}grow_{e}({n} *m){{size_t c=lt_grow(m->c);if(c>SIZE_MAX/sizeof({v}))lt_panic("map overflow");{v} *p=lt_alloc_in(m->owner,c*sizeof({v}));memset(p,0,c*sizeof({v}));for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)p[{f}slot_{e}(p,c,m->p[i].key)]=m->p[i];lt_release(m->p);m->p=p;m->c=c;}}',
 f'static {v} *{f}entry_{e}({n} *m,S key,bool *present){{if(!m->c){f}grow_{e}(m);size_t i={f}slot_{e}(m->p,m->c,key);*present=m->p[i].key.p!=NULL;if(!*present){{if(m->n>=m->c-m->c/4){{{f}grow_{e}(m);i={f}slot_{e}(m->p,m->c,key);}}m->p[i].key={key}(m->owner,key);m->n++;{invalidate}}}return &m->p[i];}}',
 f'static void {f}assign_{e}({n} *m,{v} *p,{ct} x,bool first){{{assign}p->value=x;}}',
 f'static void {f}store_{e}({n} *m,S k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);{f}assign_{e}(m,p,x,!present);}}',
 f'static bool {f}add_{e}({n} *m,S k,{ct} x){{bool present;{v} *p={f}entry_{e}(m,k,&present);if(present)return false;{f}assign_{e}(m,p,x,true);return true;}}',
 f'static bool {f}find_{e}({n} *m,S k,{ct} *x){{if(!m->c)return false;size_t i={f}slot_{e}(m->p,m->c,k);if(!m->p[i].key.p)return false;*x=m->p[i].value;{observe}return true;}}',
 f'static bool {f}erase_{e}({n} *m,S k){{if(!m->c)return false;size_t mask=m->c-1,h={f}slot_{e}(m->p,m->c,k);if(!m->p[h].key.p)return false;{invalidate}{drop}{release}m->n--;for(size_t j=(h+1)&mask;m->p[j].key.p;j=(j+1)&mask){{size_t home=(size_t)lt_hash(m->p[j].key)&mask;if(((j-home)&mask)>((h-home)&mask)){{m->p[h]=m->p[j];h=j;}}}}m->p[h]=({v}){{0}};return true;}}',
 f'static I {f}length_{e}({n} *m){{if(m->n>INT64_MAX)lt_panic("map too large");return (I)m->n;}}',
 f'static GVec_str *{f}keys_{e}({n} *m){{GVec_str *v=lt_vec_new_str();for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)lt_vec_push_str(v,m->p[i].key);if(v->n>1)qsort(v->p,v->n,sizeof(S),lt_sort_cmp);return v;}}',
 ]

 # Optional lazy key-order index. Spans are borrowed internally from live
 # entries; every membership change invalidates before a removed key dies.
 # Existing keys() returns an independent vector and stays byte-identical.
 if ordered:
  code.extend([
   f'static void {f}ordered_{e}({n} *m){{if(m->ordered_valid)return;if(m->n>m->ordered_c){{if(m->n>SIZE_MAX/sizeof(S))lt_panic("map order overflow");S *next=lt_alloc_in(m->owner,m->n*sizeof(S));lt_release(m->ordered);m->ordered=next;m->ordered_c=m->n;}}size_t j=0;for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)m->ordered[j++]=m->p[i].key;if(j!=m->n)lt_panic("map order invariant");if(j>1)qsort(m->ordered,j,sizeof(S),lt_sort_cmp);m->ordered_valid=true;}}',
   f'static size_t {f}bound_{e}({n} *m,S key){{size_t lo=0,hi=m->n;while(lo<hi){{size_t mid=lo+(hi-lo)/2;if(lt_cmp(m->ordered[mid],key)<0)lo=mid+1;else hi=mid;}}return lo;}}',
   f'static GVec_str *{f}range_{e}({n} *m,S low,S high){{GVec_str *v=lt_vec_new_str();if(!m->n||lt_cmp(low,high)>=0)return v;{f}ordered_{e}(m);size_t lo={f}bound_{e}(m,low),hi={f}bound_{e}(m,high);for(size_t i=lo;i<hi;i++)lt_vec_push_str(v,m->ordered[i]);return v;}}',
  ])
 if unordered:
  code.append(f'static GVec_str *{f}keys_unordered_{e}({n} *m){{GVec_str *v=lt_vec_new_str();if(m->n){{v->p=lt_resize_in(v->owner,NULL,m->n,sizeof(S));v->c=m->n;}}for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)lt_vec_push_str(v,m->p[i].key);return v;}}')
 # Opt-in static ownership proof, only in layouts whose keys are immutable
 # arena bytes. Erasable layouts produce the exact original C.
 if not erasable:
  helper=f'''static GVec_str *{f}snapshot_{e}({n} *m,const S *ordered,size_t count,bool exact){{
 GVec_str *v=lt_vec_new_str();
 if(!count)return v;
 size_t cap=0;
 if(exact)cap=count;else while(cap<count)cap=lt_grow(cap);
 v->p=lt_resize_in(v->owner,NULL,cap,sizeof(S));v->c=cap;
 bool share=false;
 /* m->key bytes have no individual free in this layout; retain only
    immutable spans whose actual arena owner equals/outlives v's. */
 for(Region *r=v->owner;r;r=r->parent)if(r==m->owner){{share=true;break;}}
 if(ordered){{
  for(size_t i=0;i<count;i++){{
   S k=ordered[i];if(share)v->p[v->n++]=k;else lt_vec_push_str(v,k);
  }}
 }}else{{
  for(size_t i=0;i<m->c;i++)if(m->p[i].key.p){{
   S k=m->p[i].key;if(share)v->p[v->n++]=k;else lt_vec_push_str(v,k);
  }}
 }}
 if(v->n!=count)lt_panic("map snapshot invariant");
 return v;
}}'''
  replacements={
   f'{f}keys_{e}':f'static GVec_str *{f}keys_{e}({n} *m){{GVec_str *v={f}snapshot_{e}(m,NULL,m->n,false);if(v->n>1)qsort(v->p,v->n,sizeof(S),lt_sort_cmp);return v;}}',
   f'{f}range_{e}':f'static GVec_str *{f}range_{e}({n} *m,S low,S high){{if(!m->n||lt_cmp(low,high)>=0)return lt_vec_new_str();{f}ordered_{e}(m);size_t lo={f}bound_{e}(m,low),hi={f}bound_{e}(m,high);return {f}snapshot_{e}(m,m->ordered+lo,hi-lo,false);}}',
   f'{f}keys_unordered_{e}':f'static GVec_str *{f}keys_unordered_{e}({n} *m){{return {f}snapshot_{e}(m,NULL,m->n,true);}}'
  }
  emitted=False
  for i,line in enumerate(code):
   for sym,fast in replacements.items():
    if line.startswith('static GVec_str *'+sym+'('):
     prefix=helper+'\n' if not emitted else ''
     code[i]='#ifdef PORTAL_KEY_SNAPSHOT_SHARE\n'+prefix+fast+'\n#else\n'+line+'\n#endif'
     emitted=True
     break
 return code
