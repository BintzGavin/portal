/* 0xff marks invalid input. Keep complete validation before allocation. */
static const unsigned char lt_hex_lookup[256]={
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 0,1,2,3,4,5,6,7,8,9,255,255,255,255,255,255,
 255,10,11,12,13,14,15,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,10,11,12,13,14,15,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,
};
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <emmintrin.h>
static bool lt_hex_sse_valid(const unsigned char *p,size_t n){
 const __m128i d0=_mm_set1_epi8('0'-1),d1=_mm_set1_epi8('9'+1);
 const __m128i a0=_mm_set1_epi8('a'-1),a1=_mm_set1_epi8('f'+1),lower=_mm_set1_epi8(32);
 while(n>=16){
  __m128i c=_mm_loadu_si128((const __m128i*)p),l=_mm_or_si128(c,lower);
  __m128i ok=_mm_or_si128(_mm_and_si128(_mm_cmpgt_epi8(c,d0),_mm_cmpgt_epi8(d1,c)),
                         _mm_and_si128(_mm_cmpgt_epi8(l,a0),_mm_cmpgt_epi8(a1,l)));
  if(_mm_movemask_epi8(ok)!=0xffff)return false;
  p+=16;n-=16;
 }
 for(size_t i=0;i<n;i++)if(lt_hex_lookup[p[i]]==255)return false;
 return true;
}
static inline __m128i lt_hex_sse_pairs(__m128i c){
 c=_mm_add_epi8(_mm_and_si128(c,_mm_set1_epi8(15)),
                _mm_and_si128(_mm_cmpgt_epi8(c,_mm_set1_epi8('9')),_mm_set1_epi8(9)));
 return _mm_or_si128(_mm_slli_epi16(_mm_and_si128(c,_mm_set1_epi16(15)),4),_mm_srli_epi16(c,8));
}
static void lt_hex_sse_decode(const unsigned char *p,unsigned char *out,size_t n){
 while(n>=32){
  __m128i a=lt_hex_sse_pairs(_mm_loadu_si128((const __m128i*)p));
  __m128i b=lt_hex_sse_pairs(_mm_loadu_si128((const __m128i*)(p+16)));
  _mm_storeu_si128((__m128i*)out,_mm_packus_epi16(a,b));
  p+=32;out+=16;n-=32;
 }
 if(n>=16){
  __m128i a=lt_hex_sse_pairs(_mm_loadu_si128((const __m128i*)p));
  _mm_storel_epi64((__m128i*)out,_mm_packus_epi16(a,a));
  p+=16;out+=8;n-=16;
 }
 for(size_t i=0;i<n/2;i++)out[i]=(unsigned char)((lt_hex_lookup[p[2*i]]<<4)|lt_hex_lookup[p[2*i+1]]);
}
#endif

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
__attribute__((target("avx2"))) static bool lt_hex_avx_valid(const unsigned char *p,size_t n){
 const __m256i d0=_mm256_set1_epi8('0'-1),d1=_mm256_set1_epi8('9'+1);
 const __m256i a0=_mm256_set1_epi8('a'-1),a1=_mm256_set1_epi8('f'+1),lower=_mm256_set1_epi8(32);
 while(n>=32){
  __m256i c=_mm256_loadu_si256((const __m256i*)p),l=_mm256_or_si256(c,lower);
  __m256i ok=_mm256_or_si256(_mm256_and_si256(_mm256_cmpgt_epi8(c,d0),_mm256_cmpgt_epi8(d1,c)),
                            _mm256_and_si256(_mm256_cmpgt_epi8(l,a0),_mm256_cmpgt_epi8(a1,l)));
  if(_mm256_movemask_epi8(ok)!=-1)return false;
  p+=32;n-=32;
 }
 return lt_hex_sse_valid(p,n);
}
__attribute__((target("avx2"))) static inline __m256i lt_hex_avx_pairs(__m256i c){
 c=_mm256_add_epi8(_mm256_and_si256(c,_mm256_set1_epi8(15)),
                   _mm256_and_si256(_mm256_cmpgt_epi8(c,_mm256_set1_epi8('9')),_mm256_set1_epi8(9)));
 return _mm256_or_si256(_mm256_slli_epi16(_mm256_and_si256(c,_mm256_set1_epi16(15)),4),_mm256_srli_epi16(c,8));
}
__attribute__((target("avx2"))) static void lt_hex_avx_decode(const unsigned char *p,unsigned char *out,size_t n){
 while(n>=64){
  __m256i a=lt_hex_avx_pairs(_mm256_loadu_si256((const __m256i*)p));
  __m256i b=lt_hex_avx_pairs(_mm256_loadu_si256((const __m256i*)(p+32)));
  __m256i packed=_mm256_packus_epi16(a,b);
  _mm256_storeu_si256((__m256i*)out,_mm256_permute4x64_epi64(packed,0xd8));
  p+=64;out+=32;n-=64;
 }
 lt_hex_sse_decode(p,out,n);
}
#endif
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx512f,avx512bw"))) static bool lt_hex_wide_valid(const unsigned char *p,size_t n){
 const __m512i d0=_mm512_set1_epi8('0'),d9=_mm512_set1_epi8(9);
 const __m512i a0=_mm512_set1_epi8('a'),a5=_mm512_set1_epi8(5),lower=_mm512_set1_epi8(32);
 while(n>=64){
  __m512i c=_mm512_loadu_si512((const void*)p),l=_mm512_or_si512(c,lower);
  __mmask64 ok=_mm512_cmple_epu8_mask(_mm512_sub_epi8(c,d0),d9) |
               _mm512_cmple_epu8_mask(_mm512_sub_epi8(l,a0),a5);
  if(ok!=UINT64_MAX)return false;
  p+=64;n-=64;
 }
 return lt_hex_sse_valid(p,n);
}
__attribute__((target("avx512f,avx512bw"))) static void lt_hex_wide_decode(const unsigned char *p,unsigned char *out,size_t n){
 const __m512i low=_mm512_set1_epi8(15),nine=_mm512_set1_epi8(9),digit=_mm512_set1_epi8('9');
 while(n>=64){
  __m512i c=_mm512_loadu_si512((const void*)p);
  __m512i nib=_mm512_and_si512(c,low);
  nib=_mm512_mask_add_epi8(nib,_mm512_cmpgt_epu8_mask(c,digit),nib,nine);
  __m512i pairs=_mm512_or_si512(_mm512_slli_epi16(_mm512_and_si512(nib,_mm512_set1_epi16(15)),4),_mm512_srli_epi16(nib,8));
  _mm256_storeu_si256((__m256i*)out,_mm512_cvtepi16_epi8(pairs));
  p+=64;out+=32;n-=64;
 }
 lt_hex_sse_decode(p,out,n);
}
#endif
static bool lt_codec_hex_decode(S in,S *out,S *error){
 if(!in.n){*out=lt_s("",0);return true;}
 if(in.n%2)goto invalid;
 /* Tiny inputs avoid ISA dispatch and out-of-line vector helpers. */
 if(in.n<16){
  for(size_t i=0;i<in.n;i++)if(lt_hex_lookup[in.p[i]]==255)goto invalid;
  size_t n=in.n/2;unsigned char *p=lt_alloc(n);
  for(size_t i=0;i<n;i++)p[i]=(unsigned char)((lt_hex_lookup[in.p[2*i]]<<4)|lt_hex_lookup[in.p[2*i+1]]);
  *out=(S){p,n};return true;
 }
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
 bool huge=in.n>=512&&__builtin_cpu_supports("avx512f")&&__builtin_cpu_supports("avx512bw");
 bool wide=!huge&&in.n>=128&&__builtin_cpu_supports("avx2");
 if(huge?!lt_hex_wide_valid(in.p,in.n):wide?!lt_hex_avx_valid(in.p,in.n):!lt_hex_sse_valid(in.p,in.n))goto invalid;
 size_t n=in.n/2;unsigned char *p=lt_alloc(n);
 if(huge)lt_hex_wide_decode(in.p,p,in.n);else if(wide)lt_hex_avx_decode(in.p,p,in.n);else lt_hex_sse_decode(in.p,p,in.n);
#else
 for(size_t i=0;i<in.n;i++)if(lt_hex_lookup[in.p[i]]==255)goto invalid;
 size_t n=in.n/2;unsigned char *p=lt_alloc(n);
 for(size_t i=0;i<n;i++)p[i]=(unsigned char)((lt_hex_lookup[in.p[2*i]]<<4)|lt_hex_lookup[in.p[2*i+1]]);
#endif
 *out=(S){p,n};return true;
 invalid:*error=lt_s("invalid hex",11);return false;
}
