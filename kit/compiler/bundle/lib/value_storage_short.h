/* Immutable storage in the currently active thread's region chain.
   Never read through a guessed header, store a borrowed address, or
   move a region allocation to a shorter-lived owner. */
#if defined(__linux__) && defined(__x86_64__) && defined(UINTPTR_MAX) && !defined(PORTAL_COPY_VALUES)
#define LT_SLAB_VIEWS 1
#endif
/* Only return a short immutable span if the actual owner already
   outlives the destination. Never touch a guessed object header. */
#ifdef LT_SLAB_VIEWS
static inline bool lt_short_stable(Region *dest,S s){
 if(!s.n)return false;
 uintptr_t p=(uintptr_t)s.p;
 unsigned regions=4,probes=8;
 for(Region *r=dest;r&&regions&&probes;r=r->parent,--regions){
  StringChunk *head=r->strings;
  if(!head||p<head->range_low||p>head->range_high||s.n>head->range_high-p)continue;
  for(StringChunk *c=head;c&&probes;c=c->next,--probes){
   if(s.n>c->used)continue;
   uintptr_t base=(uintptr_t)c->bytes;
   if(p>=base&&p-base<=c->used-s.n)return true;
  }
 }
 return false;
}
#endif
static S lt_value_in(Region *dest,S s){
#ifdef LT_SLAB_VIEWS
 if(s.n<256){if(lt_short_stable(dest,s))return s;return lt_copy_in(dest,s);}
 /* Inspect at most one chunk per 256 bytes and no more than 64 chunks
    across up to eight regions. A miss just uses the existing deep copy. */
 size_t probes=s.n/256;
 if(probes>64)probes=64;
 unsigned levels=8;
 bool past_dest=false;
 StringChunk **source=NULL;
 for(Region *r=lt_region;r&&levels;r=r->parent,--levels){
  if(r==dest){
   past_dest=true;
   if(source){
    StringChunk *owned=*source;
    *source=owned->next;
    lt_string_link(dest,owned);
    return s;
   }
  }
  if(source)continue;
  for(StringChunk **slot=&r->strings;*slot&&probes;slot=&(*slot)->next){
   --probes;StringChunk *c=*slot;
   if(c->used<s.n)continue;
   if(past_dest){
    uintptr_t p=(uintptr_t)s.p,base=(uintptr_t)c->bytes;
    if(p>=base && p-base<=c->used-s.n)return s;
   }else if(c->bytes==s.p && c->used==s.n && c->cap==s.n){
    /* Confirm dest is actually an active ancestor before unlinking. */
    source=slot;break;
   }
  }
  if(!source&&!probes)break;
 }
#endif
 return lt_copy_in(dest,s);
}
/* freeze constructs a self-contained immutable value. Only dedicated
   snapshots use independent slabs. Parser scratch keeps its Block ABI. */
static unsigned char *lt_frozen_space(size_t n){
#ifdef LT_SLAB_VIEWS
 if(n>16384){
  if(n>SIZE_MAX-sizeof(StringChunk))lt_panic("allocation overflow");
  StringChunk *chunk=malloc(sizeof(*chunk)+n);
  if(!chunk)lt_panic("out of memory");
  *chunk=(StringChunk){.used=n,.cap=n};
  lt_string_link(lt_region,chunk);LT_BLOCK_ADD();
  return chunk->bytes;
 }
#endif
 return lt_alloc(n);
}
