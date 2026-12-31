/* Append one explicitly sized integer in host-independent byte order.
   All domain validation precedes mutation. Allocation failures retain the
   existing buffer primitive's fatal policy; no new recoverable OOM claim. */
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
 unsigned char bytes[8];uint64_t v=(uint64_t)value;
 for(unsigned i=0;i<(unsigned)width;i++)bytes[big_endian?(unsigned)width-1-i:i]=(unsigned char)(v>>(8*i));
 lt_buffer_append(b,(S){bytes,(size_t)width});*out=width;return true;
}
