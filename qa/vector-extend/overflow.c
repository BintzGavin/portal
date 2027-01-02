#define main portal_native_main
#include PROGRAM
#undef main
int main(void){
 uint16_t prefix[2]={11,22},extra[2]={33,44};
 GVec_u16 d={.p=prefix,.n=2,.c=2,.owner=&lt_root,.scratch=true};
 GVec_u16 s={.p=extra,.n=SIZE_MAX,.c=SIZE_MAX,.owner=&lt_root,.scratch=true};
 Result_i64 x=f_append_batch(&d,&s);
 if(x.ok||!lt_eq(x.error,lt_s("vector allocation overflow",26))||d.p!=prefix||d.n!=2||d.c!=2||!d.scratch||prefix[0]!=11||prefix[1]!=22)return 1;
 s.n=s.c=0;
 x=f_append_batch(&d,&s);
 if(!x.ok||x.value||d.p!=prefix||d.n!=2||d.c!=2)return 2;
 s.n=s.c=2;
 x=f_append_batch(&d,&s);
 if(!x.ok||x.value!=2||d.n!=4||d.scratch||d.p[0]!=11||d.p[1]!=22||d.p[2]!=33||d.p[3]!=44||prefix[0]!=11||extra[1]!=44)return 3;
 x=f_append_batch(&d,&d);
 if(!x.ok||x.value!=4||d.n!=8||d.p[4]!=11||d.p[7]!=44)return 4;
 lt_arena_end(&lt_root);lt_memory_audit();return 0;
}
