
/* Finite-only IEEE-754 binary32. Separate rounding at every ordinary
   operator; subnormals and signed zero are valid. Default startup rounding
   is nearest-even on qualified targets. No change to old f64 runtime. */
_Static_assert(sizeof(float)==4 && FLT_RADIX==2 && FLT_MANT_DIG==24 && FLT_MAX_EXP==128 && FLT_MIN_EXP==-125 && FLT_EVAL_METHOD==0,"f32 requires IEEE binary32 and native-width evaluation");
static bool lt_f32_checked(float x,float *out,S *err){
 if(!isfinite(x)){*err=lt_s("nonfinite f32 result",sizeof("nonfinite f32 result")-1);return false;}
 *out=x;return true;
}
static bool lt_try_f32_add(float a,float b,float *out,S *err){volatile float v=a+b;return lt_f32_checked(v,out,err);}
static bool lt_try_f32_sub(float a,float b,float *out,S *err){volatile float v=a-b;return lt_f32_checked(v,out,err);}
static bool lt_try_f32_mul(float a,float b,float *out,S *err){volatile float v=a*b;return lt_f32_checked(v,out,err);}
static bool lt_try_f32_div(float a,float b,float *out,S *err){
 if(b==0.0f){*err=lt_s("f32 division by zero",sizeof("f32 division by zero")-1);return false;}
 volatile float v=a/b;return lt_f32_checked(v,out,err);
}
static float lt_f32_add(float a,float b){float out;S err;if(!lt_try_f32_add(a,b,&out,&err))lt_fail(err);return out;}
static float lt_f32_sub(float a,float b){float out;S err;if(!lt_try_f32_sub(a,b,&out,&err))lt_fail(err);return out;}
static float lt_f32_mul(float a,float b){float out;S err;if(!lt_try_f32_mul(a,b,&out,&err))lt_fail(err);return out;}
static float lt_f32_div(float a,float b){float out;S err;if(!lt_try_f32_div(a,b,&out,&err))lt_fail(err);return out;}
static bool lt_parse_f32(S s,float *out,S *err){
 if(!lt_decimal_lexeme(s)){*err=lt_s("invalid f32 decimal",sizeof("invalid f32 decimal")-1);return false;}
 if(s.n==SIZE_MAX){*err=lt_s("f32 decimal too long",sizeof("f32 decimal too long")-1);return false;}
 char small[128];char *z=s.n<sizeof small?small:lt_alloc(s.n+1);memcpy(z,s.p,s.n);z[s.n]=0;
 char *end;float x=strtof(z,&end);bool consumed=end==z+s.n;if(z!=small)lt_release(z);
 if(!consumed){*err=lt_s("invalid f32 decimal",sizeof("invalid f32 decimal")-1);return false;}
 return lt_f32_checked(x,out,err);
}
static S lt_f32_text(float x){
 if(!isfinite(x))lt_panic("nonfinite f32");
 char z[64];int n=snprintf(z,sizeof z,"%.9g",(double)x);
 if(n<1||n>=(int)sizeof z)lt_panic("f32 formatting failed");
 return lt_copy_in(lt_region,lt_s(z,(size_t)n));
}
static bool lt_f32_signbit(float x){return signbit(x)!=0;}
static bool lt_f32_to_f64(float x,double *out,S *err){return lt_f64_checked((double)x,out,err);}
static bool lt_f64_to_f32(double x,bool rounding,float *out,S *err){
 /* Outside C float's range, avoid even attempting a C cast. The half-ULP
    interval immediately beyond FLT_MAX still rounds to FLT_MAX in binary32;
    the exact tie (and greater) rounds to infinity and is rejected. */
 if(!isfinite(x)||x>=0x1.ffffffp127||x<=-0x1.ffffffp127){*err=lt_s("nonfinite f32 result",sizeof("nonfinite f32 result")-1);return false;}
 float v=x>(double)FLT_MAX?FLT_MAX:x<-(double)FLT_MAX?-FLT_MAX:(float)x;
 if(!rounding&&(double)v!=x){*err=lt_s("not exactly representable as f32",sizeof("not exactly representable as f32")-1);return false;}
 *out=v;return true;
}
static bool lt_int_to_f32_i(int64_t x,float *out,S *err){
 float v=(float)x;
 if((double)v < -0x1p63 || (double)v>=0x1p63 || (int64_t)v!=x){*err=lt_s("integer not exactly representable as f32",sizeof("integer not exactly representable as f32")-1);return false;}
 *out=v;return true;
}
static bool lt_int_to_f32_u(uint64_t x,float *out,S *err){
 float v=(float)x;
 if((double)v<0 || (double)v>=0x1p64 || (uint64_t)v!=x){*err=lt_s("integer not exactly representable as f32",sizeof("integer not exactly representable as f32")-1);return false;}
 *out=v;return true;
}
static bool lt_f32_to_int_i(float x,int64_t *out,S *err){
 double d=(double)x;
 if(!isfinite(d)||d < -0x1p63||d>=0x1p63){*err=lt_s("f32 outside signed integer range",sizeof("f32 outside signed integer range")-1);return false;}
 int64_t v=(int64_t)d;
 if((double)v!=d){*err=lt_s("f32 is not integral",sizeof("f32 is not integral")-1);return false;}
 *out=v;return true;
}
static bool lt_f32_to_int_u(float x,uint64_t *out,S *err){
 double d=(double)x;
 if(!isfinite(d)||d<0||d>=0x1p64){*err=lt_s("f32 outside unsigned integer range",sizeof("f32 outside unsigned integer range")-1);return false;}
 uint64_t v=(uint64_t)d;
 if((double)v!=d){*err=lt_s("f32 is not integral",sizeof("f32 is not integral")-1);return false;}
 *out=v;return true;
}
