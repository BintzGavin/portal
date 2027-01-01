// Explicit isolated test injection, not a shipped implementation.
#define _GNU_SOURCE
#include <unistd.h>
#include <sys/types.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
static int sequence=0,writing_fd=-1;
static const char *mode(void){const char*m=getenv("FIXED_PATCH_TEST_FAULT");return m?m:"";}
ssize_t study_pwrite(int fd,const void *p,size_t n,off_t at){
 writing_fd=fd;const char*m=mode();int call=sequence++;
 if(!strcmp(m,"noncooperating-truncate")&&call==0){if(ftruncate(fd,1)!=0)return -1;return pwrite(fd,p,n,at);}
 if(!strcmp(m,"partial")){
  if(call==0){errno=EINTR;return -1;}
  if(call==1)return pwrite(fd,p,n>3?3:n,at);
  errno=EIO;return -1;
 }
 if(!strcmp(m,"short")&&call==0){errno=EINTR;return -1;}
 if(!strcmp(m,"short"))return pwrite(fd,p,n>2?2:n,at);
 if(!strcmp(m,"zero"))return 0;
 return pwrite(fd,p,n,at);
}
int study_fdatasync(int fd){if(!strcmp(mode(),"sync")){errno=EIO;return -1;}return fdatasync(fd);}
int study_close(int fd){int rc=close(fd);if(fd==writing_fd&&!strcmp(mode(),"close")){errno=EIO;return -1;}return rc;}
