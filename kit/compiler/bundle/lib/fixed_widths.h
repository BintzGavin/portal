
/* Fixed width arithmetic. Never rely on C signed overflow, narrow promotions,
   implementation-defined signed narrowing or signed right shifts. */
static inline bool lt_width_parse_magnitude(S s,size_t start,uint64_t max,uint64_t *out){
 if(start>=s.n)return false; uint64_t v=0;
 for(size_t i=start;i<s.n;i++){unsigned char c=s.p[i]; if(c<'0'||c>'9')return false; unsigned d=c-'0';if(d>max||v>(max-d)/10)return false;v=v*10+d;}
 *out=v;return true;
}
static inline bool lt_width_parse_unsigned(S s,uint64_t max,uint64_t *out){return lt_width_parse_magnitude(s,0,max,out);}
static inline bool lt_width_parse_signed(S s,int64_t min,int64_t max,int64_t *out){
 bool neg=s.n&&s.p[0]=='-';size_t start=(s.n&&(s.p[0]=='-'||s.p[0]=='+'))?1:0;
 uint64_t v;if(!lt_width_parse_magnitude(s,start,neg?(uint64_t)(-min):(uint64_t)max,&v))return false;
 *out=neg?-(int64_t)v:(int64_t)v;return true;
}
static inline S lt_width_text_u(uint64_t v) {char b[21];int n=snprintf(b,sizeof(b),"%" PRIu64,v);return lt_copy_in(lt_region,lt_s(b,(size_t)n));}
static inline S lt_width_text_i(int64_t v) {char b[21];int n=snprintf(b,sizeof(b),"%" PRId64,v);return lt_copy_in(lt_region,lt_s(b,(size_t)n));}
static inline uint8_t lt_width_u8_add(uint8_t a,uint8_t b){if((uint64_t)b>(UINT8_MAX-(uint64_t)a))lt_panic("unsigned add overflow");return (uint8_t)((uint64_t)a+(uint64_t)b);}
static inline uint8_t lt_width_u8_sub(uint8_t a,uint8_t b){if(b>a)lt_panic("unsigned sub overflow");return (uint8_t)((uint64_t)a-(uint64_t)b);}
static inline uint8_t lt_width_u8_mul(uint8_t a,uint8_t b){if(b && (uint64_t)a>UINT8_MAX/(uint64_t)b)lt_panic("unsigned mul overflow");return (uint8_t)((uint64_t)a*(uint64_t)b);}
static inline uint8_t lt_width_u8_div(uint8_t a,uint8_t b){if(!b)lt_panic("unsigned division by zero");return (uint8_t)((uint64_t)a/(uint64_t)b);}
static inline uint8_t lt_width_u8_mod(uint8_t a,uint8_t b){if(!b)lt_panic("unsigned division by zero");return (uint8_t)((uint64_t)a%(uint64_t)b);}
static inline uint8_t lt_width_u8_shl(uint8_t a,uint8_t b){if(b>=8)lt_panic("unsigned shift count");return (uint8_t)((uint64_t)a<<(unsigned)b);}
static inline uint8_t lt_width_u8_shr(uint8_t a,uint8_t b){if(b>=8)lt_panic("unsigned shift count");return (uint8_t)((uint64_t)a>>(unsigned)b);}
static inline uint8_t lt_width_u8_and(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a&(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_or(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a|(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_xor(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a^(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_wrap_add(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a+(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_wrap_sub(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a-(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_wrap_mul(uint8_t a,uint8_t b){return (uint8_t)((uint64_t)(uint8_t)a*(uint64_t)(uint8_t)b);}
static inline uint8_t lt_width_u8_not(uint8_t a){return (uint8_t)(~(uint64_t)(uint8_t)a);}
static inline uint16_t lt_width_u16_add(uint16_t a,uint16_t b){if((uint64_t)b>(UINT16_MAX-(uint64_t)a))lt_panic("unsigned add overflow");return (uint16_t)((uint64_t)a+(uint64_t)b);}
static inline uint16_t lt_width_u16_sub(uint16_t a,uint16_t b){if(b>a)lt_panic("unsigned sub overflow");return (uint16_t)((uint64_t)a-(uint64_t)b);}
static inline uint16_t lt_width_u16_mul(uint16_t a,uint16_t b){if(b && (uint64_t)a>UINT16_MAX/(uint64_t)b)lt_panic("unsigned mul overflow");return (uint16_t)((uint64_t)a*(uint64_t)b);}
static inline uint16_t lt_width_u16_div(uint16_t a,uint16_t b){if(!b)lt_panic("unsigned division by zero");return (uint16_t)((uint64_t)a/(uint64_t)b);}
static inline uint16_t lt_width_u16_mod(uint16_t a,uint16_t b){if(!b)lt_panic("unsigned division by zero");return (uint16_t)((uint64_t)a%(uint64_t)b);}
static inline uint16_t lt_width_u16_shl(uint16_t a,uint16_t b){if(b>=16)lt_panic("unsigned shift count");return (uint16_t)((uint64_t)a<<(unsigned)b);}
static inline uint16_t lt_width_u16_shr(uint16_t a,uint16_t b){if(b>=16)lt_panic("unsigned shift count");return (uint16_t)((uint64_t)a>>(unsigned)b);}
static inline uint16_t lt_width_u16_and(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a&(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_or(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a|(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_xor(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a^(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_wrap_add(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a+(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_wrap_sub(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a-(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_wrap_mul(uint16_t a,uint16_t b){return (uint16_t)((uint64_t)(uint16_t)a*(uint64_t)(uint16_t)b);}
static inline uint16_t lt_width_u16_not(uint16_t a){return (uint16_t)(~(uint64_t)(uint16_t)a);}
static inline uint32_t lt_width_u32_add(uint32_t a,uint32_t b){if((uint64_t)b>(UINT32_MAX-(uint64_t)a))lt_panic("unsigned add overflow");return (uint32_t)((uint64_t)a+(uint64_t)b);}
static inline uint32_t lt_width_u32_sub(uint32_t a,uint32_t b){if(b>a)lt_panic("unsigned sub overflow");return (uint32_t)((uint64_t)a-(uint64_t)b);}
static inline uint32_t lt_width_u32_mul(uint32_t a,uint32_t b){if(b && (uint64_t)a>UINT32_MAX/(uint64_t)b)lt_panic("unsigned mul overflow");return (uint32_t)((uint64_t)a*(uint64_t)b);}
static inline uint32_t lt_width_u32_div(uint32_t a,uint32_t b){if(!b)lt_panic("unsigned division by zero");return (uint32_t)((uint64_t)a/(uint64_t)b);}
static inline uint32_t lt_width_u32_mod(uint32_t a,uint32_t b){if(!b)lt_panic("unsigned division by zero");return (uint32_t)((uint64_t)a%(uint64_t)b);}
static inline uint32_t lt_width_u32_shl(uint32_t a,uint32_t b){if(b>=32)lt_panic("unsigned shift count");return (uint32_t)((uint64_t)a<<(unsigned)b);}
static inline uint32_t lt_width_u32_shr(uint32_t a,uint32_t b){if(b>=32)lt_panic("unsigned shift count");return (uint32_t)((uint64_t)a>>(unsigned)b);}
static inline uint32_t lt_width_u32_and(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a&(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_or(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a|(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_xor(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a^(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_wrap_add(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a+(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_wrap_sub(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a-(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_wrap_mul(uint32_t a,uint32_t b){return (uint32_t)((uint64_t)(uint32_t)a*(uint64_t)(uint32_t)b);}
static inline uint32_t lt_width_u32_not(uint32_t a){return (uint32_t)(~(uint64_t)(uint32_t)a);}
static inline uint64_t lt_width_u64_add(uint64_t a,uint64_t b){if((uint64_t)b>(UINT64_MAX-(uint64_t)a))lt_panic("unsigned add overflow");return (uint64_t)((uint64_t)a+(uint64_t)b);}
static inline uint64_t lt_width_u64_sub(uint64_t a,uint64_t b){if(b>a)lt_panic("unsigned sub overflow");return (uint64_t)((uint64_t)a-(uint64_t)b);}
static inline uint64_t lt_width_u64_mul(uint64_t a,uint64_t b){if(b && (uint64_t)a>UINT64_MAX/(uint64_t)b)lt_panic("unsigned mul overflow");return (uint64_t)((uint64_t)a*(uint64_t)b);}
static inline uint64_t lt_width_u64_div(uint64_t a,uint64_t b){if(!b)lt_panic("unsigned division by zero");return (uint64_t)((uint64_t)a/(uint64_t)b);}
static inline uint64_t lt_width_u64_mod(uint64_t a,uint64_t b){if(!b)lt_panic("unsigned division by zero");return (uint64_t)((uint64_t)a%(uint64_t)b);}
static inline uint64_t lt_width_u64_shl(uint64_t a,uint64_t b){if(b>=64)lt_panic("unsigned shift count");return (uint64_t)((uint64_t)a<<(unsigned)b);}
static inline uint64_t lt_width_u64_shr(uint64_t a,uint64_t b){if(b>=64)lt_panic("unsigned shift count");return (uint64_t)((uint64_t)a>>(unsigned)b);}
static inline uint64_t lt_width_u64_and(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a&(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_or(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a|(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_xor(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a^(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_wrap_add(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a+(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_wrap_sub(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a-(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_wrap_mul(uint64_t a,uint64_t b){return (uint64_t)((uint64_t)(uint64_t)a*(uint64_t)(uint64_t)b);}
static inline uint64_t lt_width_u64_not(uint64_t a){return (uint64_t)(~(uint64_t)(uint64_t)a);}
static inline int8_t lt_width_i8_decode(uint64_t x){x&=UINT8_MAX;return (int8_t)(x<=(uint64_t)INT8_MAX?(int64_t)x:(int64_t)x-(INT64_C(1)<<8));}
static inline int8_t lt_width_i8_neg(int8_t a){if(a==INT8_MIN)lt_panic("signed negation overflow");return (int8_t)(-(int64_t)a);}
static inline int8_t lt_width_i8_add(int8_t a,int8_t b){int64_t r=(int64_t)a+(int64_t)b;if(r<INT8_MIN||r>INT8_MAX)lt_panic("signed add overflow");return (int8_t)r;}
static inline int8_t lt_width_i8_sub(int8_t a,int8_t b){int64_t r=(int64_t)a-(int64_t)b;if(r<INT8_MIN||r>INT8_MAX)lt_panic("signed sub overflow");return (int8_t)r;}
static inline int8_t lt_width_i8_mul(int8_t a,int8_t b){int64_t r=(int64_t)a*(int64_t)b;if(r<INT8_MIN||r>INT8_MAX)lt_panic("signed mul overflow");return (int8_t)r;}
static inline int8_t lt_width_i8_div(int8_t a,int8_t b){if(!b|| (a==INT8_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int8_t)((int64_t)a/(int64_t)b);}
static inline int8_t lt_width_i8_mod(int8_t a,int8_t b){if(!b|| (a==INT8_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int8_t)((int64_t)a%(int64_t)b);}
static inline int8_t lt_width_i8_shl(int8_t a,int8_t b){if(b<0||b>=8)lt_panic("signed shift count");return lt_width_i8_decode((uint64_t)(uint8_t)a<<(unsigned)b);}
static inline int8_t lt_width_i8_shr(int8_t a,int8_t b){if(b<0||b>=8)lt_panic("signed shift count");uint64_t x=(uint64_t)(uint8_t)a>>b;if(a<0&&b)x|=((uint64_t)UINT8_MAX^((uint64_t)UINT8_MAX>>b));return lt_width_i8_decode(x);}
static inline int8_t lt_width_i8_and(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a&(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_or(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a|(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_xor(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a^(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_wrap_add(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a+(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_wrap_sub(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a-(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_wrap_mul(int8_t a,int8_t b){return lt_width_i8_decode((uint64_t)(uint8_t)a*(uint64_t)(uint8_t)b);}
static inline int8_t lt_width_i8_not(int8_t a){return lt_width_i8_decode(~(uint64_t)(uint8_t)a);}
static inline int16_t lt_width_i16_decode(uint64_t x){x&=UINT16_MAX;return (int16_t)(x<=(uint64_t)INT16_MAX?(int64_t)x:(int64_t)x-(INT64_C(1)<<16));}
static inline int16_t lt_width_i16_neg(int16_t a){if(a==INT16_MIN)lt_panic("signed negation overflow");return (int16_t)(-(int64_t)a);}
static inline int16_t lt_width_i16_add(int16_t a,int16_t b){int64_t r=(int64_t)a+(int64_t)b;if(r<INT16_MIN||r>INT16_MAX)lt_panic("signed add overflow");return (int16_t)r;}
static inline int16_t lt_width_i16_sub(int16_t a,int16_t b){int64_t r=(int64_t)a-(int64_t)b;if(r<INT16_MIN||r>INT16_MAX)lt_panic("signed sub overflow");return (int16_t)r;}
static inline int16_t lt_width_i16_mul(int16_t a,int16_t b){int64_t r=(int64_t)a*(int64_t)b;if(r<INT16_MIN||r>INT16_MAX)lt_panic("signed mul overflow");return (int16_t)r;}
static inline int16_t lt_width_i16_div(int16_t a,int16_t b){if(!b|| (a==INT16_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int16_t)((int64_t)a/(int64_t)b);}
static inline int16_t lt_width_i16_mod(int16_t a,int16_t b){if(!b|| (a==INT16_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int16_t)((int64_t)a%(int64_t)b);}
static inline int16_t lt_width_i16_shl(int16_t a,int16_t b){if(b<0||b>=16)lt_panic("signed shift count");return lt_width_i16_decode((uint64_t)(uint16_t)a<<(unsigned)b);}
static inline int16_t lt_width_i16_shr(int16_t a,int16_t b){if(b<0||b>=16)lt_panic("signed shift count");uint64_t x=(uint64_t)(uint16_t)a>>b;if(a<0&&b)x|=((uint64_t)UINT16_MAX^((uint64_t)UINT16_MAX>>b));return lt_width_i16_decode(x);}
static inline int16_t lt_width_i16_and(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a&(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_or(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a|(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_xor(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a^(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_wrap_add(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a+(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_wrap_sub(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a-(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_wrap_mul(int16_t a,int16_t b){return lt_width_i16_decode((uint64_t)(uint16_t)a*(uint64_t)(uint16_t)b);}
static inline int16_t lt_width_i16_not(int16_t a){return lt_width_i16_decode(~(uint64_t)(uint16_t)a);}
static inline int32_t lt_width_i32_decode(uint64_t x){x&=UINT32_MAX;return (int32_t)(x<=(uint64_t)INT32_MAX?(int64_t)x:(int64_t)x-(INT64_C(1)<<32));}
static inline int32_t lt_width_i32_neg(int32_t a){if(a==INT32_MIN)lt_panic("signed negation overflow");return (int32_t)(-(int64_t)a);}
static inline int32_t lt_width_i32_add(int32_t a,int32_t b){int64_t r=(int64_t)a+(int64_t)b;if(r<INT32_MIN||r>INT32_MAX)lt_panic("signed add overflow");return (int32_t)r;}
static inline int32_t lt_width_i32_sub(int32_t a,int32_t b){int64_t r=(int64_t)a-(int64_t)b;if(r<INT32_MIN||r>INT32_MAX)lt_panic("signed sub overflow");return (int32_t)r;}
static inline int32_t lt_width_i32_mul(int32_t a,int32_t b){int64_t r=(int64_t)a*(int64_t)b;if(r<INT32_MIN||r>INT32_MAX)lt_panic("signed mul overflow");return (int32_t)r;}
static inline int32_t lt_width_i32_div(int32_t a,int32_t b){if(!b|| (a==INT32_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int32_t)((int64_t)a/(int64_t)b);}
static inline int32_t lt_width_i32_mod(int32_t a,int32_t b){if(!b|| (a==INT32_MIN&&b==-1))lt_panic("signed division overflow or zero");return (int32_t)((int64_t)a%(int64_t)b);}
static inline int32_t lt_width_i32_shl(int32_t a,int32_t b){if(b<0||b>=32)lt_panic("signed shift count");return lt_width_i32_decode((uint64_t)(uint32_t)a<<(unsigned)b);}
static inline int32_t lt_width_i32_shr(int32_t a,int32_t b){if(b<0||b>=32)lt_panic("signed shift count");uint64_t x=(uint64_t)(uint32_t)a>>b;if(a<0&&b)x|=((uint64_t)UINT32_MAX^((uint64_t)UINT32_MAX>>b));return lt_width_i32_decode(x);}
static inline int32_t lt_width_i32_and(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a&(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_or(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a|(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_xor(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a^(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_wrap_add(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a+(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_wrap_sub(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a-(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_wrap_mul(int32_t a,int32_t b){return lt_width_i32_decode((uint64_t)(uint32_t)a*(uint64_t)(uint32_t)b);}
static inline int32_t lt_width_i32_not(int32_t a){return lt_width_i32_decode(~(uint64_t)(uint32_t)a);}
