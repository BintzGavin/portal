/* Local Linux fast-path receipt validator. No compiled object is distributed.
 * Scope: trusted single-writer projects, exact receipt; miss invokes ordinary SDK.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <openssl/evp.h>
#define LIMIT (8u*1024u*1024u)
#ifndef PORTAL_GUARD_SOURCE_SHA
#define PORTAL_GUARD_SOURCE_SHA ""
#endif
extern char **environ;
static unsigned char *cursor,*end;
static const char *field(void){
 if(cursor>=end)return NULL;
 unsigned char *z=memchr(cursor,0,(size_t)(end-cursor));
 if(!z)return NULL;
 const char *s=(const char*)cursor;cursor=z+1;return s;
}
static int hash_bytes(const void *p,size_t n,unsigned char out[32]){
 unsigned int size=0;return EVP_Digest(p,n,out,&size,EVP_sha256(),NULL)==1&&size==32;
}
static int file_hash(const char *path,unsigned char out[32]){
 int fd=open(path,O_RDONLY|O_CLOEXEC|O_NONBLOCK);if(fd<0)return 0;
 struct stat st; if(fstat(fd,&st)||!S_ISREG(st.st_mode)){close(fd);return 0;}
 EVP_MD_CTX *c=EVP_MD_CTX_new();unsigned char buf[32768];unsigned int n=0;int ok=c&&EVP_DigestInit_ex(c,EVP_sha256(),NULL)==1;
 while(ok){ssize_t got=read(fd,buf,sizeof(buf));if(got<0){if(errno==EINTR)continue;ok=0;break;}if(!got)break;ok=EVP_DigestUpdate(c,buf,(size_t)got)==1;}
 if(ok)ok=EVP_DigestFinal_ex(c,out,&n)==1&&n==32;
 EVP_MD_CTX_free(c);close(fd);return ok;
}
static int hexeq(const unsigned char a[32],const char *s){
 static const char hex[]="0123456789abcdef";if(!s||strlen(s)!=64)return 0;
 for(size_t i=0;i<32;i++)if(s[2*i]!=hex[a[i]>>4]||s[2*i+1]!=hex[a[i]&15])return 0;
 return 1;
}
static int cmp(const void *a,const void *b){
 const char *x=*(const char*const*)a,*y=*(const char*const*)b;
 /* Sort by key, not full name=value (prefix keys are distinct). */
 size_t nx=strcspn(x,"="),ny=strcspn(y,"="),n=nx<ny?nx:ny;
 int v=memcmp(x,y,n);return v?v:(nx>ny)-(nx<ny);
}
static int env_hash(unsigned char out[32]){
 size_t n=0;while(environ[n])n++;
 char **list=malloc((n?n:1)*sizeof(*list));if(!list)return 0;
 memcpy(list,environ,n*sizeof(*list));qsort(list,n,sizeof(*list),cmp);
 EVP_MD_CTX *c=EVP_MD_CTX_new();unsigned int size=0;int ok=c&&EVP_DigestInit_ex(c,EVP_sha256(),NULL)==1;
 for(size_t i=0;i<n&&ok;i++){if(i&&cmp(&list[i-1],&list[i])==0){ok=0;break;}ok=EVP_DigestUpdate(c,list[i],strlen(list[i])+1)==1;}
 if(ok)ok=EVP_DigestFinal_ex(c,out,&size)==1&&size==32;
 EVP_MD_CTX_free(c);free(list);return ok;
}
/* Lexical absolute path matches Python os.path.abspath/shutil.which.
 * Reject noncanonical PATH spellings rather than guess their meaning.
 */
