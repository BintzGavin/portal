/* Native RC76 stage-position lifecycle. Build against exact candidate lib:
cc -std=c11 -O2 -I kit/compiler/bundle/lib control.c -o control
control /unique/disposable/testdir
No test path reuse; fixture creates only named outputs under supplied directory. */
#define LT_TRACK 1
#include "runtime.h"
#include "stage_runtime.h"
#include <assert.h>
static int injection=0,calls=0;
static ssize_t test_pwrite(int fd,const void *buf,size_t n,off_t off){
 ++calls;
 if(injection==1&&calls==1){errno=EINTR;return -1;}
 if(injection==2){
  if(calls==1)return pwrite(fd,buf,n>2?2:n,off);
  errno=EIO;return -1;
 }
 return pwrite(fd,buf,n,off);
}
#define pwrite test_pwrite
#include "stage_position_runtime.h"
#undef pwrite
static void path(char *out,size_t size,const char *dir,const char *leaf){assert(snprintf(out,size,"%s/%s",dir,leaf)>0);}
static S ss(const char *v){return lt_s(v,strlen(v));}
static void nofile(const char *p){assert(access(p,F_OK)<0&&errno==ENOENT);}
static void verify(const char *p,const char *want){char out[64];int fd=open(p,O_RDONLY);assert(fd>=0);ssize_t n=read(fd,out,sizeof(out));assert(n==(ssize_t)strlen(want)&&memcmp(out,want,(size_t)n)==0);assert(close(fd)==0);}
int main(int argc,char **argv){
 assert(argc==2);lt_thread_init();char a[4096],b[4096],c[4096],d[4096];path(a,sizeof(a),argv[1],"stage-success");path(b,sizeof(b),argv[1],"stage-failed");path(c,sizeof(c),argv[1],"stage-abort");path(d,sizeof(d),argv[1],"stage-lexical");
 nofile(a);nofile(b);nofile(c);nofile(d);
 S err={0};I n=-1;bool durable=false;LTStage *w=NULL;
 assert(lt_stage_begin(ss(a),&w,&err));LTStage *alias=w;nofile(a);
 assert(lt_stage_write(w,ss("0123456789"),&n,&err)&&n==10);
 assert(lseek(w->fd,0,SEEK_CUR)==10);
 assert(!lt_stage_write_at(w,-1,ss("x"),&n,&err)&&!w->failed);
 assert(!lt_stage_write_at(w,10,ss("x"),&n,&err)&&!w->failed);
 assert(!lt_stage_write_at(w,11,ss(""),&n,&err)&&!w->failed);
 assert(!lt_stage_write_at(w,0,(S){(const unsigned char*)"x",1048577},&n,&err)&&!w->failed);
 assert(lt_stage_write_at(w,10,ss(""),&n,&err)&&n==0&&calls==0);
 injection=1;calls=0;
 assert(lt_stage_write_at(alias,2,ss("ABCDE"),&n,&err)&&n==5&&calls==2);
 assert(lseek(w->fd,0,SEEK_CUR)==10);
 injection=0;assert(lt_stage_write_at(w,0,ss("!"),&n,&err)&&n==1);
 assert(lt_stage_write(w,ss("tail"),&n,&err)&&n==4);
 nofile(a);assert(lt_stage_commit(w,&durable,&err));assert(durable);verify(a,"!1ABCDE789tail");
 assert(!lt_stage_write_at(alias,0,ss("x"),&n,&err));
 assert(lt_stage_begin(ss(a),&w,&err));assert(lt_stage_write(w,ss("overwrite"),&n,&err));
 assert(!lt_stage_commit(w,&durable,&err));verify(a,"!1ABCDE789tail");
 assert(lt_stage_begin(ss(b),&w,&err));assert(lt_stage_write(w,ss("123456"),&n,&err));
 injection=2;calls=0;assert(!lt_stage_write_at(w,0,ss("ABCD"),&n,&err)&&w->failed&&calls==2);
 assert(!lt_stage_write(w,ss("x"),&n,&err));assert(!lt_stage_write_at(w,1,ss("x"),&n,&err));assert(!lt_stage_commit(w,&durable,&err));nofile(b);
 injection=0;
 assert(lt_stage_begin(ss(c),&w,&err));assert(lt_stage_write(w,ss("1234"),&n,&err));assert(lt_stage_write_at(w,0,ss("X"),&n,&err));
 assert(lt_stage_abort(w,&n,&err));assert(!lt_stage_write_at(w,0,ss("Y"),&n,&err));nofile(c);
 Region child;lt_arena_begin(&child);assert(lt_stage_begin(ss(d),&w,&err));assert(lt_stage_write(w,ss("one"),&n,&err));assert(lt_stage_write_at(w,1,ss("X"),&n,&err));lt_arena_end(&child);nofile(d);
 lt_arena_end(&lt_root);lt_memory_audit();puts("native stage patch visibility, cursor, bounds, EINTR, injected partial poison, no-clobber, abort, lexical cleanup PASS");return 0;
}
