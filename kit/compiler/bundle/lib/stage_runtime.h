/* A single-owner OS resource with shared, invalidatable region handles.
 * No visible names before the successful link. No named-temp fallback. */
#include <fcntl.h>
typedef struct {int dir,fd; bool failed; char leaf[];} LTStage;
static bool lt_stage_error(S *err,const char *message){
 *err=lt_s(message,strlen(message));return false;
}
static bool lt_stage_close(LTStage *w){
 int fd=w->fd,dir=w->dir;
 w->fd=w->dir=-1;
 /* On Linux never retry close, including EINTR. */
 bool ok=fd<0||close(fd)==0;
 if(dir>=0&&close(dir)!=0)ok=false;
 return ok;
}
static void lt_stage_drop(void *w){(void)lt_stage_close(w);}
#if defined(__linux__) && defined(O_TMPFILE) && defined(AT_EMPTY_PATH)
#define LT_STAGE_SUPPORTED 1
#endif
static bool lt_stage_begin(S path,LTStage **out,S *err){
#ifdef LT_STAGE_SUPPORTED
 if(!path.n||path.n>SIZE_MAX-sizeof(LTStage)-1||memchr(path.p,0,path.n))
  return lt_stage_error(err,"invalid publication path");
 size_t start=path.n;
 while(start&&path.p[start-1]!='/')--start;
 size_t n=path.n-start;const unsigned char *name=path.p+start;
 if(!n||(n==1&&name[0]=='.')||(n==2&&!memcmp(name,"..",2)))
  return lt_stage_error(err,"invalid publication name");
 char *parent=lt_alloc(start+2);
 if(start)memcpy(parent,path.p,start);else parent[start++]='.';
 parent[start]=0;
 int dir=open(parent,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
 lt_release(parent);
 if(dir<0)return lt_stage_error(err,"cannot open publication directory");
 int fd=openat(dir,".",O_TMPFILE|O_WRONLY|O_CLOEXEC,0600);
 if(fd<0){close(dir);return lt_stage_error(err,"cannot create unnamed output");}
 LTStage *w=lt_alloc(sizeof(*w)+n+1);
 w->dir=dir;w->fd=fd;w->failed=false;memcpy(w->leaf,name,n);w->leaf[n]=0;
 ((Block*)w-1)->h.drop=lt_stage_drop;*out=w;return true;
#else
 (void)path;(void)out;return lt_stage_error(err,"unnamed output unavailable");
#endif
}
static bool lt_stage_write(LTStage *w,S data,I *out,S *err){
 if(w->fd<0)return lt_stage_error(err,"stage is closed");
 if(w->failed)return lt_stage_error(err,"stage has failed");
 if(data.n>INT64_MAX){w->failed=true;return lt_stage_error(err,"write too large");}
 size_t off=0;
 while(off<data.n){
  size_t amount=data.n-off;
  ssize_t n=write(w->fd,data.p+off,amount>1048576?1048576:amount);
  if(n<0&&errno==EINTR)continue;
  if(n<=0){w->failed=true;return lt_stage_error(err,"stage write failed");}
  off+=(size_t)n;
 }
 *out=(I)off;return true;
}
static bool lt_stage_abort(LTStage *w,I *out,S *err){
 if(w->fd<0)return lt_stage_error(err,"stage is closed");
 *out=0;return lt_stage_close(w)||lt_stage_error(err,"stage close failed");
}
static bool lt_stage_sync(int fd){
 int rc;do{rc=fsync(fd);}while(rc<0&&errno==EINTR);return rc==0;
}
static bool lt_stage_commit(LTStage *w,bool *out,S *err){
 if(w->fd<0)return lt_stage_error(err,"stage is closed");
#ifdef LT_STAGE_SUPPORTED
 const char *error=NULL;
 if(w->failed)error="stage has failed";
 else if(!lt_stage_sync(w->fd))error="stage file sync failed";
 else if(linkat(w->fd,"",w->dir,w->leaf,AT_EMPTY_PATH)!=0)
  error=errno==EEXIST?"destination exists":"publication failed";
 if(error){lt_stage_close(w);return lt_stage_error(err,error);}
 /* Publication cannot be rolled back. False means already visible with
  * uncertain durability or final close status. */
 bool synced=lt_stage_sync(w->dir);
 *out=lt_stage_close(w)&&synced;return true;
#else
 (void)out;lt_stage_close(w);return lt_stage_error(err,"unnamed output unavailable");
#endif
}
