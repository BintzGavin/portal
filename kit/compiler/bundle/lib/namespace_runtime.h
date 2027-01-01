/* Explicit local namespace operations. No implicit traversal or replacement. */
#include <fcntl.h>
#if defined(__linux__) && defined(RENAME_NOREPLACE)
static bool lt_ns_fail(S *err,const char *msg){*err=lt_s(msg,strlen(msg));return false;}
static bool lt_ns_errno(S *err,int e){const char *msg="namespace operation failed";switch(e){case EEXIST:msg="entry exists";break;case ENOENT:msg="entry missing";break;case ENOTEMPTY:msg="directory not empty";break;case EXDEV:msg="cross-device move unsupported";break;case EACCES:case EPERM:msg="namespace permission denied";break;case ENOTDIR:case EISDIR:msg="wrong entry type";break;case ENOSYS:case EINVAL:case EOPNOTSUPP:msg="namespace operation unsupported";break;case EROFS:msg="read-only namespace";break;}return lt_ns_fail(err,msg);}
static bool lt_ns_leaf(S x,char out[256]){if(!x.n||x.n>255||memchr(x.p,0,x.n)||memchr(x.p,'/',x.n)||(x.n==1&&x.p[0]=='.')||(x.n==2&&!memcmp(x.p,"..",2)))return false;memcpy(out,x.p,x.n);out[x.n]=0;return true;}
static int lt_ns_parent(S path){if(!path.n||path.n>4096||memchr(path.p,0,path.n)){errno=EINVAL;return -1;}char buf[4097];memcpy(buf,path.p,path.n);buf[path.n]=0;int fd=open(buf[0]=='/'?"/":".",O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return -1;char*p=buf;while(*p){while(*p=='/')p++;if(!*p)break;char*end=p;while(*end&&*end!='/')end++;char saved=*end;*end=0;if(!strcmp(p,"..")){close(fd);errno=EINVAL;return -1;}if(strcmp(p,".")){int next=openat(fd,p,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);int e=errno;close(fd);if(next<0){errno=e;return -1;}fd=next;}if(!saved)break;p=end+1;}return fd;}
static bool lt_ns_one(S parent,S name,I*out,S*err,int op){char leaf[256];if(!lt_ns_leaf(name,leaf))return lt_ns_fail(err,"invalid entry name");int fd=lt_ns_parent(parent);if(fd<0)return lt_ns_fail(err,"cannot open namespace parent");int rc=op==0?mkdirat(fd,leaf,0700):unlinkat(fd,leaf,op==2?AT_REMOVEDIR:0);int e=errno;close(fd);if(rc)return lt_ns_errno(err,e);*out=0;return true;}
static bool lt_ns_directory_create(S p,S n,I*out,S*err){return lt_ns_one(p,n,out,err,0);}
static bool lt_ns_entry_unlink(S p,S n,I*out,S*err){return lt_ns_one(p,n,out,err,1);}
static bool lt_ns_directory_remove(S p,S n,I*out,S*err){return lt_ns_one(p,n,out,err,2);}
static bool lt_ns_entry_move(S a,S x,S b,S y,I*out,S*err){char src[256],dst[256];if(!lt_ns_leaf(x,src)||!lt_ns_leaf(y,dst))return lt_ns_fail(err,"invalid entry name");int s=lt_ns_parent(a);if(s<0)return lt_ns_fail(err,"cannot open source parent");int d=lt_ns_parent(b);if(d<0){close(s);return lt_ns_fail(err,"cannot open destination parent");}int rc=renameat2(s,src,d,dst,RENAME_NOREPLACE);int e=errno;close(d);close(s);if(rc)return lt_ns_errno(err,e);*out=0;return true;}
#else
#error "Portal namespace operations require a Linux GNU compiler with renameat2"
#endif
