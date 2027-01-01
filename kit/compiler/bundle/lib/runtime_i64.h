#ifndef LT_I64_HELPERS_H
#define LT_I64_HELPERS_H
static I lt_add(I a,I b){I r;if(__builtin_add_overflow(a,b,&r))lt_panic("i64 overflow");return r;}
static I lt_sub(I a,I b){I r;if(__builtin_sub_overflow(a,b,&r))lt_panic("i64 overflow");return r;}
static I lt_mul(I a,I b){I r;if(__builtin_mul_overflow(a,b,&r))lt_panic("i64 overflow");return r;}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline I lt_div(I a,I b){if(!b||(a==INT64_MIN&&b==-1))lt_panic("invalid division");return a/b;}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline I lt_mod(I a,I b){if(!b||(a==INT64_MIN&&b==-1))lt_panic("invalid modulo");if(a>=0&&b>0&&(b&(b-1))==0)return a&(b-1);return a%b;}
static I lt_neg(I a){return lt_sub(0,a);}

// Explicit two's-complement bit patterns, without implementation-defined
// uint64_t-to-int64_t conversion or undefined signed C shifts.
static inline I lt_bits_signed(uint64_t u){
    return u<=INT64_MAX?(I)u:-1-(I)(UINT64_MAX-u);
}
static inline I lt_bit_not(I a){return lt_bits_signed(~(uint64_t)a);}
static inline I lt_bit_and(I a,I b){return lt_bits_signed((uint64_t)a&(uint64_t)b);}
static inline I lt_bit_or(I a,I b){return lt_bits_signed((uint64_t)a|(uint64_t)b);}
static inline I lt_bit_xor(I a,I b){return lt_bits_signed((uint64_t)a^(uint64_t)b);}
static inline I lt_bit_shl(I a,I b){
    if(b<0||b>=64)lt_panic("i64 shift count outside 0..63");
    return lt_bits_signed((uint64_t)a<<(unsigned)b);
}
static inline I lt_bit_shr(I a,I b){
    if(b<0||b>=64)lt_panic("i64 shift count outside 0..63");
    if(!b)return a;
    uint64_t u=(uint64_t)a>>(unsigned)b;
    if(a<0)u|=UINT64_MAX<<(64-(unsigned)b);
    return lt_bits_signed(u);
}
#endif
