#define LT_TRACK 1
#include "runtime_base.h"
static S key_for(size_t n,unsigned char buf[64]){
 if(n==0)return (S){(const unsigned char*)"",0};
 if(n==1){buf[0]=0;buf[1]=255;buf[2]=1;return (S){buf,3};}
 int z=snprintf((char*)buf,64,"warehouse/shared-prefix/item-%06zu",n);
 if(z<0||z>=64)abort();return (S){buf,(size_t)z};
}
static int verify(M*m,I *expected,size_t n){
 unsigned char buf[64];
 if(m->n!=n)return 0;
 for(size_t i=0;i<n;i++)if(lt_map_get(m,key_for(i,buf),INT64_MIN)!=expected[i])return 0;
 return 1;
}
int main(void){
 Region arena;lt_arena_begin(&arena);
 M*m=lt_map_str_i64();I expected[400]={0};unsigned char buf[64];size_t n=0;
 printf("entry=%zu\n",sizeof(Entry));
 for(size_t cap=16;cap<=256;cap*=2){
  size_t threshold=cap-cap/4;
  while(n<threshold){expected[n]=(I)n+100;lt_map_put(m,key_for(n,buf),expected[n]);n++;}
  if(m->c!=cap||!verify(m,expected,n))return 1;
  size_t before=lt_alloc_calls;
  for(size_t j=0;j<1000;j++){
   size_t at=(j*17+3)%n;expected[at]=(I)j+500;
   lt_map_put(m,key_for(at,buf),expected[at]);
  }
  if(!verify(m,expected,n))return 2;
  printf("threshold=%zu update_capacity=%zu update_allocs=%zu\n",threshold,m->c,lt_alloc_calls-before);
  expected[n]=987;lt_map_put(m,key_for(n,buf),expected[n]);n++;
  if(m->c!=cap*2||!verify(m,expected,n))return 3;
 }
 M*u=lt_map_str_i64();
 for(size_t i=0;i<12;i++)if(!lt_map_insert_new(u,key_for(i,buf),(I)i))return 4;
 before:
 if(u->c!=16||u->n!=12)return 5;
 for(size_t i=0;i<12;i++)if(lt_map_insert_new(u,key_for(i,buf),99)||lt_map_get(u,key_for(i,buf),-1)!=(I)i)return 6;
 if(u->c!=16||u->n!=12)return 7;
 if(!lt_map_insert_new(u,key_for(12,buf),12)||u->c!=32||u->n!=13)return 8;
 puts("duplicate/add and membership ok");
 lt_arena_end(&arena);lt_memory_audit();return 0;
}
