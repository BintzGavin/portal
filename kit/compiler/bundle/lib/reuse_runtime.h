/* A cell owns a packed immutable copy of all text fields. The optional
   observer is an arena generation, never a pointer to an expired frame. */
typedef struct LTCell {
 size_t capacity;
#ifdef LT_CELL_BORROW
 uint64_t observer;
#endif
 unsigned char bytes[];
} LTCell;

static void lt_cell_move(void *raw, Region *dest) {
 if(!raw)return;
 Block *b=(Block*)raw-1;
 Region *from=b->h.owner;
 if(from==dest)return;
 if(b->h.drop)lt_panic("invalid cell block");
 if(b->h.prev)b->h.prev->h.next=b->h.next;else from->head=b->h.next;
 if(b->h.next)b->h.next->h.prev=b->h.prev;
 b->h.owner=dest;b->h.prev=NULL;b->h.next=dest->head;
 if(dest->head)dest->head->h.prev=b;
 dest->head=b;
}

#ifdef LT_CELL_BORROW
static Region *lt_cell_reader(LTCell *cell) {
 uint64_t id=cell->observer;
 if(!id)return NULL;
 if(id==UINT64_MAX)return &lt_root;
 for(Region *r=lt_region;r && r!=&lt_root;r=r->parent)
  if(r->generation==id)return r;
 return NULL;
}

static void lt_cell_observe(LTCell *cell) {
 if(!lt_cell_reader(cell))
  cell->observer=lt_region==&lt_root?UINT64_MAX:lt_region->generation;
}

/* Remove the vector's reference. The oldest active observing region now
   owns the allocation and reclaims it in the ordinary teardown path. */
static void lt_cell_retire(LTCell **slot, Region *reader) {
 if(!reader)lt_panic("unobserved removal");
 lt_cell_move(*slot,reader);
 *slot=NULL;
}
#endif

static void lt_cell_count(size_t *size,S value) {
 if(value.n>SIZE_MAX-*size)lt_panic("vector text overflow");
 *size+=value.n;
}

static unsigned char *lt_cell_storage(Region *owner,LTCell **slot,size_t size) {
#ifdef LT_CELL_BORROW
 if(*slot){
  Region *reader=lt_cell_reader(*slot);
  if(reader)lt_cell_retire(slot,reader);
 }
#endif
 LTCell *p=*slot;
 if(!p||size>p->capacity||(p->capacity>4096 && size<p->capacity/4)){
  if(size>SIZE_MAX-sizeof(LTCell))lt_panic("vector text overflow");
  p=lt_resize_in(owner,p,1,sizeof(LTCell)+size);
  p->capacity=size;*slot=p;
 }
#ifdef LT_CELL_BORROW
 p->observer=0;
#endif
 return p->bytes;
}

static S lt_cell_write(unsigned char **out,S value) {
 if(!value.n)return lt_s("",0);
 unsigned char *dest=*out;
 memcpy(dest,value.p,value.n);
 *out+=value.n;
 return (S){dest,value.n};
}
