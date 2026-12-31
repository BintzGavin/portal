/* Borrow the process-owned buffered stdin. No close, reopen or fd duplication. */
#include <fcntl.h>
typedef struct {bool active,poisoned;} LTStdinReader;
static bool lt_stdin_claimed;
static void lt_stdin_drop(void *raw){
 LTStdinReader *r=raw;if(r->active){r->active=false;lt_stdin_claimed=false;}LT_READER_DROP();
}
static bool lt_stdin_open(LTStdinReader **out,S *err){
 if(lt_stdin_claimed){*err=lt_s("stdin already borrowed",22);return false;}
 if(fcntl(STDIN_FILENO,F_GETFD)==-1||ferror(stdin)){*err=lt_s("stdin unavailable",17);return false;}
 LTStdinReader *r=lt_alloc(sizeof(*r));*r=(LTStdinReader){.active=true};((Block*)r-1)->h.drop=lt_stdin_drop;lt_stdin_claimed=true;LT_READER_ADD();*out=r;return true;
}
static bool lt_stdin_ready(LTStdinReader *r,I max,S *err){
 if(!r->active){*err=lt_s("stdin reader closed",19);return false;}
 if(r->poisoned||ferror(stdin)){*err=lt_s("stdin reader failed",19);return false;}
 if(max<1||max>1048576){*err=lt_s("invalid stdin bound",19);return false;}
 return true;
}
static bool lt_stdin_read_chunk(LTStdinReader *r,I max,S *out,S *err){
 if(!lt_stdin_ready(r,max,err))return false;
 unsigned char *p=lt_alloc((size_t)max);size_t n=fread(p,1,(size_t)max,stdin);
 if(ferror(stdin)){r->poisoned=true;lt_release(p);*err=lt_s("stdin read failed",17);return false;}
 if(!n){lt_release(p);*out=lt_s("",0);return true;}*out=(S){p,n};return true;
}
static bool lt_stdin_read_line(LTStdinReader *r,I max,S *out,S *err){
 if(!lt_stdin_ready(r,max,err))return false;
 unsigned char *p=lt_alloc((size_t)max);size_t n=0;
 for(;;){
  int ch=fgetc(stdin);
  if(ch==EOF){
   if(ferror(stdin)){r->poisoned=true;lt_release(p);*err=lt_s("stdin read failed",17);return false;}break;
  }
  if(n==(size_t)max){
   /* Drain this invalid line (memory remains bounded) so caller can recover
      and read the next frame; if drain itself fails, poison the handle. */
   while(ch!=EOF&&ch!='\n')ch=fgetc(stdin);
   if(ferror(stdin)){r->poisoned=true;lt_release(p);*err=lt_s("stdin read failed",17);return false;}
   lt_release(p);*err=lt_s("stdin line exceeds bound",24);return false;
  }
  p[n++]=(unsigned char)ch;if(ch=='\n')break;
 }
 if(!n){lt_release(p);*out=lt_s("",0);return true;}*out=(S){p,n};return true;
}
#ifdef LT_RECORD_READ
static bool lt_stdin_read_record(LTStdinReader *r,I delimiter,I max,S *out,S *err){
 if(!lt_stdin_ready(r,max,err))return false;
 bool ok=lt_stream_record(stdin,delimiter,max,out,err);
 if(ferror(stdin))r->poisoned=true;
 return ok;
}
#endif
static bool lt_stdin_close(LTStdinReader *r,I *out,S *err){
 if(!r->active){*err=lt_s("stdin reader closed",19);return false;}
 r->active=false;lt_stdin_claimed=false;*out=0;return true;
}
