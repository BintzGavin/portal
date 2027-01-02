/* Fixed-capacity, region-owned byte FIFO. No exposed interior views,
   automatic growth, I/O or cross-thread synchronization. */
typedef struct {size_t cap,n,head;unsigned char bytes[];} LTByteRing;
static bool lt_byte_ring_error(S *err,const char *msg,size_t n){*err=lt_s(msg,n);return false;}
#define LT_RING_ERROR(err,msg) lt_byte_ring_error(err,msg,sizeof(msg)-1)
static bool lt_byte_ring_new(I capacity,LTByteRing **out,S *err){
 if(capacity<1||capacity>1048576)return LT_RING_ERROR(err,"byte ring capacity");
 size_t cap=(size_t)capacity;
 LTByteRing *q=lt_alloc(sizeof(*q)+cap);*q=(LTByteRing){.cap=cap};*out=q;return true;
}
static I lt_byte_ring_length(LTByteRing *q){return (I)q->n;}
static I lt_byte_ring_space(LTByteRing *q){return (I)(q->cap-q->n);}
static inline size_t lt_byte_ring_index(LTByteRing *q,size_t pos){
 size_t i=q->head+pos;return i>=q->cap?i-q->cap:i;
}
static bool lt_byte_ring_append(LTByteRing *q,S in,I *out,S *err){
 if(in.n>q->cap-q->n)return LT_RING_ERROR(err,"byte ring full");
 if(in.n){
  size_t pos=lt_byte_ring_index(q,q->n),a=q->cap-pos;
  if(a>in.n)a=in.n;
  memcpy(q->bytes+pos,in.p,a);
  if(in.n>a)memcpy(q->bytes,in.p+a,in.n-a);
  q->n+=in.n;
 }
 *out=(I)in.n;return true;
}
static inline void lt_byte_ring_advance(LTByteRing *q,size_t n){
 q->head=lt_byte_ring_index(q,n);q->n-=n;if(!q->n)q->head=0;
}
static bool lt_byte_ring_peek(LTByteRing *q,I count,S *out,S *err){
 if(count<0||(uint64_t)count>q->n)return LT_RING_ERROR(err,"byte ring bounds");
 size_t n=(size_t)count;
 if(!n){*out=lt_s("",0);return true;}
 unsigned char *p=lt_alloc(n);size_t a=q->cap-q->head;if(a>n)a=n;
 memcpy(p,q->bytes+q->head,a);if(n>a)memcpy(p+a,q->bytes,n-a);
 *out=(S){p,n};return true;
}
static bool lt_byte_ring_take(LTByteRing *q,I count,S *out,S *err){
 if(!lt_byte_ring_peek(q,count,out,err))return false;
 lt_byte_ring_advance(q,(size_t)count);return true;
}
static bool lt_byte_ring_discard(LTByteRing *q,I count,I *out,S *err){
 if(count<0||(uint64_t)count>q->n)return LT_RING_ERROR(err,"byte ring bounds");
 lt_byte_ring_advance(q,(size_t)count);*out=count;return true;
}
static bool lt_byte_ring_byte(LTByteRing *q,I index,I *out,S *err){
 if(index<0||(uint64_t)index>=q->n)return LT_RING_ERROR(err,"byte ring bounds");
 *out=q->bytes[lt_byte_ring_index(q,(size_t)index)];return true;
}
static bool lt_byte_ring_find(LTByteRing *q,I byte,I start,I *out,S *err){
 if(byte<0||byte>255)return LT_RING_ERROR(err,"byte ring byte");
 if(start<0||(uint64_t)start>q->n)return LT_RING_ERROR(err,"byte ring bounds");
 size_t n=q->n-(size_t)start;if(!n){*out=(I)q->n;return true;}
 size_t pos=lt_byte_ring_index(q,(size_t)start),a=q->cap-pos;if(a>n)a=n;
 const unsigned char *hit=memchr(q->bytes+pos,(int)byte,a);
 if(hit){*out=start+(I)(hit-(q->bytes+pos));return true;}
 if(n>a){hit=memchr(q->bytes,(int)byte,n-a);if(hit){*out=start+(I)a+(I)(hit-q->bytes);return true;}}
 *out=(I)q->n;return true;
}
#undef LT_RING_ERROR
