#define LT_INPUTS 1
#define LT_REGULAR_READ 1
#define LT_TRACK 1
#include "runtime.h"
#include "read_at.h"
#include <assert.h>
static int mode,calls;
static ssize_t study_pread(int fd,void*p,size_t n,off_t off){
 ++calls;
 if(mode==1&&calls==1){errno=EINTR;return -1;}
 if(mode==2){if(calls==1)return pread(fd,p,n<2?n:2,off);errno=EIO;return -1;}
 return pread(fd,p,n,off);
}
#define pread study_pread
#include "buffer_read_at.h"
#undef pread
int main(int argc,char**argv){
 assert(argc==2);lt_thread_init();Reader*r=NULL;S error={0};I n=-1;
 assert(lt_open_input(lt_s(argv[1],strlen(argv[1])),&r,&error));
 LB*b=lt_buffer_new();lt_buffer_append(b,lt_s("old",3));S prior=lt_buffer_value(b);
 assert(fgetc(r->f)=='A');off_t cursor=ftello(r->f);
 mode=2;calls=0;assert(!lt_buffer_read_at(b,r,1,4,&n,&error));assert(calls==2&&b->n==3&&!memcmp(b->p,"old",3)&&!memcmp(prior.p,"old",3)&&ftello(r->f)==cursor);
 mode=1;calls=0;assert(lt_buffer_read_at(b,r,2,4,&n,&error)&&calls==2&&n==4&&b->n==7&&!memcmp(b->p,"oldCDEF",7)&&ftello(r->f)==cursor);assert(fgetc(r->f)=='B');
 mode=0;calls=0;size_t cap=b->c;assert(!lt_buffer_read_at(b,r,-1,1,&n,&error));assert(!lt_buffer_read_at(b,r,0,0,&n,&error));assert(!lt_buffer_read_at(b,r,0,1048577,&n,&error));assert(!lt_buffer_read_at(b,r,INT64_MAX,2,&n,&error));assert(calls==0&&b->n==7&&b->c==cap);
 assert(lt_buffer_read_at(b,r,7,8,&n,&error)&&n==1&&b->n==8&&b->p[7]=='H');assert(lt_buffer_read_at(b,r,99,8,&n,&error)&&n==0&&b->n==8);
 assert(fseeko(r->f,0,SEEK_END)==0&&fgetc(r->f)==EOF&&feof(r->f));assert(lt_buffer_read_at(b,r,0,1,&n,&error)&&n==1&&feof(r->f));
 assert(fseeko(r->f,0,SEEK_SET)==0);Region a;lt_arena_begin(&a);S v={0};assert(lt_read_chunk_view(r,1,&v,&error));size_t old=b->n;calls=0;assert(!lt_buffer_read_at(b,r,0,1,&n,&error)&&calls==0&&b->n==old);lt_arena_end(&a);
 int fds[2];assert(pipe(fds)==0);Reader fake={.f=fdopen(fds[0],"rb")};calls=0;assert(!lt_buffer_read_at(b,&fake,0,1,&n,&error)&&calls==0&&b->n==old);fclose(fake.f);close(fds[1]);
 lt_buffer_clear(b);assert(lt_buffer_read_at(b,r,0,8,&n,&error)&&n==8);size_t allocations=lt_alloc_calls;
 for(int i=0;i<1000;i++){lt_buffer_clear(b);assert(lt_buffer_read_at(b,r,0,8,&n,&error)&&n==8&&!memcmp(b->p,"ABCDEFGH",8));}
 assert(lt_alloc_calls==allocations);for(int i=0;i<1000;i++){Region a;lt_arena_begin(&a);S v={0};lt_buffer_clear(b);assert(lt_read_at(r,0,8,&v,&error));lt_buffer_append(b,v);lt_arena_end(&a);assert(b->n==8&&!memcmp(b->p,"ABCDEFGH",8));}
 assert(lt_alloc_calls-allocations==1000);assert(lt_reader_close(r,&n,&error));calls=0;assert(!lt_buffer_read_at(b,r,0,1,&n,&error)&&calls==0&&b->n==8);assert(!memcmp(prior.p,"old",3));lt_arena_end(&lt_root);lt_memory_audit();puts("partial/EINTR/EOF/cursor/borrow/nonregular/closed/invalid and 1000-to-0 additional allocation calls PASS");return 0;
}
