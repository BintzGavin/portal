
typedef struct PCNode PCNode;
typedef enum { PC_I, PC_F, PC_B, PC_S, PC_E, PC_V } PCKind;
typedef struct PCFrozenI64 PCFrozenI64;
typedef struct { PCKind kind; union { I i; F f; bool b; S s; PCNode *e; PCFrozenI64 *v; } as; } PCField;
struct PCNode { Region *owner; PCNode *forward; size_t n,cap; PCField fields[]; };
#ifdef PC_MEASURE
static size_t pc_allocated_nodes,pc_allocated_bytes,pc_promoted_nodes;
#endif
static bool pc_ancestor(Region *maybe,Region *child){for(;child;child=child->parent)if(child==maybe)return true;return false;}
/* Immutable typed vector: mutable builder storage is never retained.
   Payload is copied once at freeze and only when escaping to an ancestor;
   repeated closure decoding and sharing are O(1), with no payload copies.
   Forwarding metadata does not alter the immutable numeric payload. */
struct PCFrozenI64 { Region *owner; PCFrozenI64 *forward; size_t n; I values[]; };
#ifdef PC_MEASURE
static size_t pc_frozen_allocations,pc_frozen_bytes,pc_frozen_promotions;
#endif
static PCFrozenI64 *pc_frozen_new(Region *r,const I *values,size_t n){
 if(!n)return NULL;
 if(n>INT64_MAX || n>(SIZE_MAX-sizeof(PCFrozenI64))/sizeof(I))lt_panic("frozen vector size");
 size_t bytes=sizeof(PCFrozenI64)+n*sizeof(I);
 PCFrozenI64 *v=lt_alloc_in(r,bytes);v->owner=r;v->forward=NULL;v->n=n;
 memcpy(v->values,values,n*sizeof(I));
 #ifdef PC_MEASURE
 pc_frozen_allocations++;pc_frozen_bytes+=bytes;
 #endif
 return v;
}
static PCFrozenI64 *pc_frozen_promote(Region *dest,PCFrozenI64 *v){
 if(!v||pc_ancestor(v->owner,dest))return v;
 if(!pc_ancestor(dest,v->owner))lt_panic("unrelated frozen vector region");
 if(v->forward){PCFrozenI64 *q=pc_frozen_promote(dest,v->forward);v->forward=q;return q;}
 PCFrozenI64 *q=pc_frozen_new(dest,v->values,v->n);v->forward=q;
 #ifdef PC_MEASURE
 pc_frozen_promotions++;
 #endif
 return q;
}
static PCFrozenI64 *lt_frozen_i64_empty(void){return NULL;}
static I lt_frozen_i64_get(PCFrozenI64 *v,I i){
 if(!v||i<0||(uint64_t)i>=v->n)lt_panic("frozen vector index");
 return v->values[i];
}
static I lt_frozen_i64_length(PCFrozenI64 *v){return v?(I)v->n:0;}
static PCNode *pc_new_at(Region *r,size_t n){
 if(n>(SIZE_MAX-sizeof(PCNode))/sizeof(PCField))lt_panic("callable size");
 size_t bytes=sizeof(PCNode)+n*sizeof(PCField);
 PCNode *p=lt_alloc_in(r,bytes);p->owner=r;p->forward=NULL;p->n=0;p->cap=n;
 #ifdef PC_MEASURE
 pc_allocated_nodes++;pc_allocated_bytes+=bytes;
 #endif
 return p;
}
static PCNode *lt___pc_promote(Region *dest,PCNode *p){
 if(!p||pc_ancestor(p->owner,dest))return p;
 if(!pc_ancestor(dest,p->owner))lt_panic("unrelated callable region");
 // A forwarding link always points to an ancestor of its source. It cannot dangle while the source lives.
 if(p->forward){
   PCNode *q=lt___pc_promote(dest,p->forward);
   p->forward=q;
   return q;
 }
 PCNode *q=pc_new_at(dest,p->n);q->n=p->n;p->forward=q;
 #ifdef PC_MEASURE
 pc_promoted_nodes++;
 #endif
 for(size_t i=0;i<p->n;i++){
  q->fields[i]=p->fields[i];
  if(q->fields[i].kind==PC_S)q->fields[i].as.s=lt_copy_in(dest,q->fields[i].as.s);
  else if(q->fields[i].kind==PC_E)q->fields[i].as.e=lt___pc_promote(dest,q->fields[i].as.e);
  else if(q->fields[i].kind==PC_V)q->fields[i].as.v=pc_frozen_promote(dest,q->fields[i].as.v);
 }
 return q;
}
static PCNode *lt___pc_new(I n){if(n<0)lt_panic("invalid callable size");return pc_new_at(lt_region,(size_t)n);}
static PCNode *lt___pc_empty(void){return NULL;}
static void pc_put(PCNode *p,PCField f){if(!p||p->n>=p->cap)lt_panic("invalid callable put");p->fields[p->n++]=f;}
static void lt___pc_put_i64(PCNode *p,I v){pc_put(p,(PCField){.kind=PC_I,.as.i=v});}
static void lt___pc_put_f64(PCNode *p,F v){pc_put(p,(PCField){.kind=PC_F,.as.f=v});}
static void lt___pc_put_bool(PCNode *p,bool v){pc_put(p,(PCField){.kind=PC_B,.as.b=v});}
static void lt___pc_put_str(PCNode *p,S v){pc_put(p,(PCField){.kind=PC_S,.as.s=lt_copy_in(p->owner,v)});}
static void lt___pc_put_env(PCNode *p,PCNode *v){pc_put(p,(PCField){.kind=PC_E,.as.e=lt___pc_promote(p->owner,v)});}
static void lt___pc_put_frozen_i64(PCNode *p,PCFrozenI64 *v){pc_put(p,(PCField){.kind=PC_V,.as.v=pc_frozen_promote(p->owner,v)});}
static PCField pc_get(PCNode *p,I i,PCKind kind){
 if(!p||i<0||(uint64_t)i>=p->n||p->fields[i].kind!=kind)lt_panic("invalid callable capture");
 return p->fields[i];
}
static I lt___pc_get_i64(PCNode *p,I i){return pc_get(p,i,PC_I).as.i;}
static F lt___pc_get_f64(PCNode *p,I i){return pc_get(p,i,PC_F).as.f;}
static bool lt___pc_get_bool(PCNode *p,I i){return pc_get(p,i,PC_B).as.b;}
static S lt___pc_get_str(PCNode *p,I i){return pc_get(p,i,PC_S).as.s;}
static PCNode *lt___pc_get_env(PCNode *p,I i){return pc_get(p,i,PC_E).as.e;}

static I lt___pc_len_env(PCNode *p){if(!p||p->n>INT64_MAX)lt_panic("invalid callable vector snapshot");return (I)p->n;}

static PCFrozenI64 *lt___pc_get_frozen_i64(PCNode *p,I i){return pc_get(p,i,PC_V).as.v;}