static int resolved_name(const char *name,char out[PATH_MAX]){
 char tmp[PATH_MAX],here[PATH_MAX];
 if(name[0]=='/'){if(strlen(name)>=sizeof(tmp))return 0;strcpy(tmp,name);}
 else{if(!getcwd(here,sizeof(here))||snprintf(tmp,sizeof(tmp),"%s/%s",here,name)>=(int)sizeof(tmp))return 0;}
 if(strstr(tmp,"/./")||strstr(tmp,"/../")||strstr(tmp,"//"))return 0;
 struct stat s;
 if(access(tmp,X_OK)||stat(tmp,&s)||!S_ISREG(s.st_mode))return 0;
 strcpy(out,tmp);return 1;
}
static int resolve_bin(const char *name,char out[PATH_MAX]){
 if(strchr(name,'/'))return resolved_name(name,out);
 const char *path=getenv("PATH");if(!path)return 0;
 while(path){const char *sep=strchr(path,':');size_t n=sep?(size_t)(sep-path):strlen(path);
  char tmp[PATH_MAX];if(n+strlen(name)+2<sizeof(tmp)){
   if(n){memcpy(tmp,path,n);tmp[n]='/';strcpy(tmp+n+1,name);}else strcpy(tmp,name);
   struct stat s;if(access(tmp,X_OK)==0&&!stat(tmp,&s)&&S_ISREG(s.st_mode))return resolved_name(tmp,out);
  }
  path=sep?sep+1:NULL;
 }return 0;
}
static int stat_matches(const char *path,const char *expected){
 struct stat s;char value[256];if(stat(path,&s))return 0;
 __int128 mt=(__int128)s.st_mtim.tv_sec*1000000000+s.st_mtim.tv_nsec,ct=(__int128)s.st_ctim.tv_sec*1000000000+s.st_ctim.tv_nsec;
 if(mt<LLONG_MIN||mt>LLONG_MAX||ct<LLONG_MIN||ct>LLONG_MAX)return 0;
 int n=snprintf(value,sizeof(value),"%llu,%llu,%llu,%lld,%lld,%lld",
 (unsigned long long)s.st_dev,(unsigned long long)s.st_ino,(unsigned long long)s.st_mode,(long long)s.st_size,
 (long long)mt,(long long)ct);
 return n>0&&(size_t)n<sizeof(value)&&expected&&!strcmp(value,expected);
}
static int miss(const char *portal,const char *root,const char *cc,const char *opt){
 char *args[]={(char*)portal,"cached-build","--project",(char*)root,"--cc",(char*)cc,"--opt",(char*)opt,"--native-guard",NULL};
 execv(portal,args);perror("portal cached-build");return 1;
}
static int probe(const char *file,const char *portal,const char *root,const char *cc,const char *opt){
 int fd=open(file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);if(fd<0)return 0;
 struct stat s;if(fstat(fd,&s)||!S_ISREG(s.st_mode)||s.st_uid!=getuid()||(s.st_mode&077)||s.st_size<64||s.st_size>(off_t)(LIMIT+32)){close(fd);return 0;}
 size_t n=(size_t)s.st_size,got=0;unsigned char *data=malloc(n);if(!data){close(fd);return 0;}
 while(got<n){ssize_t k=read(fd,data+got,n-got);if(k<0&&errno==EINTR)continue;if(k<=0)break;got+=(size_t)k;}close(fd);
 unsigned char hash[32];int ok=0;
 if(got!=n||!hash_bytes(data,n-32,hash)||memcmp(hash,data+n-32,32))goto done;
 cursor=data;end=data+n-32;
 const char *magic=field(),*source=field(),*p=field(),*r=field(),*compiler=field(),*o=field(),*python=field(),*cwd=field(),*env=field(),*output=field();
 char resolved[PATH_MAX],here[PATH_MAX];
 if(!magic||strcmp(magic,"PORTAL-NATIVE-GUARD-1")||!source||strcmp(source,PORTAL_GUARD_SOURCE_SHA)||!p||strcmp(p,portal)||!r||strcmp(r,root)||!compiler||!o||strcmp(o,opt)||!python||!cwd||!env||!output)goto done;
 if(!resolve_bin(cc,resolved)||strcmp(resolved,compiler)||!resolve_bin("python3",resolved)||strcmp(resolved,python)||!getcwd(here,sizeof(here))||strcmp(here,cwd)||!env_hash(hash)||!hexeq(hash,env))goto done;
 for(;;){const char *tag=field();if(!tag)goto done;
  if(!strcmp(tag,"Z")){if(cursor!=end)goto done;ok=1;printf("Reused %s (native receipt)\n",output);break;}
  const char *path=field();if(!path||path[0]!='/')goto done;
  if(!strcmp(tag,"M")){struct stat st;if(!stat(path,&st)||(errno!=ENOENT&&errno!=ENOTDIR))goto done;}
  else if(!strcmp(tag,"S")){const char *stamp=field();if(!stat_matches(path,stamp))goto done;}
  else if(!strcmp(tag,"H")){const char *want=field();if(!want||!file_hash(path,hash)||!hexeq(hash,want))goto done;}
  else goto done;
 }
done:free(data);return ok;
}
int main(int argc,char **argv){
 if(argc!=3&&argc!=5){fprintf(stderr,"Usage: portal-cache /absolute/path/portal /project [COMPILER OPT]\n");return 2;}
 char portal[PATH_MAX],root[PATH_MAX],file[PATH_MAX],directory[PATH_MAX];
 if(!realpath(argv[1],portal)||!realpath(argv[2],root)){perror("portal-cache path");return 2;}
 const char *cc=argc==5?argv[3]:"gcc",*opt=argc==5?argv[4]:"O2";
 if(strcmp(opt,"O0")&&strcmp(opt,"O1")&&strcmp(opt,"O2")&&strcmp(opt,"O3")&&strcmp(opt,"Os"))return 2;
 if(setenv("PYTHONDONTWRITEBYTECODE","1",1))return 2;
 if(snprintf(directory,sizeof(directory),"%s/.portal",root)>=(int)sizeof(directory)||snprintf(file,sizeof(file),"%s/cached-native.guard",directory)>=(int)sizeof(file))return 2;
 struct stat dir;
 if(!lstat(directory,&dir)&&S_ISDIR(dir.st_mode)&&probe(file,portal,root,cc,opt))return 0;
 return miss(portal,root,cc,opt);
}
