/* Qualified Linux GNU only; POSIX descriptor-relative traversal, no symlink following. */
#include <dirent.h>
#include <fcntl.h>
typedef struct { I m_kind,m_size; } LTFileMetadata;
typedef struct { VS *m_names; VI *m_kinds,*m_sizes; } LTDirectoryListing;
typedef struct { S name; LTFileMetadata meta; } LTEntry;
static int lt_directory_open(S path){
 if(!path.n || path.n>4096 || memchr(path.p,0,path.n))return -1;
 char buf[4097];memcpy(buf,path.p,path.n);buf[path.n]=0;
 int fd=open(buf[0]=='/'?"/":".",O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return -1;
 char *p=buf;
 while(*p){while(*p=='/')p++;if(!*p)break;char *end=p;while(*end&&*end!='/')end++;char saved=*end;*end=0;
  if(strcmp(p,"..")==0){close(fd);return -1;}
  if(strcmp(p,".")!=0){int next=openat(fd,p,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);close(fd);if(next<0)return -1;fd=next;}
  if(!saved)break;p=end+1;
 }
 return fd;
}
static bool lt_dir_meta(int fd,const char *name,LTFileMetadata *out){
 struct stat st;if(fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW))return false;
 I kind=S_ISREG(st.st_mode)?1:S_ISDIR(st.st_mode)?2:3;
 if(kind==1&&(st.st_size<0||(uintmax_t)st.st_size>INT64_MAX))return false;
 *out=(LTFileMetadata){kind,kind==1?(I)st.st_size:0};return true;
}
static bool lt_stat_entry(S path,S name,LTFileMetadata *out,S *err){
 if(!name.n||name.n>255||memchr(name.p,0,name.n)||memchr(name.p,'/',name.n)||lt_eq(name,lt_s(".",1))||lt_eq(name,lt_s("..",2))){*err=lt_s("invalid entry name",18);return false;}
 int fd=lt_directory_open(path);if(fd<0){*err=lt_s("cannot open directory",21);return false;}
 char n[256];memcpy(n,name.p,name.n);n[name.n]=0;bool ok=lt_dir_meta(fd,n,out);close(fd);
 if(!ok)*err=lt_s("cannot stat entry",17);return ok;
}
static int lt_directory_cmp(const void *a,const void *b){return (int)lt_cmp(((const LTEntry*)a)->name,((const LTEntry*)b)->name);}
static bool lt_list_directory(S path,I max,LTDirectoryListing *out,S *err){
 if(max<1||max>65536){*err=lt_s("directory entry limit invalid",29);return false;}
 int fd=lt_directory_open(path);if(fd<0){*err=lt_s("cannot open directory",21);return false;}
 DIR *d=fdopendir(fd);if(!d){close(fd);*err=lt_s("cannot open directory",21);return false;}
 LTEntry *entries=calloc((size_t)max,sizeof(*entries));if(!entries){closedir(d);*err=lt_s("directory allocation failure",28);return false;}
 size_t count=0;bool ok=true;const char *why="directory read failed";
 for(;;){errno=0;struct dirent *e=readdir(d);if(!e){if(errno)ok=false;break;}
  if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;
  if(count==(size_t)max){ok=false;why="directory entry limit exceeded";break;}
  if(!lt_dir_meta(dirfd(d),e->d_name,&entries[count].meta)){ok=false;why="cannot stat entry";break;}
  size_t n=strlen(e->d_name);if(n>255){ok=false;why="entry name exceeds limit";break;}
  char *name=malloc(n+1);if(!name){ok=false;why="directory allocation failure";break;}
  memcpy(name,e->d_name,n+1);entries[count++].name=lt_s(name,n);
 }
 if(closedir(d)){ok=false;why="directory close failed";}
 if(ok){qsort(entries,count,sizeof(*entries),lt_directory_cmp);out->m_names=lt_vec_str();out->m_kinds=lt_vec_i64();out->m_sizes=lt_vec_i64();
  for(size_t i=0;i<count;i++){lt_push_str(out->m_names,entries[i].name);lt_push_i64(out->m_kinds,entries[i].meta.m_kind);lt_push_i64(out->m_sizes,entries[i].meta.m_size);}
 }else *err=lt_s(why,strlen(why));
 for(size_t i=0;i<count;i++)free((void*)entries[i].name.p);free(entries);return ok;
}
