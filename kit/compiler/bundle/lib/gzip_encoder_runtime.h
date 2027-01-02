#if !defined(__linux__) || !defined(__GLIBC__)
#error "gzip encoder requires Linux GNU libc"
#endif
#include <zlib.h>
/* Independent region-owned encoder. The zlib header lives as long as the
   stream. Output belongs to the caller's buffer, never to this handle. */
typedef struct {
 z_stream z;
 gz_header header;
 bool active,failed;
} LTGzipEncoder;
static bool lt_gzip_encoder_error(S *err,const char *msg){*err=lt_s(msg,strlen(msg));return false;}
static void lt_gzip_encoder_drop(void *raw){
 LTGzipEncoder *g=raw;
 if(g->active){(void)deflateEnd(&g->z);g->active=false;}
}
static bool lt_gzip_encoder_begin(I level,LTGzipEncoder **out,S *err){
 if(level< -1||level>9)return lt_gzip_encoder_error(err,"invalid gzip level");
 LTGzipEncoder *g=lt_alloc(sizeof(*g));*g=(LTGzipEncoder){0};
 if(deflateInit2(&g->z,(int)level,Z_DEFLATED,MAX_WBITS+16,8,Z_DEFAULT_STRATEGY)!=Z_OK){
  lt_release(g);return lt_gzip_encoder_error(err,"gzip encoder init failed");
 }
 g->active=true;g->header.os=255; /* zero mtime, no filename/comment */
 ((Block*)g-1)->h.drop=lt_gzip_encoder_drop;
 if(deflateSetHeader(&g->z,&g->header)!=Z_OK){
  lt_release(g);return lt_gzip_encoder_error(err,"gzip encoder header failed");
 }
 *out=g;return true;
}
static bool lt_gzip_encoder_ready(LTGzipEncoder *g,S *err){
 if(g->failed)return lt_gzip_encoder_error(err,"gzip encoder has failed");
 if(!g->active)return lt_gzip_encoder_error(err,"gzip encoder is closed");
 return true;
}
static bool lt_gzip_encoder_pump(LTGzipEncoder *g,LB *b,S input,bool finish,I *out,S *err){
 if(!lt_gzip_encoder_ready(g,err))return false;
 if(input.n>1048576)return lt_gzip_encoder_error(err,"gzip encoder input limit");
 if(!finish&&!input.n){*out=0;return true;}
 const size_t before=b->n;
 unsigned char scratch[32768];
 z_stream *z=&g->z;
 z->next_in=(Bytef*)input.p;z->avail_in=(uInt)input.n;
 for(;;){
  z->next_out=scratch;z->avail_out=sizeof(scratch);
  uInt was=z->avail_in;
  int rc=deflate(z,finish?Z_FINISH:Z_NO_FLUSH);
  size_t made=sizeof(scratch)-z->avail_out;
  /* Do not grow output indefinitely on a broken encoder. The max input
     per call is 1 MiB; zlib's pending data is bounded independently. */
  if(made>2097152-(b->n-before))goto failed;
  if(made)lt_buffer_append(b,(S){scratch,made});
  if(finish){
   if(rc==Z_STREAM_END)break;
   if(rc!=Z_OK||(!made&&z->avail_in==was))goto failed;
  }else{
   if(rc==Z_BUF_ERROR&&!made&&!z->avail_in)break;
   if(rc!=Z_OK)goto failed;
   if(!z->avail_in&&z->avail_out)break;
   if(!made&&z->avail_in==was)goto failed;
  }
 }
 z->next_in=Z_NULL;z->avail_in=0;z->next_out=Z_NULL;z->avail_out=0;
 if(finish){
  int rc=deflateEnd(z);g->active=false;
  if(rc!=Z_OK)goto failed;
 }
 *out=(I)(b->n-before);return true;
failed:
 b->n=before;
 z->next_in=Z_NULL;z->avail_in=0;z->next_out=Z_NULL;z->avail_out=0;
 lt_gzip_encoder_drop(g);g->failed=true;
 return lt_gzip_encoder_error(err,"gzip encoder failed");
}
static bool lt_gzip_encoder_write(LTGzipEncoder *g,LB *b,S input,I *out,S *err){
 return lt_gzip_encoder_pump(g,b,input,false,out,err);
}
static bool lt_gzip_encoder_finish(LTGzipEncoder *g,LB *b,I *out,S *err){
 return lt_gzip_encoder_pump(g,b,lt_s("",0),true,out,err);
}
static bool lt_gzip_encoder_abort(LTGzipEncoder *g,I *out,S *err){
 if(!lt_gzip_encoder_ready(g,err))return false;
 lt_gzip_encoder_drop(g);*out=0;return true;
}
