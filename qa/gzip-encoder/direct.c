/* Actual generated gzip encoder runtime direct control, with zlib fault seam.
cc -std=c11 -O2 -I /exact/candidate/lib control.c -lz -o control
repeat Clang/ASAN-UBSAN as available. Runs without files or network. */
#define LT_TRACK 1
#include "runtime.h"
#include <zlib.h>
#include <assert.h>
static int inject,calls;
static int test_deflate(z_streamp z,int flush){
 ++calls;if(inject&&calls==2)return Z_STREAM_ERROR;return deflate(z,flush);
}
#define deflate test_deflate
#include "gzip_encoder_runtime.h"
#undef deflate
static void verify(S gzip,S expected){
 z_stream z={0};assert(inflateInit2(&z,MAX_WBITS+16)==Z_OK);
 unsigned char *p=malloc(expected.n+1);assert(p);
 z.next_in=(Bytef*)gzip.p;z.avail_in=(uInt)gzip.n;z.next_out=p;z.avail_out=(uInt)(expected.n+1);
 assert(inflate(&z,Z_FINISH)==Z_STREAM_END&&z.total_out==expected.n&&z.avail_in==0);
 assert(!memcmp(p,expected.p,expected.n));
 assert(gzip.n>=20&&gzip.p[0]==31&&gzip.p[1]==139&&gzip.p[2]==8&&gzip.p[3]==0&&gzip.p[4]==0&&gzip.p[5]==0&&gzip.p[6]==0&&gzip.p[7]==0&&gzip.p[9]==255);
 assert(inflateEnd(&z)==Z_OK);free(p);
}
int main(void){
 lt_thread_init();S err={0};I n=-1;LTGzipEncoder *g=NULL;
 unsigned char raw[1048576];uint32_t state=581321;
 for(size_t i=0;i<sizeof(raw);i++){state=state*1664525u+1013904223u;raw[i]=(unsigned char)(state>>24);}
 assert(!lt_gzip_encoder_begin(-2,&g,&err));assert(!lt_gzip_encoder_begin(10,&g,&err));
 size_t controls=0;const size_t lengths[]={0,1,32767,32768,32769,1048576};
 const size_t fragments[]={1,8191,32768,1048576};
 for(int level=-1;level<=9;level+=1)for(size_t i=0;i<sizeof(lengths)/sizeof(*lengths);i++)for(size_t j=0;j<sizeof(fragments)/sizeof(*fragments);j++){
  size_t size=lengths[i],fragment=fragments[j];if(fragment==1&&size>32769)continue;
  Region r;lt_arena_begin(&r);LB *b=lt_buffer_new();assert(lt_gzip_encoder_begin(level,&g,&err));
  assert(lt_gzip_encoder_write(g,b,lt_s("",0),&n,&err)&&n==0&&b->n==0);
  assert(!lt_gzip_encoder_write(g,b,(S){raw,sizeof(raw)+1},&n,&err)&&b->n==0&&g->active&&!g->failed);
  for(size_t off=0;off<size;){size_t k=size-off;if(k>fragment)k=fragment;size_t old=b->n;
   assert(lt_gzip_encoder_write(g,b,(S){raw+off,k},&n,&err)&&n==(I)(b->n-old));off+=k;}
  size_t old=b->n;assert(lt_gzip_encoder_finish(g,b,&n,&err)&&n==(I)(b->n-old)&&!g->active&&!g->failed);
  verify((S){b->p,b->n},(S){raw,size});
  assert(!lt_gzip_encoder_finish(g,b,&n,&err));assert(!lt_gzip_encoder_abort(g,&n,&err));assert(!lt_gzip_encoder_write(g,b,lt_s("x",1),&n,&err));
  lt_arena_end(&r);controls++;
 }
 /* Two independent states and different caller buffers may interleave. */
 LTGzipEncoder *a,*b;LB *one=lt_buffer_new(),*two=lt_buffer_new(),*rest=lt_buffer_new();
 assert(lt_gzip_encoder_begin(6,&a,&err)&&lt_gzip_encoder_begin(0,&b,&err));
 assert(lt_gzip_encoder_write(a,one,(S){raw,32},&n,&err));
 assert(lt_gzip_encoder_write(b,two,lt_s("other",5),&n,&err));
 assert(lt_gzip_encoder_finish(a,rest,&n,&err));lt_buffer_extend(one,rest);
 assert(lt_gzip_encoder_finish(b,two,&n,&err));verify((S){one->p,one->n},(S){raw,32});verify((S){two->p,two->n},lt_s("other",5));
 /* Codec failure after actual output must preserve prior buffer bytes. */
 LB *prefix=lt_buffer_new();lt_buffer_append(prefix,lt_s("KEEP",4));assert(lt_gzip_encoder_begin(0,&g,&err));
 inject=1;calls=0;assert(!lt_gzip_encoder_write(g,prefix,(S){raw,sizeof(raw)},&n,&err));
 assert(calls==2&&prefix->n==4&&!memcmp(prefix->p,"KEEP",4)&&g->failed&&!g->active);
 inject=0;assert(!lt_gzip_encoder_finish(g,prefix,&n,&err));assert(!lt_gzip_encoder_write(g,prefix,lt_s("x",1),&n,&err));
 assert(lt_gzip_encoder_begin(6,&g,&err));assert(lt_gzip_encoder_abort(g,&n,&err)&&n==0&&!g->active);
 assert(!lt_gzip_encoder_abort(g,&n,&err));
 Region child;lt_arena_begin(&child);assert(lt_gzip_encoder_begin(6,&g,&err));assert(lt_gzip_encoder_write(g,prefix,lt_s("unfinished",10),&n,&err));lt_arena_end(&child);
 lt_arena_end(&lt_root);lt_memory_audit();printf("gzip direct member/level/fragment controls=%zu plus lifecycle/fault\n",controls);return 0;
}
