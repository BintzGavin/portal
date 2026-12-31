/* Immutable storage in the currently active thread's region chain.
   Never read through a guessed header, store a borrowed address, or
   move a region allocation to a shorter-lived owner. */
#if defined(__linux__) && defined(__x86_64__) && defined(UINTPTR_MAX) && !defined(PORTAL_COPY_VALUES)
#define LT_SLAB_VIEWS 1
#endif
static S lt_value_in(Region *dest,S s){
#ifdef LT_SLAB_VIEWS
 if(s.n<256)return lt_copy_in(dest,s);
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
    owned->next=dest->strings;dest->strings=owned;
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
  *chunk=(StringChunk){.next=lt_region->strings,.used=n,.cap=n};
  lt_region->strings=chunk;LT_BLOCK_ADD();
  return chunk->bytes;
 }
#endif
 return lt_alloc(n);
}
