/* Finite IEEE wire values, explicit byte order independent of alignment.
   Only emitted on explicit wire API use. No new foreign ABI. */
_Static_assert(sizeof(float)==4 && FLT_RADIX==2 && FLT_MANT_DIG==24 && FLT_MAX_EXP==128 && FLT_MIN_EXP==-125,"wire f32 requires IEEE binary32");
_Static_assert(sizeof(double)==8 && FLT_RADIX==2 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && DBL_MIN_EXP==-1021,"wire f64 requires IEEE binary64");
static bool lt_read_f32_wire(S s,I pos,bool big,float *out,S *err){
 uint64_t v;if(!lt_read_unsigned_bits(s,pos,4,big,&v,err))return false;
 uint32_t bits=(uint32_t)v;
 if((bits&UINT32_C(0x7f800000))==UINT32_C(0x7f800000)){*err=lt_s("nonfinite f32 wire value",sizeof("nonfinite f32 wire value")-1);return false;}
 memcpy(out,&bits,4);return true;
}
static bool lt_read_f64_wire(S s,I pos,bool big,F *out,S *err){
 uint64_t bits;if(!lt_read_unsigned_bits(s,pos,8,big,&bits,err))return false;
 if((bits&UINT64_C(0x7ff0000000000000))==UINT64_C(0x7ff0000000000000)){*err=lt_s("nonfinite f64 wire value",sizeof("nonfinite f64 wire value")-1);return false;}
 memcpy(out,&bits,8);return true;
}
static bool lt_read_f32_le(S s,I pos,float *out,S *err){return lt_read_f32_wire(s,pos,false,out,err);}
static bool lt_read_f32_be(S s,I pos,float *out,S *err){return lt_read_f32_wire(s,pos,true,out,err);}
static bool lt_read_f64_le(S s,I pos,F *out,S *err){return lt_read_f64_wire(s,pos,false,out,err);}
static bool lt_read_f64_be(S s,I pos,F *out,S *err){return lt_read_f64_wire(s,pos,true,out,err);}
static void lt_float_wire_append(LB *b,uint64_t bits,unsigned n,bool big){
 unsigned char z[8];for(unsigned i=0;i<n;i++)z[big?n-1-i:i]=(unsigned char)(bits>>(8*i));
 lt_buffer_append(b,(S){z,n});
}
static bool lt_buffer_write_f32(LB *b,float x,bool big,I *out,S *err){
 uint32_t bits;memcpy(&bits,&x,4);
 if((bits&UINT32_C(0x7f800000))==UINT32_C(0x7f800000)){*err=lt_s("nonfinite f32 wire value",sizeof("nonfinite f32 wire value")-1);return false;}
 lt_float_wire_append(b,bits,4,big);*out=4;return true;
}
static bool lt_buffer_write_f64(LB *b,F x,bool big,I *out,S *err){
 uint64_t bits;memcpy(&bits,&x,8);
 if((bits&UINT64_C(0x7ff0000000000000))==UINT64_C(0x7ff0000000000000)){*err=lt_s("nonfinite f64 wire value",sizeof("nonfinite f64 wire value")-1);return false;}
 lt_float_wire_append(b,bits,8,big);*out=8;return true;
}
