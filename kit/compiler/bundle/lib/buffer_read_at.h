/* Append the available prefix of a bounded positional read directly to the
   caller's buffer. A failed syscall never publishes partial tail bytes. */
static bool lt_buffer_read_at(LB *b,Reader *r,I offset,I limit,I *out,S *err){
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
 size_t start=b->n,n=0;
 lt_buffer_reserve_more(b,(size_t)limit);
 while(n<(size_t)limit){
  ssize_t k=pread(fd,b->p+start+n,(size_t)limit-n,(off_t)(offset+(I)n));
  if(k<0){if(errno==EINTR)continue;*err=lt_s("read failed",11);return false;}
  if(!k)break;
  n+=(size_t)k;
 }
 b->n=start+n;*out=(I)n;return true;
}
