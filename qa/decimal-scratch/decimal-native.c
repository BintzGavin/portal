#define LT_TRACK 1
#include "runtime_base.h"
#include "float32_runtime.h"
#include <fenv.h>
#include <locale.h>
static int checks;
static int check(const char *z,size_t n,bool lexical,int candidate){
 unsigned char bytes[8194];if(n>sizeof(bytes)-2)return 1;
 memset(bytes,0xa5,sizeof(bytes));memcpy(bytes+1,z,n);
 S s={bytes+1,n};S e={0};char *end;
 const int marker=E2BIG;
 size_t a=lt_alloc_calls;
 F d=-42.5;float f=-42.5f;
 errno=marker;
 bool d_ok=lt_parse_f64(s,&d,&e);int d_errno=errno;size_t d_alloc=lt_alloc_calls-a;
 errno=marker;double dr=strtod(z,&end);int dr_errno=errno;bool dc=end==z+n;
 bool de=lexical&&dc&&isfinite(dr);
 if(d_ok!=de||(!d_ok&&d!=-42.5)||(d_ok&&memcmp(&d,&dr,sizeof d)))return 2;
 if(lexical&&d_errno!=dr_errno)return 3;
 if(!lexical&&d_errno!=marker)return 4;
 if(d_alloc!=(size_t)(lexical&&(!candidate||n>=128)))return 5;
 a=lt_alloc_calls;
 errno=marker;
 bool f_ok=lt_parse_f32(s,&f,&e);int f_errno=errno;size_t f_alloc=lt_alloc_calls-a;
 errno=marker;float fr=strtof(z,&end);int fr_errno=errno;bool fc=end==z+n;
 bool fe=lexical&&fc&&isfinite(fr);
 if(f_ok!=fe||(!f_ok&&f!=-42.5f)||(f_ok&&memcmp(&f,&fr,sizeof f)))return 6;
 if(lexical&&f_errno!=fr_errno)return 7;
 if(!lexical&&f_errno!=marker)return 8;
 if(f_alloc!=(size_t)(lexical&&(!candidate||n>=128)))return 9;
 if(memcmp(bytes+1,z,n)||bytes[0]!=0xa5||bytes[n+1]!=0xa5)return 10;
 checks++;return 0;
}
#define RUN(Z,N,L) do{int rc=check(Z,N,L,candidate);if(rc){fprintf(stderr,"control %d length %zu failure %d\n",checks,(size_t)(N),rc);return rc;}}while(0)
int main(int argc,char **argv){
 int candidate=argc==2&&strcmp(argv[1],"candidate")==0;
 Region arena;lt_arena_begin(&arena);
 const char *valid[]={"0","-0","0.0","-0.0","-1e-10000","1e-10000","1e10000","-1e10000","3.4028234663852886e38","3.4028235677973366e38","1.401298464324817e-45","7.006492321624085e-46","1.7976931348623157e308","1.7976931348623159e308","4.9406564584124654e-324","2.4703282292062327e-324","1.0000000596046447753906250000000000000001","1.00000000000000011102230246251565404236316680908203125","0.125","2e+3","2E-3"};
 const char *invalid[]={"","-","+0","01","1.","1e","1e+","1 2"," 1","1 ","-.5",".5","NaN","Infinity","0x1p2","1,5","1_000"};
 if(!setlocale(LC_NUMERIC,"C"))return 80;
 int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
 for(size_t r=0;r<sizeof modes/sizeof modes[0];r++){
  if(fesetround(modes[r]))return 81;
  for(size_t i=0;i<sizeof valid/sizeof valid[0];i++)RUN(valid[i],strlen(valid[i]),true);
  for(size_t i=0;i<sizeof invalid/sizeof invalid[0];i++)RUN(invalid[i],strlen(invalid[i]),false);
  char nul[4]={'1',0,'2',0};RUN(nul,3,false);
  size_t lengths[]={2,3,63,64,126,127,128,129,255,256,257,1024,4096,8192};
  char large[8193];
  for(size_t j=0;j<sizeof lengths/sizeof lengths[0];j++){
   size_t n=lengths[j];memset(large,'0',n);large[0]='1';if(n>=3)large[1]='.';large[n]=0;RUN(large,n,true);
   large[n-1]='-';RUN(large,n,false);
   memset(large,'9',n);large[n]=0;RUN(large,n,true);
  }
 }
 if(fesetround(FE_TONEAREST))return 82;
 /* Independent IEEE nearest-even bit goldens, not formatted-string tests. */
 struct Gold{const char*z;uint64_t d;uint32_t f;} gold[]={
  {"0",UINT64_C(0),UINT32_C(0)},
  {"-0",UINT64_C(0x8000000000000000),UINT32_C(0x80000000)},
  {"-1e-10000",UINT64_C(0x8000000000000000),UINT32_C(0x80000000)},
  {"0.125",UINT64_C(0x3fc0000000000000),UINT32_C(0x3e000000)},
  {"1.000000059604644775390625",UINT64_C(0x3ff0000010000000),UINT32_C(0x3f800000)},
  {"1.0000000596046447753906250000000000000001",UINT64_C(0x3ff0000010000000),UINT32_C(0x3f800001)},
  {"1.00000000000000011102230246251565404236316680908203125",UINT64_C(0x3ff0000000000000),UINT32_C(0x3f800000)}
 };
 for(size_t g=0;g<sizeof gold/sizeof gold[0];g++){
  S s=lt_s(gold[g].z,strlen(gold[g].z)),e={0};double d;float f;uint64_t db;uint32_t fb;
  if(!lt_parse_f64(s,&d,&e)||!lt_parse_f32(s,&f,&e))return 83;
  memcpy(&db,&d,sizeof db);memcpy(&fb,&f,sizeof fb);
  if(db!=gold[g].d||fb!=gold[g].f)return 84;
 }
 /* Additional installed locale evidence if available. Same grammar and libc
    end-pointer semantics are retained; application qualification is C locale. */
 const char *locales[]={"de_DE.UTF-8","fr_FR.UTF-8","C.UTF-8"};
 int locales_checked=0;
 for(size_t j=0;j<sizeof locales/sizeof locales[0];j++)if(setlocale(LC_NUMERIC,locales[j])){
  locales_checked++;RUN("1.25",4,true);RUN("1,25",4,false);
 }
 setlocale(LC_NUMERIC,"C");
 lt_arena_end(&arena);lt_memory_audit();
 printf("decimal controls=%d installed extra locales=%d variant=%s\n",checks,locales_checked,candidate?"candidate":"baseline");
 return 0;
}
