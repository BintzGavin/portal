#define _GNU_SOURCE
#include "runtime.h"
#include <time.h>
#ifndef JSON_HEADER
#error JSON_HEADER required
#endif
#include JSON_HEADER
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC_RAW,&t);return (double)t.tv_sec+(double)t.tv_nsec*1e-9;}
static volatile size_t sink;
static inline void keep(const void *p){asm volatile(""::"g"(p):"memory");}
int main(int argc,char **argv){
 if(argc!=5)return 2;
 size_t n=strtoull(argv[1],NULL,10),reps=strtoull(argv[2],NULL,10),period=strtoull(argv[3],NULL,10);
 const char *kind=argv[4];
 unsigned char *encoded=malloc(2*n+2),*raw=malloc(n+1);
 if(!encoded||!raw)return 3;
 size_t j=0;encoded[j++]='"';
 for(size_t i=0;i<n;i++){
  unsigned char c=(unsigned char)('a'+(i*17)%26);
  if(period&&i%period==period-1){raw[i]='\n';encoded[j++]='\\';encoded[j++]='n';}
  else {raw[i]=c;encoded[j++]=c;}
 }
 encoded[j++]='"';keep(encoded);keep(raw);
 double elapsed=0;
 for(size_t k=0;k<reps+2;k++){
  Region region;lt_arena_begin(&region);double t=now();size_t len=0;
  if(!strcmp(kind,"parse")){
   JDParser parser={.s={encoded,j}};LB scratch={.owner=lt_region};S out={0};
   if(!jd_string(&parser,&out,&scratch)||out.n!=n)return 4;
   keep(out.p);len=out.n;
  }else if(!strcmp(kind,"quote")){
   LB out={.owner=lt_region};if(!jd_quote(&out,(S){raw,n})||out.n!=j)return 5;
   keep(out.p);len=out.n;
  }else if(!strcmp(kind,"scan")){
   const unsigned char *p=memchr(encoded+1,'"',j-1);if(p!=encoded+j-1)return 6;keep(p);len=(size_t)(p-encoded);
  }else if(!strcmp(kind,"parsefloor")){
   const unsigned char *found=memchr(encoded+1,'"',j-1);if(found!=encoded+j-1)return 8;
   LB out={.owner=lt_region};lt_buffer_append(&out,(S){raw,n});keep(out.p);len=out.n;
  }else if(!strcmp(kind,"quotefloor")){
   if(memchr(raw,255,n))return 9;
   LB out={.owner=lt_region};lt_buffer_append(&out,(S){encoded,j});keep(out.p);len=out.n;
  }else if(!strcmp(kind,"copy")){
   LB out={.owner=lt_region};lt_buffer_append(&out,(S){raw,n});keep(out.p);len=out.n;
  }else return 7;
  double dt=now()-t;if(k>=2)elapsed+=dt;sink+=len;
  lt_arena_end(&region);
 }
 printf("%.9f %zu\n",elapsed,sink);free(raw);free(encoded);return 0;
}
