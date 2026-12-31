/* Use the buffered logical stream position, never the underlying fd offset. */
static bool lt_position(Reader *r,bool move,I target,I *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 struct stat st;
 if(fstat(fileno(r->f),&st)||!S_ISREG(st.st_mode)){
  *err=lt_s("not a regular input file",24);return false;
 }
 if(move){
  if(target<0||target>st.st_size){*err=lt_s("invalid offset",14);return false;}
  if(fseeko(r->f,(off_t)target,SEEK_SET)){*err=lt_s("seek failed",11);return false;}
  clearerr(r->f);*out=target;return true;
 }
 off_t pos=ftello(r->f);
 if(pos<0||(uintmax_t)pos>INT64_MAX){*err=lt_s("tell failed",11);return false;}
 *out=(I)pos;return true;
}
