#define main portal_native_main
#include PROGRAM
#undef main
int main(void){
 S prefix[1]={lt_s("safe",4)},extra[1]={lt_s("other",5)};
 LTCell *cells[1]={NULL};
 GVec_str d={.p=prefix,.n=1,.c=1,.owner=&lt_root,.scratch=true,.reuse=true,.cells=cells};
 GVec_str s={.p=extra,.n=SIZE_MAX,.c=SIZE_MAX,.owner=&lt_root,.scratch=true};
 Result_i64 r=f_append_text(&d,&s);
 if(r.ok||!lt_eq(r.error,lt_s("vector allocation overflow",26)))return 1;
 if(d.p!=prefix||d.n!=1||d.c!=1||!d.scratch||!d.reuse||d.cells!=cells||cells[0]||!lt_eq(prefix[0],lt_s("safe",4)))return 2;
 if(s.n!=SIZE_MAX||s.p!=extra||!lt_eq(extra[0],lt_s("other",5)))return 3;
 s.n=s.c=0;
 r=f_append_text(&d,&s);if(!r.ok||r.value||d.p!=prefix||d.n!=1||d.c!=1||d.cells!=cells)return 4;
 lt_arena_end(&lt_root);lt_memory_audit();return 0;
}
