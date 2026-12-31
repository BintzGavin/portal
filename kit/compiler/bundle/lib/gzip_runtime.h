#if !defined(__linux__) || !defined(__GLIBC__)
#error "gzip readers require Linux GNU libc"
#endif
#include <zlib.h>
#include <fcntl.h>
/* One independent decoder per FILE. No region pointers in callback state.
   The FILE owns the decoder and source descriptor until close or region drop. */
typedef struct {
 int fd;
 z_stream z;
 uint64_t remaining;
 bool between, done, failed;
 unsigned char input[32768];
} LTGzip;
static ssize_t lt_gzip_read(void *cookie,char *dest,size_t size){
 LTGzip *g=cookie;
 if(g->failed){errno=EIO;return -1;}
 if(g->done||!size)return 0;
 if(size>INT_MAX)size=INT_MAX;
 size_t pos=0;
 z_stream *z=&g->z;
 while(pos<size){
  if(!z->avail_in){
   ssize_t n;
   do n=read(g->fd,g->input,sizeof(g->input));while(n<0&&errno==EINTR);
   if(n<0)goto fail;
   if(!n&&g->between){g->done=true;break;}
   z->next_in=g->input;z->avail_in=(uInt)n;
  }
  if(g->between){
   Bytef *saved=z->next_in;uInt count=z->avail_in;
   if(inflateReset(z)!=Z_OK)goto fail;
   z->next_in=saved;z->avail_in=count;g->between=false;
  }
  /* At the inclusive cap still consume trailers and empty members. A
     probe byte goes only into this uncommitted stdio fill, never to users. */
  uInt cap=(uInt)(size-pos);
  if(cap>g->remaining)cap=(uInt)g->remaining+1;
  z->next_out=(Bytef*)dest+pos;z->avail_out=cap;
  uInt before=z->avail_in;
  int status=inflate(z,Z_NO_FLUSH);
  uInt made=cap-z->avail_out;
  if(made>g->remaining){g->failed=true;errno=EFBIG;return -1;}
  g->remaining-=made;pos+=made;
  if(status==Z_STREAM_END)g->between=true;
  else if(status!=Z_OK||(!made&&z->avail_in==before))goto fail;
 }
 return (ssize_t)pos;
fail:
 g->failed=true;errno=EIO;return -1;
}
static int lt_gzip_close(void *cookie){
 LTGzip *g=cookie;
 int status=inflateEnd(&g->z);
 int result=close(g->fd);
 bool bad=g->failed||status!=Z_OK;
 free(g);
 if(bad){errno=EIO;return -1;}
 return result;
}
static bool lt___g_gzip_open(S path,I limit,Reader **out,S *err){
 if(limit<0){*err=lt_s("negative gzip limit",19);return false;}
 if(path.n==SIZE_MAX||memchr(path.p,0,path.n)){*err=lt_s("invalid gzip path",17);return false;}
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 int fd=open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK|O_NOCTTY);
 lt_release(name);
 struct stat st;
 if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode)){
  if(fd>=0)close(fd);
  *err=lt_s("expected regular gzip file",26);return false;
 }
 LTGzip *g=calloc(1,sizeof(*g));
 if(!g||inflateInit2(&g->z,MAX_WBITS+16)!=Z_OK){
  close(fd);free(g);*err=lt_s("gzip init failed",16);return false;
 }
 g->fd=fd;g->remaining=(uint64_t)limit;
 FILE *stream=fopencookie(g,"r",(cookie_io_functions_t){.read=lt_gzip_read,.close=lt_gzip_close});
 if(!stream){lt_gzip_close(g);*err=lt_s("gzip open failed",16);return false;}
 Reader *r=lt_alloc(sizeof(*r));*r=(Reader){.f=stream};
 ((Block*)r-1)->h.drop=lt_reader_drop;LT_READER_ADD();*out=r;return true;
}
