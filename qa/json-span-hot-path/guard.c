#define _GNU_SOURCE
#include "runtime.h"
#include <sys/mman.h>
#ifndef JSON_HEADER
#error JSON_HEADER required
#endif
#ifdef FORCE_SSE2
#define __builtin_cpu_supports(feature) 0
#endif
#include JSON_HEADER
static uint64_t digest=UINT64_C(14695981039346656037), cases;
static void hash8(unsigned char c){digest=(digest^c)*UINT64_C(1099511628211);}
static void hash64(uint64_t n){for(unsigned i=0;i<8;i++)hash8((unsigned char)(n>>(8*i)));}
static void bytes(const unsigned char *p,size_t n){hash64(n);for(size_t i=0;i<n;i++)hash8(p[i]);}
static size_t reference(const unsigned char *p,size_t n){
 for(size_t i=0;i<n;i++)if(p[i]<0x20||p[i]==0x22||p[i]==0x5c)return i;return n;
}
static void parse(const unsigned char *p,size_t n){
 Region a;lt_arena_begin(&a);JDParser parser={.s={p,n}};LB buffer={.owner=lt_region};S out={(const unsigned char*)1,999};
 bool ok=jd_string(&parser,&out,&buffer);hash64(ok);hash64(parser.i);
 if(ok){hash64(out.p==buffer.p&&buffer.p!=NULL);bytes(out.p,out.n);}
 else{if(out.p!=(const unsigned char*)1||out.n!=999)exit(12);}
 lt_arena_end(&a);cases++;
}
static void quote(const unsigned char *p,size_t n){
 Region a;lt_arena_begin(&a);LB out={.owner=lt_region};bool ok=jd_quote(&out,(S){p,n});
 hash64(ok);bytes(out.p,out.n);lt_arena_end(&a);cases++;
}
static uint32_t state=0x92052719;
static unsigned byte(void){state=state*1664525u+1013904223u;return (state>>16)&255;}
int main(void){
 long page=sysconf(_SC_PAGESIZE);if(page<2048)return 2;
 unsigned char *region=mmap(NULL,(size_t)page*3,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(region==MAP_FAILED||mprotect(region,(size_t)page,PROT_NONE)||mprotect(region+2*page,(size_t)page,PROT_NONE))return 3;
 unsigned char *end=region+2*page;uint64_t scans=0;
 for(size_t n=0;n<=2048;n++){
  unsigned char *p=end-n;for(size_t i=0;i<n;i++)p[i]='a';
#ifdef TEST_SCANNER
  if(jd_special(p,n)!=n)return 4;scans++;
#endif
  if(n>=2){p[0]='"';p[n-1]='"';parse(p,n);}
  if(n>=4){p[n/2]='\\';p[n/2+1]='n';parse(p,n);}
  quote(p,n);
 }
 for(size_t n=2;n<=1024;n+=2){
  unsigned char *p=end-n;size_t pos[]={0,1,7,8,15,16,31,32,63,64,127,128,255,256,511,512,n-1};
  for(size_t i=0;i<n;i++)p[i]='x';
  for(size_t j=0;j<sizeof pos/sizeof *pos;j++){
   size_t k=pos[j];if(k>=n)continue;
   for(unsigned v=0;v<256;v++){
    p[k]=(unsigned char)v;
#ifdef TEST_SCANNER
    if(jd_special(p,n)!=reference(p,n))return 5;scans++;
#endif
    p[k]='x';
    if(n>3 && k>0&&k<n-1){p[0]='"';p[n-1]='"';p[k]=(unsigned char)v;parse(p,n);p[0]='x';p[n-1]='x';p[k]='x';}
   }
  }
 }
 static const char *special[]={
  "\"\\u0000\"","\"\\u00G0\"","\"\\uD83D\\uDE00\"","\"\\uD83D\\u0000\"","\"\\uDC00\"",
  "\"\\uD800\\uD800\"","\"\\uD800\\x\"","\"\\uD800\\u\"","\"\\u123\"","\"\\u\"",
  "\"\\\"","\"\\\\\"","\"\\/\"","\"abc\\nxyz\"","\"\\b\\f\\r\\t\\n\"","\"\x01\"",
  "\"abc","\"abc\\","\"abc\\n","\"abc\\nxyz","x","", "\"\xc3\xa9\"" };
 for(size_t i=0;i<sizeof special/sizeof *special;i++){size_t n=strlen(special[i]);unsigned char *p=end-n;memcpy(p,special[i],n);parse(p,n);}
 for(size_t j=0;j<30000;j++){
  size_t n=byte()*2+byte()%8+2;unsigned char *p=end-n;
  for(size_t i=0;i<n;i++)p[i]=(unsigned char)byte();
  if(j&1){p[0]='"';p[n-1]='"';}
  parse(p,n);quote(p,n);
 }
 /* Exact existing serializer cap behavior near output limit. */
 unsigned char *large=malloc(JD_MAX_BYTES+2);if(!large)return 6;
 memset(large,'x',JD_MAX_BYTES+2);
 quote(large,JD_MAX_BYTES-2);quote(large,JD_MAX_BYTES-1);quote(large,JD_MAX_BYTES+1);
 large[JD_MAX_BYTES/2]='\n';quote(large,JD_MAX_BYTES-2);free(large);
 if(munmap(region,(size_t)page*3))return 7;
 lt_memory_audit();
 printf("%llu %016llx %llu\n",(unsigned long long)cases,(unsigned long long)digest,(unsigned long long)scans);
 return 0;
}
