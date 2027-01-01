/* Local fixed-range patch; structured outcomes are not a transaction. */
#include <sys/file.h>
_Static_assert(sizeof(off_t)>=sizeof(int64_t),"64-bit file offsets required");
typedef struct {I m_status,m_written,m_os_error,m_size_before,m_size_after;bool m_attempted,m_synced;} LTFilePatchReceipt;
enum { LT_PATCH_COMPLETE,LT_PATCH_INVALID,LT_PATCH_OPEN_FAILED,LT_PATCH_TYPE_LINK,LT_PATCH_BUSY,LT_PATCH_RANGE,LT_PATCH_INCOMPLETE,LT_PATCH_SYNC_UNCERTAIN,LT_PATCH_CLOSE_UNCERTAIN,LT_PATCH_SIZE_CHANGED,LT_PATCH_STAT_FAILED };
static void lt_patch_finish(LTFilePatchReceipt*r,int fd){
 if(close(fd)!=0 && r->m_status==LT_PATCH_COMPLETE){r->m_status=LT_PATCH_CLOSE_UNCERTAIN;r->m_os_error=errno;r->m_synced=false;}
}
static void lt_ns_entry_patch(S parent,S name,I offset,S bytes,bool sync,LTFilePatchReceipt *out){
 *out=(LTFilePatchReceipt){.m_status=LT_PATCH_INVALID,.m_size_before=-1,.m_size_after=-1};
 size_t data_n=bytes.n;const unsigned char*data=bytes.p;char target[256];if(!lt_ns_leaf(name,target)||offset<0||data_n>1048576||!parent.n||parent.n>4096||memchr(parent.p,0,parent.n))return;
 int pfd=lt_ns_parent(parent);if(pfd<0){out->m_status=LT_PATCH_OPEN_FAILED;out->m_os_error=errno;return;}
 int fd=openat(pfd,target,O_RDWR|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);int saved=errno;int parent_closed=close(pfd);
 if(fd<0){out->m_status=LT_PATCH_OPEN_FAILED;out->m_os_error=saved;return;}
 if(parent_closed!=0){out->m_status=LT_PATCH_OPEN_FAILED;out->m_os_error=errno;lt_patch_finish(out,fd);return;}
 struct stat st;
 if(fstat(fd,&st)!=0){out->m_status=LT_PATCH_STAT_FAILED;out->m_os_error=errno;lt_patch_finish(out,fd);return;}
 if(!S_ISREG(st.st_mode)||st.st_nlink!=1){out->m_status=LT_PATCH_TYPE_LINK;lt_patch_finish(out,fd);return;}
 if(flock(fd,LOCK_EX|LOCK_NB)!=0){out->m_status=LT_PATCH_BUSY;out->m_os_error=errno;lt_patch_finish(out,fd);return;}
 if(fstat(fd,&st)!=0){out->m_status=LT_PATCH_STAT_FAILED;out->m_os_error=errno;lt_patch_finish(out,fd);return;}
 if(!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_size<0){out->m_status=LT_PATCH_TYPE_LINK;lt_patch_finish(out,fd);return;}
 out->m_size_before=out->m_size_after=(int64_t)st.st_size;
 if(offset>out->m_size_before||(uint64_t)data_n>(uint64_t)(out->m_size_before-offset)){out->m_status=LT_PATCH_RANGE;lt_patch_finish(out,fd);return;}
 out->m_status=LT_PATCH_COMPLETE;
 while((size_t)out->m_written<data_n){
  out->m_attempted=true;
  ssize_t n=pwrite(fd,data+out->m_written,data_n-(size_t)out->m_written,(off_t)(offset+out->m_written));
  if(n<0&&errno==EINTR)continue;
  if(n<=0){out->m_status=LT_PATCH_INCOMPLETE;out->m_os_error=n<0?errno:EIO;break;}
  out->m_written+=n;
 }
 if(out->m_status==LT_PATCH_COMPLETE&&sync){
  int rc;do{rc=fdatasync(fd);}while(rc!=0&&errno==EINTR);
  if(rc!=0){out->m_status=LT_PATCH_SYNC_UNCERTAIN;out->m_os_error=errno;}else out->m_synced=true;
 }
 if(fstat(fd,&st)!=0){out->m_size_after=-1;if(out->m_status==LT_PATCH_COMPLETE){out->m_status=LT_PATCH_STAT_FAILED;out->m_os_error=errno;out->m_synced=false;}}
 else{out->m_size_after=(int64_t)st.st_size;if(out->m_size_after!=out->m_size_before&&out->m_status==LT_PATCH_COMPLETE){out->m_status=LT_PATCH_SIZE_CHANGED;out->m_synced=false;}}
 lt_patch_finish(out,fd);return;
}
