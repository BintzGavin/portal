#define _GNU_SOURCE
#include "runtime.h"
#include <sys/mman.h>
#ifndef CODEC_HEADER
#error CODEC_HEADER required
#endif
#if defined(LT_TEST_FORCE_SSE2)
#define __builtin_cpu_supports(feature) 0
#elif defined(LT_TEST_FORCE_AVX2)
#define __builtin_cpu_supports(feature) (strcmp(feature,"avx2")==0)
#endif
#include CODEC_HEADER
static int oracle(unsigned char c){
 for(int i=0;i<16;i++){
  if(c==(unsigned char)"0123456789abcdef"[i]||c==(unsigned char)"0123456789ABCDEF"[i])return i;
 }
 return -1;
}
int main(void){
 long page=sysconf(_SC_PAGESIZE);if(page<1024)return 2;
 unsigned char *region=mmap(NULL,(size_t)page*3,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(region==MAP_FAILED||mprotect(region, (size_t)page, PROT_NONE)||mprotect(region+2*page,(size_t)page,PROT_NONE))return 3;
 unsigned char *end=region+2*page;
 const unsigned char *chars=(const unsigned char*)"0123456789abcdefABCDEF";
 unsigned long cases=0;
 for(size_t n=0;n<=512;n++){
  unsigned char *p=end-n;
  for(size_t i=0;i<n;i++)p[i]=chars[(i*7+n)%22];
  Region a;lt_arena_begin(&a);S out={0},err={0};
  bool ok=lt_codec_hex_decode((S){p,n},&out,&err);
  if(ok!=(n%2==0))return 4;
  if(ok){if(out.n!=n/2)return 5;for(size_t i=0;i<out.n;i++)if(out.p[i]!=(unsigned char)(oracle(p[2*i])*16+oracle(p[2*i+1])))return 6;}
  else if(a.head||out.p||out.n||err.n!=11)return 7;
  lt_arena_end(&a);cases++;
 }
 for(size_t n=2;n<=1024;n+=2){
  unsigned char *p=end-n;
  for(size_t i=0;i<n;i++)p[i]=chars[(i*7+n)%22];
  size_t positions[]={0,1,15,16,31,32,63,64,127,128,255,256,511,512,n-1};
  for(size_t j=0;j<sizeof positions/sizeof *positions;j++){
   size_t pos=positions[j];if(pos>=n)continue;
   unsigned char saved=p[pos];
   for(unsigned v=0;v<256;v++){
    p[pos]=(unsigned char)v;Region a;lt_arena_begin(&a);
    S out={(const unsigned char*)1,999},err={0};
    bool valid=oracle((unsigned char)v)>=0;
    bool ok=lt_codec_hex_decode((S){p,n},&out,&err);
    if(ok!=valid)return 8;
    if(valid){if(out.n!=n/2||out.p[pos/2]!=(unsigned char)(oracle(p[pos&~(size_t)1])*16+oracle(p[(pos&~(size_t)1)+1])))return 9;}
    else if(a.head||out.p!=(const unsigned char*)1||out.n!=999||err.n!=11)return 10;
    lt_arena_end(&a);cases++;
   }
   p[pos]=saved;
  }
 }
 if(munmap(region,(size_t)page*3))return 11;
 printf("%lu guard-page, all-byte and allocation-before-validation controls passed\n",cases);
 return 0;
}
