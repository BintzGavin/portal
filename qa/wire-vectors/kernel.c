/* Append to actual emitted kernel.portal C after renaming its main. */
#include <assert.h>
#include <time.h>
#include <sys/mman.h>
static double wire_ms(void){
 __asm__ __volatile__("" ::: "memory");
 struct timespec t;assert(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t)==0);
 __asm__ __volatile__("" ::: "memory");
 return (double)t.tv_sec*1000.0+(double)t.tv_nsec/1e6;
}
static void guard(void){
 lt_thread_init();lt_root=(Region){0};lt_region=&lt_root;
 LB *b=lt_buffer_new();lt_buffer_append(b,lt_s("abc",3));
 size_t alloc=lt_alloc_calls,blocks=lt_blocks,cap=b->c;
 unsigned char *ptr=b->p;
 S fake={NULL,SIZE_MAX};
 LTPrimitiveVectorResult_u64 r=lt_wire_read_vector_u64(fake,0,(I)(SIZE_MAX/8),false);
 assert(!r.ok && lt_eq(r.error,lt_s("vector allocation overflow",26)));
 assert(lt_alloc_calls==alloc && lt_blocks==blocks);
 GVec_u64 huge={.p=NULL,.n=(size_t)(INT64_MAX/8)+1,.c=(size_t)(INT64_MAX/8)+1,.owner=lt_region};
 Result_i64 w=lt_wire_buffer_write_vector_u64(b,&huge,false);
 assert(!w.ok && b->p==ptr && b->c==cap && b->n==3 && !memcmp(b->p,"abc",3));
 assert(lt_alloc_calls==alloc && lt_blocks==blocks);
 uint64_t one=UINT64_C(0x0102030405060708);
 GVec_u64 ordinary={.p=&one,.n=1,.c=1,.owner=lt_region};
 LB fake_out={.p=ptr,.n=(size_t)INT64_MAX-3,.c=(size_t)INT64_MAX-3,.owner=lt_region};
 w=lt_wire_buffer_write_vector_u64(&fake_out,&ordinary,false);
 assert(!w.ok && fake_out.p==ptr && fake_out.n==(size_t)INT64_MAX-3 && fake_out.c==(size_t)INT64_MAX-3);
 assert(lt_alloc_calls==alloc && lt_blocks==blocks);
 size_t page=(size_t)sysconf(_SC_PAGESIZE);
 unsigned char *memory=mmap(NULL,page*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 assert(memory!=MAP_FAILED && !mprotect(memory+page,page,PROT_NONE));
 unsigned char *edge=memory+page-17;
 for(unsigned i=0;i<17;i++)edge[i]=(unsigned char)i;
 for(int big=0;big<2;big++){
  LTPrimitiveVectorResult_u64 x=lt_wire_read_vector_u64((S){edge,17},1,2,big!=0);
  assert(x.ok && x.value->n==2);
  assert(x.value->p[0]==(big?UINT64_C(0x0102030405060708):UINT64_C(0x0807060504030201)));
  assert(x.value->p[1]==(big?UINT64_C(0x090a0b0c0d0e0f10):UINT64_C(0x100f0e0d0c0b0a09)));
  alloc=lt_alloc_calls;blocks=lt_blocks;
  x=lt_wire_read_vector_u64((S){edge,17},1,3,big!=0);
  assert(!x.ok && lt_alloc_calls==alloc && lt_blocks==blocks);
 }
 assert(!munmap(memory,page*2));
 lt_arena_end(&lt_root);lt_memory_audit();
 assert(lt_blocks==0&&lt_readers==0);
 puts("{\"guards\":\"pass\",\"live_blocks\":0,\"readers\":0}");
}
static void measure(size_t bytes,int rep,int order){
 size_t n=bytes/2;
 unsigned char *source=malloc(bytes+1);assert(source);
 unsigned char *raw=source+1;
 for(size_t i=0;i<bytes;i++)raw[i]=(unsigned char)(i*37+rep*13);
 lt_thread_init();lt_root=(Region){0};lt_region=&lt_root;
 // Actual decode includes fresh region vector object and allocation.
 // The copy comparator has identical allocation shape but bytewise output
 // verification only; it is bandwidth reference, not endian semantics.
 for(int j=0;j<3;j++){
  int kind=(j+order)%3;Region scope;lt_arena_begin(&scope);
  double begin=wire_ms();GVec_u16 *v;
  if(kind==0){LTPrimitiveVectorResult_u16 r=lt_wire_read_vector_u16((S){source,bytes+1},1,(I)n,false);assert(r.ok);v=r.value;}
  else if(kind==1){v=lt_vec_new_u16();v->p=lt_resize_in(v->owner,NULL,n,sizeof(uint16_t));v->n=v->c=n;memcpy(v->p,raw,bytes);}
  else{LTPrimitiveVectorResult_u16 r=lt_wire_read_vector_u16((S){source,bytes+1},1,(I)n,true);assert(r.ok);v=r.value;}
  double elapsed=wire_ms()-begin;assert(v->n==n);
  if(kind!=2)assert(!memcmp(v->p,raw,bytes));
  else{unsigned char *p=(unsigned char*)v->p;for(size_t i=0;i<bytes;i+=2)assert(p[i]==raw[i+1]&&p[i+1]==raw[i]);}
  printf("{\"bytes\":%zu,\"rep\":%d,\"path\":\"%s\",\"cpu_ms\":%.6f}\n",bytes,rep,kind==0?"decode-native":kind==1?"decode-copy-reference":"decode-swapped",elapsed);
  lt_arena_end(&scope);
 }
 LTPrimitiveVectorResult_u16 input=lt_wire_read_vector_u16((S){source,bytes+1},1,(I)n,false);assert(input.ok);
 // Preallocated output comparison isolates encode bandwidth.
 for(int j=0;j<3;j++){
  int kind=(j+order)%3;Region scope;lt_arena_begin(&scope);LB *b=lt_buffer_new();lt_buffer_reserve_more(b,bytes);
  double begin=wire_ms();
  if(kind==0){Result_i64 r=lt_wire_buffer_write_vector_u16(b,input.value,false);assert(r.ok&&r.value==(I)bytes);}
  else if(kind==1){memcpy(b->p,input.value->p,bytes);b->n=bytes;}
  else{Result_i64 r=lt_wire_buffer_write_vector_u16(b,input.value,true);assert(r.ok&&r.value==(I)bytes);}
  double elapsed=wire_ms()-begin;assert(b->n==bytes);
  if(kind!=2)assert(!memcmp(b->p,raw,bytes));
  else for(size_t i=0;i<bytes;i+=2)assert(b->p[i]==raw[i+1]&&b->p[i+1]==raw[i]);
  printf("{\"bytes\":%zu,\"rep\":%d,\"path\":\"%s\",\"cpu_ms\":%.6f}\n",bytes,rep,kind==0?"encode-native":kind==1?"encode-copy-reference":"encode-swapped",elapsed);
  lt_arena_end(&scope);
 }
 lt_arena_end(&lt_root);lt_memory_audit();free(source);
}
int main(int argc,char **argv){
 guard();
 if(argc>1)return 0;
 for(size_t bytes=2*1024*1024;bytes<=32*1024*1024;bytes*=16)
  for(int rep=0;rep<7;rep++)measure(bytes,rep,rep%3);
 return 0;
}

