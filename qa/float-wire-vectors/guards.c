#include <assert.h>
#include <sys/mman.h>
#define REQUIRE(x) do{if(!(x)){fprintf(stderr,"FAIL %d: %s\n",__LINE__,#x);return 1;}}while(0)
int main(void){
 lt_thread_init();
 LB *out=lt_buffer_new();lt_buffer_byte(out,42);
 unsigned char *ptr=out->p;size_t cap=out->c,used=out->n;
 GVec_f32 *v=lt_vec_new_f32();for(int i=0;i<300;i++)lt_vec_push_f32(v,1.0f);
 uint32_t s_nan=UINT32_C(0x7f800001);memcpy(&v->p[299],&s_nan,4);
 size_t blocks=lt_blocks,alloc=lt_alloc_calls;
 Result_i64 er=lt_wire_buffer_write_vector_f32(out,v,true);
 REQUIRE(!er.ok&&out->p==ptr&&out->c==cap&&out->n==used&&out->p[0]==42&&lt_blocks==blocks);
 unsigned char invalid32[]={0,0,0,0,1,0,0,0,0,0,128,127};
 LTPrimitiveVectorResult_f32 bad=lt_wire_read_vector_f32((S){invalid32,sizeof invalid32},0,3,false);
 REQUIRE(!bad.ok&&lt_blocks==blocks);
 size_t bad_alloc_delta=lt_alloc_calls-alloc;
 GVec_f64 *f=lt_vec_new_f64();for(int i=0;i<300;i++)lt_vec_push_f64(f,1.0);
 uint64_t q_nan=UINT64_C(0x7ff8000000000001);memcpy(&f->p[299],&q_nan,8);
 blocks=lt_blocks;er=lt_wire_buffer_write_vector_f64(out,f,false);
 REQUIRE(!er.ok&&out->p==ptr&&out->c==cap&&out->n==used&&out->p[0]==42&&lt_blocks==blocks);
 unsigned char invalid64[]={0,0,0,0,0,0,0,0,1,0,0,0,0,0,248,127};
 LTPrimitiveVectorResult_f64 bad64=lt_wire_read_vector_f64((S){invalid64,sizeof invalid64},0,2,false);
 REQUIRE(!bad64.ok&&lt_blocks==blocks);
 // Representational refusals must happen before dereferencing synthetic metadata.
 LB overflow={.p=(unsigned char*)1,.n=(size_t)INT64_MAX,.c=(size_t)INT64_MAX,.owner=lt_region};
 GVec_f64 finite={.p=(F*)1,.n=1,.c=1,.owner=lt_region};
 er=lt_wire_buffer_write_vector_f64(&overflow,&finite,false);REQUIRE(!er.ok&&overflow.p==(unsigned char*)1&&overflow.n==(size_t)INT64_MAX&&lt_blocks==blocks);
 finite.n=SIZE_MAX;er=lt_wire_buffer_write_vector_f64(out,&finite,true);REQUIRE(!er.ok&&out->p==ptr&&out->c==cap&&out->n==used&&lt_blocks==blocks);
 // Exact byte range at a protected page boundary: no read before/after the span.
 size_t page=(size_t)sysconf(_SC_PAGESIZE);
 unsigned char *map=mmap(NULL,3*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 REQUIRE(map!=MAP_FAILED&&mprotect(map,page,PROT_NONE)==0&&mprotect(map+2*page,page,PROT_NONE)==0);
 unsigned char *end=map+2*page-8;memset(end,0,8);end[7]=128;
 LTPrimitiveVectorResult_f64 ok=lt_wire_read_vector_f64((S){end,8},0,1,false);REQUIRE(ok.ok&&ok.value->n==1);
 uint64_t bits;memcpy(&bits,&ok.value->p[0],8);REQUIRE(bits==UINT64_C(0x8000000000000000));
 bad64=lt_wire_read_vector_f64((S){end,8},1,1,false);REQUIRE(!bad64.ok);
 bad64=lt_wire_read_vector_f64((S){end,8},0,INT64_MAX,false);REQUIRE(!bad64.ok);
 munmap(map,3*page);
 lt_arena_end(&lt_root);REQUIRE(lt_blocks==0&&lt_readers==0);
 printf("OK writer/read nonfinite atomic, guard page, allocation delta %zu\n",bad_alloc_delta);
 return 0;
}
