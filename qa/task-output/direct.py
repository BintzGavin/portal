# Direct generated C harness for stock/candidate. Execute from exact bundle/lib:
# python3 generator.py /path/to/task_codegen.py > control.c
# gcc -O2 -pthread -std=c11 -D_POSIX_C_SOURCE=200809L -D_DEFAULT_SOURCE -I . control.c -o control
# repeat Clang; ASAN/UBSAN where installed, no runtime source edits.
import sys,runpy
emit=runpy.run_path(sys.argv[1])['generate']
print(r'''
#define LT_PARALLEL 1
#define LT_TRACK 1
#include "runtime.h"
#include "runtime_task.h"
#include <assert.h>
typedef struct {bool ok; I value; S error;} Result_i64;
typedef struct {I *p;size_t n,c;Region *owner;bool scratch;} GVec_i64;
static void lt_vec_push_i64(GVec_i64 *v,I x){
 if(v->n==v->c){v->c=lt_grow(v->c);v->p=lt_builder_grow(v->owner,v->p,v->n,v->c,sizeof(I),&v->scratch);}
 v->p[v->n++]=x;
}
static Result_i64 f_worker(I i,I fail){
 if(i==fail)return (Result_i64){.error=lt_s("rejected",8)};
 return (Result_i64){.ok=true,.value=i*11+3};
}
static Result_i64 f_plain(I i){return f_worker(i,-1);}
''')
print(emit('check','i64','i64','worker',{'i64':'I'},('i64',True)))
print(emit('aliascheck','i64','i64','plain',{'i64':'I'}))
print(r'''
static void check_values(GVec_i64 *out,size_t n){
 assert(out->n==n);for(size_t i=0;i<n;i++)assert(out->p[i]==(I)i*11+3);
}
int main(void){
 lt_thread_init();
 GVec_i64 out={.owner=&lt_root};GVec_i64 *alias=&out;
 Region child;lt_arena_begin(&child);
 size_t before=lt_alloc_calls;
 Result_i64 r=lt_scoped_check(65536,4,0,&out,-1);
 assert(r.ok&&r.value==65536&&alias==&out);
 size_t growth=lt_alloc_calls-before;
 assert(((Block*)out.p-1)->h.owner==&lt_root);
 lt_arena_end(&child);check_values(&out,65536);
 I *old=out.p;size_t capacity=out.c;out.n=0;size_t blocks=lt_blocks;
 lt_arena_begin(&child);
 r=lt_scoped_check(8192,4,0,&out,4096);
 assert(!r.ok&&out.p==old&&out.c==capacity&&out.n==0&&!out.scratch&&lt_blocks==blocks+1);
 r=lt_scoped_check(0,4,0,&out,-1);
 assert(r.ok&&r.value==0&&out.p==old&&out.c==capacity&&out.n==0&&lt_blocks==blocks+1);
 r=lt_scoped_check(8,0,0,&out,-1);
 assert(!r.ok&&out.p==old&&out.c==capacity&&out.n==0&&lt_blocks==blocks+1);
 r=lt_scoped_check(8192,4,0,&out,-1);
 assert(r.ok&&out.p==old&&out.c==capacity&&out.n==8192&&lt_blocks==blocks+1);
 lt_arena_end(&child);assert(lt_blocks==blocks);check_values(&out,8192);
 I retained=out.p[123];r=lt_scoped_check(5,1,0,&out,-1);
 assert(!r.ok&&out.p==old&&out.n==8192&&out.p[123]==retained);
 out.n=0;r=lt_scoped_aliascheck(&out,1,0,&out);
 assert(!r.ok&&out.n==0&&out.p==old);
 lt_release(out.p);
 I stack[8];GVec_i64 scratch={.p=stack,.c=8,.scratch=true,.owner=&lt_root};
 lt_arena_begin(&child);
 r=lt_scoped_check(4,1,0,&scratch,-1);assert(r.ok&&scratch.p==stack&&scratch.scratch);check_values(&scratch,4);
 scratch.n=0;r=lt_scoped_check(16,4,0,&scratch,7);assert(!r.ok&&scratch.p==stack&&scratch.scratch&&scratch.c==8&&scratch.n==0);
 r=lt_scoped_check(16,4,0,&scratch,-1);assert(r.ok&&scratch.p!=stack&&!scratch.scratch&&((Block*)scratch.p-1)->h.owner==&lt_root);
 lt_arena_end(&child);check_values(&scratch,16);lt_release(scratch.p);
 printf("allocation_calls_fresh=%zu\n",growth);
 lt_arena_end(&lt_root);lt_memory_audit();return 0;
}
''')
