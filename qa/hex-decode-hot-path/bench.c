#define _GNU_SOURCE
#include "runtime.h"
#include <time.h>
#ifndef CODEC_HEADER
#error "CODEC_HEADER required"
#endif
#include CODEC_HEADER
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC_RAW,&t);return (double)t.tv_sec+(double)t.tv_nsec*1e-9;}
static volatile uint64_t sink;
static inline void keep(const void *ptr){asm volatile(""::"g"(ptr):"memory");}
int main(int argc,char **argv){
 if(argc!=4)return 2;
 size_t n=(size_t)strtoull(argv[1],NULL,10), reps=(size_t)strtoull(argv[2],NULL,10);
 bool copy=!strcmp(argv[3],"copy");
 unsigned char *p=malloc(n),*q=malloc(n); if(!p||!q)return 3;
 const char *abc="0123456789abcdefABCDEF"; uint32_t rnd=123456789;
 for(size_t i=0;i<n;i++){rnd=rnd*1664525u+1013904223u;p[i]=abc[(rnd>>16)%22];q[i]=0;}
 keep(p);keep(q);
 double elapsed=0;
 for(size_t k=0;k<reps+2;k++){
  if(copy){
    double t=now();memcpy(q,p,n);keep(q);double dt=now()-t;
    if(k>=2)elapsed+=dt;sink+=q[(k*17)%n];
  }else{
    Region arena;lt_arena_begin(&arena); S out={0},error={0};
    double t=now();bool ok=lt_codec_hex_decode((S){p,n},&out,&error);keep(out.p);double dt=now()-t;
    if(!ok||out.n!=n/2)return 4;
    if(k>=2)elapsed+=dt;sink+=out.p[(k*17)%(n/2)];
    lt_arena_end(&arena);
  }
 }
 printf("%.9f %llu\n", elapsed,(unsigned long long)sink);free(q);free(p);return 0;
}
