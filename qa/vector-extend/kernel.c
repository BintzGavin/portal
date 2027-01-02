#define _GNU_SOURCE
#include <time.h>
#define main portal_native_main
#include PROGRAM
#undef main
static bool watching;
static size_t malloc_calls,realloc_calls;
void *__real_malloc(size_t);
void *__real_realloc(void*,size_t);
void *__wrap_malloc(size_t n){if(watching)malloc_calls++;return __real_malloc(n);}
void *__wrap_realloc(void*p,size_t n){if(watching)realloc_calls++;return __real_realloc(p,n);}
static volatile uint64_t sink;
static inline void keep(const void *p){asm volatile(""::"g"(p):"memory");}
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC_RAW,&t);return (double)t.tv_sec+(double)t.tv_nsec*1e-9;}
int main(int argc,char **argv){
 if(argc!=4)return 2;
 size_t n=strtoull(argv[1],NULL,10),reps=strtoull(argv[2],NULL,10);
 bool fresh=!strcmp(argv[3],"fresh"),floor=!strcmp(argv[3],"floor");
 GVec_u16 *src=lt_vec_new_u16(),*fixed=lt_vec_new_u16();
 src->n=src->c=n;src->p=lt_resize_in(src->owner,NULL,n,sizeof(*src->p));
 for(size_t i=0;i<n;i++)src->p[i]=(uint16_t)(i*31337u+77u);
 if(!fresh){fixed->c=n;fixed->p=lt_resize_in(fixed->owner,NULL,n,sizeof(*fixed->p));memset(fixed->p,0,n*sizeof(*fixed->p));}
 keep(src->p);keep(fixed->p);
 double elapsed=0;size_t ma=0,ra=0;
 for(size_t k=0;k<reps+2;k++){
  Region arena;lt_arena_begin(&arena);
  GVec_u16 *dst=fresh?lt_vec_new_u16():fixed;dst->n=0;
  malloc_calls=realloc_calls=0;watching=true;double t=now();
  if(floor){memmove(dst->p,src->p,n*sizeof(*src->p));dst->n=n;}
  else{Result_i64 r=f_append_batch(dst,src);if(!r.ok||r.value!=(I)n)return 3;}
  keep(dst->p);double dt=now()-t;watching=false;
  if(dst->n!=n||dst->p[n-1]!=src->p[n-1])return 4;
  sink+=dst->p[(k*31)%n];
  if(k>=2){elapsed+=dt;ma+=malloc_calls;ra+=realloc_calls;}
  lt_arena_end(&arena);
 }
 printf("%.9f %zu %zu %llu\n",elapsed,ma,ra,(unsigned long long)sink);
 lt_arena_end(&lt_root);return 0;
}
