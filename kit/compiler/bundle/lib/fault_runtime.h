#include <fcntl.h>
/* Codes are stable across libc versions. Never infer a category from text. */
static bool lt_fault_failure(I *code,S *err,I k,const char *message){
 *code=k;*err=lt_s(message,strlen(message));return false;
}
static bool lt_fault_os(I *code,S *err,int cause){
 switch(cause){
 case ENOENT:return lt_fault_failure(code,err,-2,"file not found");
 case EACCES:case EPERM:return lt_fault_failure(code,err,-3,"access denied");
 case EINVAL:case ENAMETOOLONG:case ENOTDIR:return lt_fault_failure(code,err,-4,"invalid path");
 case ELOOP:case EISDIR:case ENXIO:return lt_fault_failure(code,err,-5,"expected regular file");
 case EMFILE:case ENFILE:case ENOMEM:return lt_fault_failure(code,err,-7,"file resources unavailable");
 default:return lt_fault_failure(code,err,-8,"file I/O failed");
 }
}
static bool lt_fault_load(S path,I limit,S *out,S *err,I *code){
 if(limit<0||limit>67108864||!path.n||path.n==SIZE_MAX||memchr(path.p,0,path.n))
  return lt_fault_failure(code,err,-4,"invalid file path or limit");
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 int fd;
 do fd=open(name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK|O_NOCTTY);while(fd<0&&errno==EINTR);
 int cause=errno;lt_release(name);
 if(fd<0)return lt_fault_os(code,err,cause);
 struct stat st;unsigned char *p=NULL;
 int rc;do rc=fstat(fd,&st);while(rc&&errno==EINTR);
 if(rc){cause=errno;goto bad;}
 if(!S_ISREG(st.st_mode)){close(fd);return lt_fault_failure(code,err,-5,"expected regular file");}
 if(st.st_size>limit)goto large;
 /* File length is a hint. Recheck the real stream at the inclusive limit. */
 size_t n=0,cap=st.st_size>0?(size_t)st.st_size:0;
 if(cap)p=lt_alloc(cap);
 for(;;){
  unsigned char extra;
  bool probe=n==cap;
  ssize_t count;
  do count=read(fd,probe?&extra:p+n,probe?1:cap-n);while(count<0&&errno==EINTR);
  if(count<0){cause=errno;goto bad;}
  if(!count)break;
  if(probe){
   if(n==(size_t)limit)goto large;
   cap=cap?cap*2:4096;
   if(cap>(size_t)limit)cap=(size_t)limit;
   p=lt_resize(p,cap,1);p[n++]=extra;
  }else n+=(size_t)count;
 }
 if(close(fd)){cause=errno;lt_release(p);return lt_fault_os(code,err,cause);}
 *out=p?(S){p,n}:lt_s("",0);return true;
large:
 close(fd);lt_release(p);return lt_fault_failure(code,err,-6,"file exceeds limit");
bad:
 close(fd);lt_release(p);return lt_fault_os(code,err,cause);
}
