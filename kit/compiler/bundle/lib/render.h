typedef struct { S bytes; size_t width; } LtFormatPart;
static S lt_render_parts(const LtFormatPart *parts,size_t count){
 size_t total=0;
 for(size_t i=0;i<count;i++){
  size_t n=parts[i].bytes.n;
  if(parts[i].width>n)n=parts[i].width;
  if(n>SIZE_MAX-total)lt_panic("formatted string too large");
  total+=n;
 }
 if(!total)return lt_s("",0);
 char *base=lt_alloc(total),*dst=base;
 for(size_t i=0;i<count;i++){
  S s=parts[i].bytes;
  if(parts[i].width>s.n){
   size_t pad=parts[i].width-s.n;
   if(s.n&&*s.p=='-'){*dst++='-';s.p++;s.n--;}
   memset(dst,'0',pad);dst+=pad;
  }
  if(s.n){memcpy(dst,s.p,s.n);dst+=s.n;}
 }
 return lt_s(base,total);
}
