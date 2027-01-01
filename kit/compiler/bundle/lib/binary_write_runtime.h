/* Append one explicitly sized integer in host-independent byte order.
   All domain validation precedes mutation. Allocation failures retain the
   existing buffer primitive's fatal policy; no new recoverable OOM claim. */
static void lt_buffer_append_bits(LB *b,uint64_t value,unsigned width,bool big_endian){
 unsigned char bytes[8];
 for(unsigned i=0;i<width;i++)bytes[big_endian?width-1-i:i]=(unsigned char)(value>>(8*i));
 lt_buffer_append(b,(S){bytes,(size_t)width});
}
static bool lt_buffer_write_int(LB *b,I value,I width,bool big_endian,bool is_signed,I *out,S *err){
 if(width!=1&&width!=2&&width!=4&&width!=8){*err=lt_s("invalid integer width",sizeof("invalid integer width")-1);return false;}
 unsigned bits=(unsigned)width*8;
 if(is_signed){
  if(bits<64){
   I limit=(I)(UINT64_C(1)<<(bits-1));
   if(value < -limit||value>=limit){*err=lt_s("integer out of range",sizeof("integer out of range")-1);return false;}
  }
 }else{
  if(value<0||(bits<64&&(uint64_t)value>=(UINT64_C(1)<<bits))){*err=lt_s("integer out of range",sizeof("integer out of range")-1);return false;}
 }
 lt_buffer_append_bits(b,(uint64_t)value,(unsigned)width,big_endian);*out=width;return true;
}
/* Unsigned mathematical input; no conversion via the legacy signed API. */
static bool lt_buffer_write_u64(LB *b,uint64_t value,I width,bool big_endian,I *out,S *err){
 if(width!=1&&width!=2&&width!=4&&width!=8){*err=lt_s("invalid integer width",sizeof("invalid integer width")-1);return false;}
 unsigned bits=(unsigned)width*8;
 if(bits<64&&value>=(UINT64_C(1)<<bits)){*err=lt_s("integer out of range",sizeof("integer out of range")-1);return false;}
 lt_buffer_append_bits(b,value,(unsigned)width,big_endian);*out=width;return true;
}
