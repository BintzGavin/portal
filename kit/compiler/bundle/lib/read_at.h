/* Owned positional read. The stream's stdio buffer and EOF flag are untouched.
   A handle can be read only on its owning thread, without concurrent writers. */
static bool lt_read_at(Reader *r,I offset,I limit,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 if(limit<1||limit>1048576){*err=lt_s("invalid chunk size",18);return false;}
 if(offset<0||offset>INT64_MAX-(limit-1)||
    (I)(off_t)(offset+(limit-1))!=offset+(limit-1)){
  *err=lt_s("invalid offset",14);return false;
 }
 int fd=fileno(r->f);
 if(fd<0||(!r->multi_input&&!lt_reader_regular(r))){
  *err=lt_s("not a regular input file",24);return false;
 }
 size_t n=0;
 unsigned char *p=lt_alloc((size_t)limit);
 while(n<(size_t)limit){
  ssize_t k=pread(fd,p+n,(size_t)limit-n,(off_t)(offset+(I)n));
  if(k<0){
   if(errno==EINTR)continue;
   lt_release(p);*err=lt_s("read failed",11);return false;
  }
  if(k==0)break;
  n+=(size_t)k;
 }
 if(!n){lt_release(p);*out=lt_s("",0);}
 else *out=(S){p,n};
 return true;
}
