#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#define _POSIX_C_SOURCE 200809L
/* Native standard library primitives. No application-specific aggregation. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <limits.h>
#include <errno.h>
#include <math.h>
#include <float.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef LT_DEBUG_SOURCE
#include <execinfo.h>
#endif
typedef int64_t I;
typedef double F;
_Static_assert(sizeof(F)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024, "f64 requires IEEE binary64 double");
typedef struct { const unsigned char *p; size_t n; } S;
typedef struct Region Region;
typedef struct Reader Reader;
typedef union Block Block;
typedef struct StringChunk StringChunk;
#if defined(LT_SHORT_SPAN_REUSE) && defined(__linux__) && defined(__x86_64__) && defined(UINTPTR_MAX) && !defined(PORTAL_COPY_VALUES)
#define LT_SLAB_RANGES 1
#endif
struct StringChunk {StringChunk *next;size_t used,cap;
#ifdef LT_SLAB_RANGES
 uintptr_t range_low,range_high;
#endif
 unsigned char bytes[];
};
struct Region {Block *head; Region *parent; Reader *borrowed_reader; StringChunk *strings;
#ifdef LT_CELL_BORROW
 uint64_t generation;
#endif
};
union Block {max_align_t align; struct {Region *owner; Block *prev,*next; void(*drop)(void*);} h;};
#if defined(LT_PARALLEL) || defined(PORTAL_EMBEDDED_EXPORT)
#include <pthread.h>
static _Thread_local Region lt_root;
static _Thread_local Region *lt_region;
static void lt_thread_init(void){lt_root=(Region){0};lt_region=&lt_root;}
#define LT_TLS _Thread_local
#else
static Region lt_root={0}; static Region *lt_region=&lt_root;
static void lt_thread_init(void){}
#define LT_TLS
#endif
#ifdef LT_TRACK
static LT_TLS size_t lt_blocks,lt_peak_blocks,lt_alloc_calls,lt_readers;
#define LT_BLOCK_ADD() do{lt_alloc_calls++;lt_blocks++;if(lt_blocks>lt_peak_blocks)lt_peak_blocks=lt_blocks;}while(0)
#define LT_BLOCK_DROP() do{lt_blocks--;}while(0)
#define LT_READER_ADD() do{lt_readers++;}while(0)
#define LT_READER_DROP() do{lt_readers--;}while(0)
#else
#define LT_BLOCK_ADD() ((void)0)
#define LT_BLOCK_DROP() ((void)0)
#define LT_READER_ADD() ((void)0)
#define LT_READER_DROP() ((void)0)
#endif
typedef struct { I *p; size_t n,c; Region *owner; } VI;
typedef struct { S *p; size_t n,c; Region *owner; } VS;
/* key.p == NULL marks empty; even empty stored strings have non-null backing. */
typedef struct { S key; I value; } Entry;
typedef struct { Entry *p; size_t n,c; Region *owner; } M;
typedef struct { I key,value; } IEntry;
typedef struct { IEntry *p; unsigned char *used; size_t n,c; Region *owner; } IM;
struct Reader {FILE *f; char *line; size_t cap; Region *borrowed_by;
#ifdef LT_INPUTS
 bool multi_input;
#endif
};
typedef struct {FILE *f;} Writer;
static int lt_argc_; static char **lt_argv_;
static S lt_s(const char *p,size_t n){return (S){(const unsigned char *)p,n};}
#ifdef PORTAL_EMBEDDED_EXPORT
#include <setjmp.h>
/* Narrow trusted numeric/text export profile. Only ordinary region-owned
 * allocations, no host callbacks, scoped tasks, or resource destructors.
 * Unwind while lexical Region frames are live, before the nonlocal jump. */
static LT_TLS jmp_buf lt_embed_target;
static LT_TLS unsigned lt_embed_active;
static LT_TLS size_t lt_embed_error_n;
static LT_TLS unsigned char lt_embed_error[256];
static void lt_arena_end(Region *r);
static void lt_embed_record(S s){
 size_t n=s.n<sizeof(lt_embed_error)?s.n:sizeof(lt_embed_error);
 if(n)memmove(lt_embed_error,s.p,n);lt_embed_error_n=n;
}
static void lt_embed_unwind(S s){
 lt_embed_record(s);
 if(lt_embed_active==2){
  /* A violated runtime cleanup invariant is not a recoverable invocation.
     Quarantine this thread's library state; never touch dead arena links. */
  lt_embed_active=3;lt_region=NULL;
  longjmp(lt_embed_target,1);
 }
 lt_embed_active=2;
 while(lt_region)lt_arena_end(lt_region);
 longjmp(lt_embed_target,1);
}
#endif
static void lt_fail(S s){
#ifdef PORTAL_EMBEDDED_EXPORT
 if(lt_embed_active==1||lt_embed_active==2)lt_embed_unwind(s);
#endif
fwrite(s.p,1,s.n,stderr); fputc('\n',stderr);
#ifdef LT_DEBUG_SOURCE
 void *frames[32]; int n=backtrace(frames,32);
 for(int i=1;i<n;i++)fprintf(stderr,"portal debug frame: %p\n",(void*)((uintptr_t)frames[i]-1));
#endif
 exit(1);}
static void lt_panic(const char *s){lt_fail(lt_s(s,strlen(s)));}
static void *lt_alloc_in(Region *r,size_t n){
 if(n>SIZE_MAX-sizeof(Block))lt_panic("allocation overflow");
 Block *b=malloc(sizeof(Block)+(n?n:1));if(!b)lt_panic("out of memory");
 b->h.owner=r;b->h.prev=NULL;b->h.next=r->head;b->h.drop=NULL;
 if(r->head)r->head->h.prev=b;r->head=b;LT_BLOCK_ADD();return b+1;
}
static void *lt_alloc(size_t n){return lt_alloc_in(lt_region,n);}
static void lt_release(void *p){if(!p)return;Block *b=(Block*)p-1;Region *r=b->h.owner;
 if(b->h.prev)b->h.prev->h.next=b->h.next;else r->head=b->h.next;
 if(b->h.next)b->h.next->h.prev=b->h.prev;
 if(b->h.drop)b->h.drop(p);LT_BLOCK_DROP();free(b);}
static void *lt_resize_in(Region *owner,void *p,size_t n,size_t k){
 if(k&&n>SIZE_MAX/k)lt_panic("allocation overflow");size_t size=n*k;
 if(!p)return lt_alloc_in(owner,size);if(size>SIZE_MAX-sizeof(Block))lt_panic("allocation overflow");
 Block *old=(Block*)p-1;if(old->h.owner!=owner)lt_panic("invalid allocation owner");
 Block *b=realloc(old,sizeof(Block)+(size?size:1));if(!b)lt_panic("out of memory");
 if(b->h.prev)b->h.prev->h.next=b;else owner->head=b;
 if(b->h.next)b->h.next->h.prev=b;return b+1;
}
static void *lt_resize(void *p,size_t n,size_t k){return lt_resize_in(p?((Block*)p-1)->h.owner:lt_region,p,n,k);}
static void lt_arena_begin(Region *r){r->head=NULL;r->parent=lt_region;r->borrowed_reader=NULL;r->strings=NULL;
#ifdef LT_CELL_BORROW
 if(lt_root.generation==UINT64_MAX-1)lt_panic("region generation exhausted");
 r->generation=++lt_root.generation;
#endif
 lt_region=r;}
static void lt_arena_end(Region *r){if(r!=lt_region)lt_panic("arena order");if(r->borrowed_reader)r->borrowed_reader->borrowed_by=NULL;while(r->head)lt_release(r->head+1);while(r->strings){StringChunk *c=r->strings;r->strings=c->next;LT_BLOCK_DROP();free(c);}lt_region=r->parent;}
/* Cumulative address envelope of this linked suffix, conservative after
   unlinking. It can only reject impossible membership; it never proves a
   positive alias or dereferences a candidate address. No external cache. */
static inline void lt_string_link(Region *r,StringChunk *c){
#ifdef LT_SLAB_RANGES
 uintptr_t low=(uintptr_t)c->bytes,high=c->cap>UINTPTR_MAX-low?UINTPTR_MAX:low+c->cap;
 StringChunk *old=r->strings;
 if(old){if(old->range_low<low)low=old->range_low;if(old->range_high>high)high=old->range_high;}
 c->range_low=low;c->range_high=high;
#endif
 c->next=r->strings;r->strings=c;
}
/* Strings copied to a region are immutable and never individually released.
   A separate bump slab avoids one allocator call and block header per string. */
static unsigned char *lt_string_space_in(Region *r,size_t n){
 StringChunk *c=r->strings;
 if(!c||n>c->cap-c->used){
  size_t cap=n>16384?n:16384;
  if(cap>SIZE_MAX-sizeof(*c))lt_panic("allocation overflow");
  c=malloc(sizeof(*c)+cap);if(!c)lt_panic("out of memory");
  #ifdef LT_SHORT_SPAN_REUSE
  *c=(StringChunk){.cap=cap};lt_string_link(r,c);LT_BLOCK_ADD();
#else
  *c=(StringChunk){.next=r->strings,.cap=cap};r->strings=c;LT_BLOCK_ADD();
#endif
 }
 unsigned char *p=c->bytes+c->used;c->used+=n;return p;
}
static S lt_copy_in(Region *r,S s){
 if(!s.n)return lt_s("",0);
 unsigned char *p=lt_string_space_in(r,s.n);memcpy(p,s.p,s.n);return (S){p,s.n};
}
/* Newly constructed immutable spans are never individually freed. Reuse
   an existing region slab or pool a small span; large spans keep Block
   ownership (and existing overflow checks). A nested arena with no slab
   keeps the prior small allocation path instead of forcing a 16 KiB slab
   for a potentially single short-lived string. */
static unsigned char *lt_immutable_space(size_t n){
 if(n>16384||!n||(!lt_region->strings&&lt_region!=&lt_root))return lt_alloc(n);
 return lt_string_space_in(lt_region,n);
}
#include "runtime_i64.h"
/* Recoverable checked arithmetic. Keep the existing trapping operators and
   their signed-64-bit semantics; errors are immutable static string views. */
static bool lt_i64_error(S *err,const char *text,size_t size){*err=lt_s(text,size);return false;}
#define LT_I64_ERROR(e,text) lt_i64_error(e,text,sizeof(text)-1)
static bool lt_try_i64_add(I a,I b,I *out,S *err){
 I v;if(__builtin_add_overflow(a,b,&v))return LT_I64_ERROR(err,"i64 overflow");
 *out=v;return true;
}
static bool lt_try_i64_sub(I a,I b,I *out,S *err){
 I v;if(__builtin_sub_overflow(a,b,&v))return LT_I64_ERROR(err,"i64 overflow");
 *out=v;return true;
}
static bool lt_try_i64_mul(I a,I b,I *out,S *err){
 I v;if(__builtin_mul_overflow(a,b,&v))return LT_I64_ERROR(err,"i64 overflow");
 *out=v;return true;
}
static bool lt_try_i64_div(I a,I b,I *out,S *err){
 if(!b)return LT_I64_ERROR(err,"i64 division by zero");
 if(a==INT64_MIN&&b==-1)return LT_I64_ERROR(err,"i64 overflow");
 *out=a/b;return true;
}
static bool lt_try_i64_mod(I a,I b,I *out,S *err){
 if(!b)return LT_I64_ERROR(err,"i64 modulo by zero");
 if(a==INT64_MIN&&b==-1)return LT_I64_ERROR(err,"i64 overflow");
 *out=a%b;return true;
}
static bool lt_try_i64_neg(I a,I *out,S *err){return lt_try_i64_sub(0,a,out,err);}
#undef LT_I64_ERROR

/* Finite-only IEEE-754 binary64. Default C startup locale/rounding are unchanged.
   Underflow rounds naturally (signed zero/subnormal); overflow and zero divisor reject.
   The typed result variants keep data-domain failures recoverable. */
static bool lt_f64_checked(F v,F *out,S *err){
 if(!isfinite(v)){*err=lt_s("nonfinite f64 result",sizeof("nonfinite f64 result")-1);return false;}
 *out=v;return true;
}
static bool lt_try_f64_add(F a,F b,F *out,S *err){return lt_f64_checked(a+b,out,err);}
static bool lt_try_f64_sub(F a,F b,F *out,S *err){return lt_f64_checked(a-b,out,err);}
static bool lt_try_f64_mul(F a,F b,F *out,S *err){return lt_f64_checked(a*b,out,err);}
static bool lt_try_f64_div(F a,F b,F *out,S *err){
 if(b==0.0){*err=lt_s("f64 division by zero",sizeof("f64 division by zero")-1);return false;}
 return lt_f64_checked(a/b,out,err);
}
static F lt_f64_add(F a,F b){F out;S err;if(!lt_try_f64_add(a,b,&out,&err))lt_fail(err);return out;}
static F lt_f64_sub(F a,F b){F out;S err;if(!lt_try_f64_sub(a,b,&out,&err))lt_fail(err);return out;}
static F lt_f64_mul(F a,F b){F out;S err;if(!lt_try_f64_mul(a,b,&out,&err))lt_fail(err);return out;}
static F lt_f64_div(F a,F b){F out;S err;if(!lt_try_f64_div(a,b,&out,&err))lt_fail(err);return out;}
static bool lt_f64_to_i64(F x,I *out,S *err){
 if(!isfinite(x)||x < -0x1p63 || x>=0x1p63){*err=lt_s("f64 outside i64 range",sizeof("f64 outside i64 range")-1);return false;}
 I v=(I)x;
 if((F)v!=x){*err=lt_s("f64 is not integral",sizeof("f64 is not integral")-1);return false;}
 *out=v;return true;
}
static bool lt_i64_to_f64(I x,F *out,S *err){
 F v=(F)x;
 if(v>=0x1p63 || (I)v!=x){*err=lt_s("i64 is not exactly representable as f64",sizeof("i64 is not exactly representable as f64")-1);return false;}
 *out=v;return true;
}
static bool lt_decimal_digit(unsigned char c){return c>='0'&&c<='9';}
static bool lt_decimal_lexeme(S s){
 size_t i=0;if(i<s.n&&s.p[i]=='-')i++;
 if(i==s.n||!lt_decimal_digit(s.p[i]))return false;
 if(s.p[i]=='0')i++;
 else while(i<s.n&&lt_decimal_digit(s.p[i]))i++;
 if(i<s.n&&s.p[i]=='.'){i++;if(i==s.n||!lt_decimal_digit(s.p[i]))return false;while(i<s.n&&lt_decimal_digit(s.p[i]))i++;}
 if(i<s.n&&(s.p[i]=='e'||s.p[i]=='E')){i++;if(i<s.n&&(s.p[i]=='+'||s.p[i]=='-'))i++;if(i==s.n||!lt_decimal_digit(s.p[i]))return false;while(i<s.n&&lt_decimal_digit(s.p[i]))i++;}
 return i==s.n;
}
static bool lt_parse_f64(S s,F *out,S *err){
 if(!lt_decimal_lexeme(s)){*err=lt_s("invalid f64 decimal",sizeof("invalid f64 decimal")-1);return false;}
 if(s.n==SIZE_MAX){*err=lt_s("f64 decimal too long",sizeof("f64 decimal too long")-1);return false;}
 char small[128];char *z=s.n<sizeof small?small:lt_alloc(s.n+1);memcpy(z,s.p,s.n);z[s.n]=0;
 char *end;F x=strtod(z,&end);bool consumed=end==z+s.n;if(z!=small)lt_release(z);
 if(!consumed){*err=lt_s("invalid f64 decimal",sizeof("invalid f64 decimal")-1);return false;}
 return lt_f64_checked(x,out,err);
}
static S lt_f64_text(F x){
 if(!isfinite(x))lt_panic("nonfinite f64");
 char z[64];int n=snprintf(z,sizeof z,"%.17g",x);
 if(n<1||n>=(int)sizeof z)lt_panic("f64 formatting failed");
 return lt_copy_in(lt_region,lt_s(z,(size_t)n));
}
static bool lt_f64_signbit(F x){return signbit(x)!=0;}

static I lt_argc(void){return lt_argc_;}
static S lt_arg(I i){if(i<0||i>=lt_argc_)lt_panic("argument index");return lt_s(lt_argv_[i],strlen(lt_argv_[i]));}
static I lt_len(S s){if(s.n>INT64_MAX)lt_panic("string too long");return (I)s.n;}
static I lt_byte(S s,I i){if(i<0||(uint64_t)i>=s.n)lt_panic("byte index");return s.p[i];}
/* Safe fixed-width binary loads: unaligned input, explicit byte order.
   Offsets are i64; validate before pointer arithmetic, using subtraction
   instead of unchecked offset+width. No UTF-8 interpretation. */
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_unsigned_bits(S s,I pos,unsigned width,bool be,uint64_t *out,S *err){
 if(pos<0 || width>s.n || (uint64_t)pos>s.n-width){*err=lt_s("binary read bounds",18);return false;}
 const unsigned char *p=s.p+(size_t)pos;
 uint64_t x=0;
#if !defined(LT_PORTABLE_READS) && defined(__BYTE_ORDER__) && defined(__ORDER_LITTLE_ENDIAN__) && defined(__ORDER_BIG_ENDIAN__) && (__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__ || __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__) && (defined(__GNUC__) || defined(__clang__))
 /* memcpy supports an arbitrary byte offset without alignment or alias assumptions. */
 bool swap=be != (__BYTE_ORDER__==__ORDER_BIG_ENDIAN__);
 switch(width){
 case 1:x=p[0];break;
 case 2:{uint16_t v;memcpy(&v,p,sizeof(v));x=swap?__builtin_bswap16(v):v;break;}
 case 4:{uint32_t v;memcpy(&v,p,sizeof(v));x=swap?__builtin_bswap32(v):v;break;}
 case 8:{uint64_t v;memcpy(&v,p,sizeof(v));x=swap?__builtin_bswap64(v):v;break;}
 default:lt_panic("invalid binary width");
 }
#else
 for(unsigned i=0;i<width;i++)x=(x<<8)|p[be?i:width-1-i];
#endif
 *out=x;
 return true;
}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_bits(S s,I pos,unsigned width,bool be,I *out,S *err){
 uint64_t x;
 if(!lt_read_unsigned_bits(s,pos,width,be,&x,err))return false;
 /* Preserve legacy unsigned i64 results for widths 1/2/4 and the signed
    two's-complement interpretation for width 8, without a narrowing cast. */
 *out=x<=INT64_MAX?(I)x:-INT64_C(1)-(I)(UINT64_MAX-x);
 return true;
}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u8(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,1,false,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u16_le(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,2,false,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u16_be(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,2,true,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u32_le(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,4,false,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u32_be(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,4,true,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_i64_le(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,8,false,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_i64_be(S s,I pos,I *out,S *err){return lt_read_bits(s,pos,8,true,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u64_le(S s,I pos,uint64_t *out,S *err){return lt_read_unsigned_bits(s,pos,8,false,out,err);}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((always_inline))
#endif
static inline bool lt_read_u64_be(S s,I pos,uint64_t *out,S *err){return lt_read_unsigned_bits(s,pos,8,true,out,err);}
static S lt_slice(S s,I a,I b){if(a<0||b<a||(uint64_t)b>s.n)lt_panic("slice index");return (S){s.p+a,(size_t)(b-a)};}
/* Bounded byte search: returns the exclusive stop if the byte is absent. */
static I lt_find_byte(S s,I start,I stop,I byte){
 if(start<0||stop<start||(uint64_t)stop>s.n)lt_panic("search range");
 if(byte<0||byte>255)lt_panic("search byte");
 if(start==stop)return stop;
 const unsigned char *at=memchr(s.p+start,(unsigned char)byte,(size_t)(stop-start));
 return at?(I)(at-s.p):stop;
}
/* RFC 3629 UTF-8 validation, portable ASCII fast path via memcpy.
   No assumptions about alignment or native byte order. */
static bool lt_valid_utf8(S s){
 const unsigned char *p=s.p;size_t n=s.n;
 while(n){
  if(n>=8){uint64_t word;memcpy(&word,p,8);if(!(word&UINT64_C(0x8080808080808080))){p+=8;n-=8;continue;}}
  unsigned a=p[0];
  if(a<128){p++;n--;continue;}
  size_t k;unsigned lo=128,hi=191;
  if(a>=194&&a<=223)k=2;
  else if(a>=224&&a<=239){k=3;if(a==224)lo=160;if(a==237)hi=159;}
  else if(a>=240&&a<=244){k=4;if(a==240)lo=144;if(a==244)hi=143;}
  else return false;
  if(n<k||p[1]<lo||p[1]>hi)return false;
  for(size_t j=2;j<k;j++)if(p[j]<128||p[j]>191)return false;
  p+=k;n-=k;
 }
 return true;
}
static bool lt_eq(S a,S b){return a.n==b.n&&memcmp(a.p,b.p,a.n)==0;}
static I lt_cmp(S a,S b){size_t n=a.n<b.n?a.n:b.n;int c=memcmp(a.p,b.p,n);return c<0?-1:c>0?1:a.n<b.n?-1:a.n>b.n?1:0;}
static bool lt_try_read_file(S path,S *out,S *err){
 if(memchr(path.p,0,path.n)){*err=lt_s("NUL in path",11);return false;}
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 FILE *f=fopen(name,"rb");lt_release(name);if(!f){*err=lt_s("cannot open input",17);return false;}
#if defined(__linux__) && defined(__x86_64__) && defined(UINTPTR_MAX) && !defined(PORTAL_COPY_VALUES)
 /* File bytes become immutable on successful close. Build an unlinked
    string slab, never a borrowed FILE buffer or a region-visible partial
    value. The existing lt_value_in ownership proof can then reuse/move the
    exact slab instead of copying a whole input for split or collection use. */
 size_t n=0,c=65536;
 StringChunk *chunk=malloc(sizeof(*chunk)+c);if(!chunk)lt_panic("out of memory");LT_BLOCK_ADD();
 for(;;){
  if(n==c){
   if(c>SIZE_MAX/2){free(chunk);LT_BLOCK_DROP();fclose(f);*err=lt_s("file too large",14);return false;}
   c*=2;
   if(c>SIZE_MAX-sizeof(*chunk))lt_panic("allocation overflow");
   StringChunk *grown=realloc(chunk,sizeof(*chunk)+c);if(!grown)lt_panic("out of memory");chunk=grown;
  }
  size_t z=fread(chunk->bytes+n,1,c-n,f);n+=z;
  if(!z){if(ferror(f)){free(chunk);LT_BLOCK_DROP();fclose(f);*err=lt_s("read failed",11);return false;}break;}
 }
 if(fclose(f)){free(chunk);LT_BLOCK_DROP();*err=lt_s("close failed",12);return false;}
 if(!n){free(chunk);LT_BLOCK_DROP();*out=lt_s("",0);return true;}
 /* A shrink is optional; no pointer has been published. Seal the logical
    capacity at n even if realloc cannot shrink. Exact sole-value slabs
    can be rehomed into an active ancestor by the existing proof. */
 if(c!=n){StringChunk *small=realloc(chunk,sizeof(*chunk)+n);if(small)chunk=small;}
 #ifdef LT_SHORT_SPAN_REUSE
 *chunk=(StringChunk){.used=n,.cap=n};
 lt_string_link(lt_region,chunk);*out=(S){chunk->bytes,n};return true;
#else
 *chunk=(StringChunk){.next=lt_region->strings,.used=n,.cap=n};
 lt_region->strings=chunk;*out=(S){chunk->bytes,n};return true;
#endif
#else
 size_t n=0,c=65536;unsigned char *p=lt_alloc(c);
 for(;;){if(n==c){if(c>SIZE_MAX/2){lt_release(p);fclose(f);*err=lt_s("file too large",14);return false;}c*=2;p=lt_resize(p,c,1);}
 size_t z=fread(p+n,1,c-n,f);n+=z;if(!z){if(ferror(f)){lt_release(p);fclose(f);*err=lt_s("read failed",11);return false;}break;}}
 if(fclose(f)){lt_release(p);*err=lt_s("close failed",12);return false;}
 *out=(S){p,n};return true;
#endif
}
static S lt_read_file(S path){S out={0},err={0};if(!lt_try_read_file(path,&out,&err))lt_fail(err);return out;}
#ifdef LT_INPUTS
/* Count live input descriptors, not unexpired reader objects. Each handle
   remains a distinct tombstone after close until its region drops. */
static LT_TLS size_t lt_inputs_live;
static void lt_input_closed(Reader *r){
 if(r->multi_input){r->multi_input=false;lt_inputs_live--;}
}
#endif
static void lt_reader_drop(void *p){Reader *r=p;if(r->f)fclose(r->f);
#ifdef LT_INPUTS
 lt_input_closed(r);
#endif
 free(r->line);LT_READER_DROP();}
static bool lt_try_open(S path,Reader **out,S *err){
 if(memchr(path.p,0,path.n)){*err=lt_s("NUL in path",11);return false;}
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 FILE *f=fopen(name,"rb");lt_release(name);if(!f){*err=lt_s("cannot open input",17);return false;}
 Reader *r=lt_alloc(sizeof(Reader));*r=(Reader){.f=f};((Block*)r-1)->h.drop=lt_reader_drop;LT_READER_ADD();*out=r;return true;
}
#ifdef LT_REGULAR_READ
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
/* One live regular reader allocation per worker item/lexical region.
   A close marks the handle closed, but the single-open slot remains reserved
   until its owning region drops the handle. Pure parallel_map cannot call it. */
static LT_TLS size_t lt_regular_open;
static void lt_regular_reader_drop(void *p){lt_reader_drop(p);lt_regular_open--;}
static bool lt_checked_regular(S path,Reader **out,S *err){
 if(path.n==SIZE_MAX||memchr(path.p,0,path.n)){*err=lt_s("invalid input path",18);return false;}
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 struct stat before,after;
 if(lstat(name,&before)||!S_ISREG(before.st_mode)){lt_release(name);*err=lt_s("not a regular input file",24);return false;}
 int fd=open(name,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);lt_release(name);
 if(fd<0){*err=lt_s("cannot open input",17);return false;}
 if(fstat(fd,&after)||!S_ISREG(after.st_mode)){close(fd);*err=lt_s("not a regular input file",24);return false;}
 FILE *f=fdopen(fd,"rb");if(!f){close(fd);*err=lt_s("cannot open input",17);return false;}
 Reader *r=lt_alloc(sizeof(Reader));*r=(Reader){.f=f};((Block*)r-1)->h.drop=lt_reader_drop;LT_READER_ADD();*out=r;return true;
}
static bool lt_try_open_regular(S path,Reader **out,S *err){
 if(lt_regular_open){*err=lt_s("regular reader already owned",28);return false;}
 if(!lt_checked_regular(path,out,err))return false;
 ((Block*)*out-1)->h.drop=lt_regular_reader_drop;lt_regular_open++;return true;
}
#ifdef LT_INPUTS
static bool lt_open_input(S path,Reader **out,S *err){
 if(lt_inputs_live>=8){*err=lt_s("input limit reached",19);return false;}
 if(!lt_checked_regular(path,out,err))return false;
 (*out)->multi_input=true;lt_inputs_live++;return true;
}
#endif
#endif
#ifdef LT_RECORD_READ
/* Owned, bounded, delimiter-inclusive byte records for any existing stdio
   stream. Preserve the stdio cursor and never consume beyond a delimiter.
   Overlong records drain through that delimiter; no partial result. */
/* On the existing POSIX targets lock a whole logical record, rather
   than acquire/release stdio's lock per byte. This preserves file-buffer
   cursor semantics and does not bypass the FILE lock. Other targets keep
   ordinary fgetc. */
static int lt_record_getc(FILE *f){
#if defined(__unix__) || defined(__APPLE__)
 return getc_unlocked(f);
#else
 return fgetc(f);
#endif
}
static bool lt_stream_record_locked(FILE *f,I delimiter,I max,S *out,S *err){
 if(delimiter<0||delimiter>255){*err=lt_s("invalid record delimiter",24);return false;}
 if(max<1||max>1048576){*err=lt_s("invalid record bound",20);return false;}
 if(ferror(f)){*err=lt_s("record read failed",18);return false;}
 size_t n=0,cap=0,limit=(size_t)max;unsigned char *p=NULL;
 for(;;){
  int ch=lt_record_getc(f);
  if(ch==EOF){
   if(ferror(f)){lt_release(p);*err=lt_s("record read failed",18);return false;}
   break;
  }
  if(n==limit){
   /* Current byte is part of the invalid record; drain exactly to its delimiter. */
   while(ch!=EOF&&ch!=(int)delimiter)ch=lt_record_getc(f);
   lt_release(p);
   if(ferror(f)){*err=lt_s("record read failed",18);return false;}
   *err=lt_s("record exceeds bound",20);return false;
  }
  if(n==cap){
   size_t next=cap?cap*2:128;
   if(next>limit)next=limit;
   p=lt_resize(p,next,1);cap=next;
  }
  p[n++]=(unsigned char)ch;
  if(ch==(int)delimiter)break;
 }
 if(!n){lt_release(p);*out=lt_s("",0);return true;}
 *out=(S){p,n};return true;
}
static bool lt_stream_record(FILE *f,I delimiter,I max,S *out,S *err){
#if defined(__unix__) || defined(__APPLE__)
 flockfile(f);
#endif
 bool ok=lt_stream_record_locked(f,delimiter,max,out,err);
#if defined(__unix__) || defined(__APPLE__)
 funlockfile(f);
#endif
 return ok;
}
static bool lt_read_record(Reader *r,I delimiter,I max,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 return lt_stream_record(r->f,delimiter,max,out,err);
}
#endif
static bool lt_read_line(Reader *r,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 ssize_t n=getline(&r->line,&r->cap,r->f);
#ifdef LT_GZIP_READER
 /* GNU getline may return a positive prefix and set ferror together. */
 if(ferror(r->f)){*err=lt_s("read failed",11);return false;}
#endif
 if(n<0){if(!feof(r->f)||ferror(r->f)){*err=lt_s("read failed",11);return false;}
 *out=lt_s("",0);return true;}
 *out=lt_copy_in(lt_region,(S){(const unsigned char*)r->line,(size_t)n});return true;
}
/* Explicit read-only borrow of a reusable reader buffer. Compiler
   insists on a lexical arena; the runtime checks active borrows and
   releases them at arena exit before closing resources. A second read
   cannot invalidate any live byte view. Persistent containers copy bytes. */
static bool lt_read_line_view(Reader *r,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(lt_region==&lt_root||lt_region->borrowed_reader||r->borrowed_by){
  *err=lt_s("reader is borrowed",18);return false;
 }
 ssize_t n=getline(&r->line,&r->cap,r->f);
#ifdef LT_GZIP_READER
 /* GNU getline may return a positive prefix and set ferror together. */
 if(ferror(r->f)){*err=lt_s("read failed",11);return false;}
#endif
 if(n<0){if(!feof(r->f)||ferror(r->f)){*err=lt_s("read failed",11);return false;}
 *out=lt_s("",0);return true;}
 r->borrowed_by=lt_region;lt_region->borrowed_reader=r;
 *out=(S){(const unsigned char*)r->line,(size_t)n};return true;
}
/* Recoverable bounded byte streaming. Handle state remains valid after close;
   subsequent operations return errors rather than dereferencing closed FILEs. */
static bool lt_read_chunk(Reader *r,I max,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 if(max<1||max>1048576){*err=lt_s("invalid chunk size",18);return false;}
 unsigned char *p=lt_alloc((size_t)max);
 size_t n=fread(p,1,(size_t)max,r->f);
 if(ferror(r->f)){lt_release(p);*err=lt_s("read failed",11);return false;}
 if(!n){lt_release(p);*out=lt_s("",0);return true;}
 *out=(S){p,n};return true;
}
/* Reusable bounded fread chunk with the existing lexical borrow guard. */
static bool lt_read_chunk_view(Reader *r,I max,S *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(lt_region==&lt_root||lt_region->borrowed_reader||r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 if(max<1||max>1048576){*err=lt_s("invalid chunk size",18);return false;}
 if(r->cap<(size_t)max){char *p=realloc(r->line,(size_t)max);if(!p)lt_panic("out of memory");r->line=p;r->cap=(size_t)max;}
 size_t n=fread(r->line,1,(size_t)max,r->f);
 if(ferror(r->f)){*err=lt_s("read failed",11);return false;}
 if(!n){*out=lt_s("",0);return true;}
 r->borrowed_by=lt_region;lt_region->borrowed_reader=r;
 *out=(S){(const unsigned char*)r->line,n};return true;
}
/* Nonregular streams should retain prompt line-at-a-time delivery. */
static bool lt_reader_regular(Reader *r){struct stat st;return r->f&&fstat(fileno(r->f),&st)==0&&S_ISREG(st.st_mode);}
static bool lt_reader_close(Reader *r,I *out,S *err){
 if(!r->f){*err=lt_s("reader is closed",16);return false;}
 if(r->borrowed_by){*err=lt_s("reader is borrowed",18);return false;}
 FILE *f=r->f;r->f=NULL;
#ifdef LT_INPUTS
 lt_input_closed(r);
#endif
 free(r->line);r->line=NULL;r->cap=0;
 if(fclose(f)){*err=lt_s("close failed",12);return false;}
 *out=0;return true;
}
static void lt_writer_drop(void *p){Writer *w=p;if(w->f)fclose(w->f);}
static bool lt_writer_create(S path,Writer **out,S *err){
 if(path.n==SIZE_MAX||memchr(path.p,0,path.n)){*err=lt_s("invalid output path",19);return false;}
 char *name=lt_alloc(path.n+1);memcpy(name,path.p,path.n);name[path.n]=0;
 /* C11 exclusive create, never truncate or overwrite an existing path. */
 FILE *f=fopen(name,"wbx");lt_release(name);
 if(!f){*err=lt_s("cannot create output",20);return false;}
 Writer *w=lt_alloc(sizeof(*w));w->f=f;((Block*)w-1)->h.drop=lt_writer_drop;*out=w;return true;
}
static bool lt_writer_write(Writer *w,S data,I *out,S *err){
 if(!w->f){*err=lt_s("writer is closed",16);return false;}
 if(data.n>INT64_MAX){*err=lt_s("write too large",15);return false;}
 if(fwrite(data.p,1,data.n,w->f)!=data.n){*err=lt_s("write failed",12);return false;}
 *out=(I)data.n;return true;
}
static bool lt_writer_flush(Writer *w,I *out,S *err){
 if(!w->f){*err=lt_s("writer is closed",16);return false;}
 if(fflush(w->f)){*err=lt_s("flush failed",12);return false;}
 *out=0;return true;
}
static bool lt_writer_close(Writer *w,I *out,S *err){
 if(!w->f){*err=lt_s("writer is closed",16);return false;}
 FILE *f=w->f;w->f=NULL;
 if(fclose(f)){*err=lt_s("close failed",12);return false;}
 *out=0;return true;
}
static void lt_print(S s){if(fwrite(s.p,1,s.n,stdout)!=s.n)lt_panic("write failed");}
static void lt_eprint(S s){if(fwrite(s.p,1,s.n,stderr)!=s.n)lt_panic("stderr write failed");}
static void lt_print_i64(I n){if(printf("%" PRId64,n)<0)lt_panic("write failed");}
static size_t lt_grow(size_t c){if(c>SIZE_MAX/2)lt_panic("capacity overflow");return c?c*2:16;}
static VI *lt_vec_i64(void){VI *v=lt_alloc(sizeof(*v));*v=(VI){.owner=lt_region};return v;}
static VS *lt_vec_str(void){VS *v=lt_alloc(sizeof(*v));*v=(VS){.owner=lt_region};return v;}
static void lt_push_i64(VI *v,I x){if(v->n==v->c){v->c=lt_grow(v->c);v->p=lt_resize_in(v->owner,v->p,v->c,sizeof(I));}v->p[v->n++]=x;}
static void lt_push_str(VS *v,S x){if(v->n==v->c){v->c=lt_grow(v->c);v->p=lt_resize_in(v->owner,v->p,v->c,sizeof(S));}v->p[v->n++]=lt_copy_in(v->owner,x);}
static I lt_get_i64(VI *v,I i){if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");return v->p[i];}
static S lt_get_str(VS *v,I i){if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");return v->p[i];}
static void lt_set_i64(VI *v,I i,I x){if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");v->p[i]=x;}
static I lt_len_i64(VI *v){return (I)v->n;}
static I lt_len_str(VS *v){return (I)v->n;}
static int lt_sort_cmp(const void *a,const void *b){return (int)lt_cmp(*(const S*)a,*(const S*)b);}
static void lt_sort_str(VS *v){if(v->n>1)qsort(v->p,v->n,sizeof(S),lt_sort_cmp);}
static uint64_t lt_hash(S s){uint64_t h=UINT64_C(14695981039346656037);for(size_t i=0;i<s.n;i++){h^=s.p[i];h*=UINT64_C(1099511628211);}return h;}
static size_t lt_slot(Entry *p,size_t c,S key){size_t i=(size_t)lt_hash(key)&(c-1);while(p[i].key.p&&!lt_eq(p[i].key,key))i=(i+1)&(c-1);return i;}
static M *lt_map_str_i64(void){M *m=lt_alloc(sizeof(*m));*m=(M){.owner=lt_region};return m;}
static void lt_rehash(M *m){size_t c=lt_grow(m->c);if(c>SIZE_MAX/sizeof(Entry))lt_panic("map overflow");Entry *p=lt_alloc_in(m->owner,c*sizeof(Entry));memset(p,0,c*sizeof(Entry));
for(size_t i=0;i<m->c;i++)if(m->p[i].key.p)p[lt_slot(p,c,m->p[i].key)]=m->p[i];
lt_release(m->p);m->p=p;m->c=c;}
static void lt_map_put(M *m,S key,I x){
 if(!m->c)lt_rehash(m);
 size_t i=lt_slot(m->p,m->c,key);
 /* Updating a present key does not increase membership. Do not grow a
    threshold-sized table merely to replace its scalar value. */
 if(m->p[i].key.p){m->p[i].value=x;return;}
 if(m->n>=m->c-m->c/4){lt_rehash(m);i=lt_slot(m->p,m->c,key);}
 m->n++;m->p[i]=(Entry){lt_copy_in(m->owner,key),x};
}
/* Insert iff absent; existing value is untouched, return false on duplicate. */
static bool lt_map_insert_new(M *m,S key,I x){
 if(!m->c)lt_rehash(m);
 size_t i=lt_slot(m->p,m->c,key);
 if(m->p[i].key.p)return false;
 if(m->n>=m->c-m->c/4){lt_rehash(m);i=lt_slot(m->p,m->c,key);}
 m->n++;m->p[i]=(Entry){lt_copy_in(m->owner,key),x};return true;
}
static I lt_map_get(M *m,S key,I missing){if(!m->c)return missing;size_t i=lt_slot(m->p,m->c,key);return m->p[i].key.p?m->p[i].value:missing;}

/* Open-addressed signed integer map. Occupancy is independent of key bits;
   every signed key is legal. No key string allocation or conversion. */
static uint64_t lt_imap_hash(I key){
 uint64_t z=(uint64_t)key;
 z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
 z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
 return z^(z>>31);
}
static size_t lt_imap_slot(IEntry *p,unsigned char *used,size_t c,I key){
 size_t i=(size_t)lt_imap_hash(key)&(c-1);
 while(used[i]&&p[i].key!=key)i=(i+1)&(c-1);
 return i;
}
static IM *lt_map_i64_i64(void){
 IM *m=lt_alloc(sizeof(*m));*m=(IM){.owner=lt_region};return m;
}
static void lt_imap_grow(IM *m){
 size_t c=lt_grow(m->c);
 if(c>SIZE_MAX/sizeof(IEntry))lt_panic("map overflow");
 IEntry *p=lt_alloc_in(m->owner,c*sizeof(IEntry));
 unsigned char *used=lt_alloc_in(m->owner,c);
 memset(used,0,c);
 for(size_t i=0;i<m->c;i++)if(m->used[i]){
  size_t j=lt_imap_slot(p,used,c,m->p[i].key);
  p[j]=m->p[i];used[j]=1;
 }
 lt_release(m->p);lt_release(m->used);
 m->p=p;m->used=used;m->c=c;
}
static size_t lt_imap_entry(IM *m,I key,bool *present){
 if(!m->c)lt_imap_grow(m);
 size_t i=lt_imap_slot(m->p,m->used,m->c,key);
 *present=m->used[i]!=0;
 if(!*present){
  if(m->n>=m->c-m->c/4){
   lt_imap_grow(m);i=lt_imap_slot(m->p,m->used,m->c,key);
  }
  m->p[i].key=key;m->used[i]=1;m->n++;
 }
 return i;
}
static void lt_imap_store(IM *m,I key,I value){
 bool present;size_t i=lt_imap_entry(m,key,&present);m->p[i].value=value;
}
static bool lt_imap_add(IM *m,I key,I value){
 bool present;size_t i=lt_imap_entry(m,key,&present);
 if(present)return false;m->p[i].value=value;return true;
}
static I lt_imap_get(IM *m,I key,I missing){
 if(!m->c)return missing;
 size_t i=lt_imap_slot(m->p,m->used,m->c,key);
 return m->used[i]?m->p[i].value:missing;
}
static bool lt_imap_find(IM *m,I key,I *out,S *err){
 if(m->c){size_t i=lt_imap_slot(m->p,m->used,m->c,key);
  if(m->used[i]){*out=m->p[i].value;return true;}}
 *err=lt_s("map key missing",15);return false;
}
static bool lt_imap_erase(IM *m,I key){
 if(!m->c)return false;
 size_t mask=m->c-1,h=lt_imap_slot(m->p,m->used,m->c,key);
 if(!m->used[h])return false;
 m->n--;
 // Back-shift only entries whose linear probe crosses the vacancy.
 for(size_t j=(h+1)&mask;m->used[j];j=(j+1)&mask){
  size_t home=(size_t)lt_imap_hash(m->p[j].key)&mask;
  if(((j-home)&mask)>((h-home)&mask)){m->p[h]=m->p[j];h=j;}
 }
 m->used[h]=0;return true;
}
static I lt_imap_length(IM *m){if(m->n>INT64_MAX)lt_panic("map too large");return (I)m->n;}
static int lt_imap_order(const void *a,const void *b){I x=*(const I*)a,y=*(const I*)b;return (x>y)-(x<y);}
static VI *lt_imap_keys(IM *m){
 VI *v=lt_vec_i64();
 for(size_t i=0;i<m->c;i++)if(m->used[i])lt_push_i64(v,m->p[i].key);
 if(v->n>1)qsort(v->p,v->n,sizeof(I),lt_imap_order);
 return v;
}

static void lt_memory_audit(void){
#ifdef LT_TRACK
 if(lt_blocks||lt_readers)lt_panic("tracked lifetime leak");
 fprintf(stderr,"tracked blocks=%zu readers=%zu peak_blocks=%zu allocation_calls=%zu\n",lt_blocks,lt_readers,lt_peak_blocks,lt_alloc_calls);
#endif
}

/* General local-file transaction primitives, not queue-specific. */
#ifndef LT_NO_TXN
#include <unistd.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#endif
/* Stack-backed builders never pass a stack address to realloc or free.
   On first spill the existing checked allocator validates the larger capacity
   before any copy. Only initialized elements move to the original region. */
static inline void *lt_builder_grow(Region *owner,void *data,size_t used,
                                   size_t capacity,size_t width,bool *scratch){
 if(!*scratch)return lt_resize_in(owner,data,capacity,width);
 if(used>capacity)lt_panic("invalid builder length");
 void *p=lt_resize_in(owner,NULL,capacity,width);
 if(used)memcpy(p,data,used*width);
 *scratch=false;
 return p;
}
typedef struct { unsigned char *p; size_t n,c; Region *owner; bool scratch; } LB;
static LB *lt_buffer_new(void){LB *b=lt_alloc(sizeof(*b));*b=(LB){.owner=lt_region};return b;}
/* Keep allocation and growth off the ordinary append path. */
#if defined(__clang__) || defined(__GNUC__)
__attribute__((noinline))
#endif
static void lt_buffer_grow(LB *b,size_t needed){
 size_t c=b->c?b->c:128;
 while(c<needed){
  if(c>SIZE_MAX/2){c=needed;break;}
  c*=2;
 }
 b->p=lt_builder_grow(b->owner,b->p,b->n,c,1,&b->scratch);
 b->c=c;
}
static inline void lt_buffer_reserve_more(LB *b,size_t n){
 if(n>b->c-b->n){
  if(n>SIZE_MAX-b->n)lt_panic("buffer overflow");
  lt_buffer_grow(b,b->n+n);
 }
}
static inline void lt_buffer_append(LB *b,S s){
 if(!s.n)return;
 lt_buffer_reserve_more(b,s.n);
 memcpy(b->p+b->n,s.p,s.n);
 b->n+=s.n;
}
/* A direct snapshot append can observe the source after growth. No
   callbacks occur between reserve and copy. If both names alias, read
   the updated pointer and copy exactly the original disjoint prefix. */
static inline void lt_buffer_extend(LB *dst,LB *src){
 size_t n=src->n;
 if(!n)return;
 lt_buffer_reserve_more(dst,n);
 memcpy(dst->p+dst->n,src->p,n);
 dst->n+=n;
}
static void lt_buffer_clear(LB *b){b->n=0;}
static void lt_buffer_byte(LB *b,I x){
 if(x<0||x>255)lt_panic("buffer byte out of range");
 unsigned char c=(unsigned char)x;lt_buffer_append(b,(S){&c,1});
}
/* At most 19 magnitude digits plus a sign. No trailing NUL in S.
   Unsigned negation also handles INT64_MIN. Caller owns the scratch. */
static S lt_decimal_span(char s[20],I x){
 char *p=s+20;uint64_t n=(uint64_t)x;
 if(x<0)n=UINT64_C(0)-n;
 /* Convert two digits per unsigned division. memcpy permits unaligned
    destinations, and the byte order is independent of host endianness. */
 static const char pairs[] =
  "0001020304050607080910111213141516171819"
  "2021222324252627282930313233343536373839"
  "4041424344454647484950515253545556575859"
  "6061626364656667686970717273747576777879"
  "8081828384858687888990919293949596979899";
 while(n>=100){
  unsigned r=(unsigned)(n%100);n/=100;p-=2;memcpy(p,pairs+2*r,2);
 }
 if(n>=10){p-=2;memcpy(p,pairs+2*n,2);}
 else *--p=(char)('0'+n);
 if(x<0)*--p='-';
 return lt_s(p,(size_t)(s+20-p));
}
static void lt_buffer_integer(LB *b,I x){
 char s[20];lt_buffer_append(b,lt_decimal_span(s,x));
}
/* For a synchronous, non-retaining read only. Keep empty data non-null. */
static S lt_buffer_view(LB *b){
 return b->n?(S){b->p,b->n}:lt_s("",0);
}
static S lt_buffer_value(LB *b){return lt_copy_in(lt_region,(S){b->p,b->n});}
/* Consume the mutable storage and return an immutable snapshot without copying.
   The former storage remains region-owned until region teardown. */
static S lt_buffer_take(LB *b){
 if(b->scratch)lt_panic("invalid local buffer escape");
 S out={b->p,b->n};b->p=NULL;b->n=b->c=0;
 return out.p?out:lt_s("",0);
}

#ifndef LT_NO_TXN
typedef struct { char *name; int lock; } LT;
/* The region owns the lock handle and closes it automatically if omitted. */
static void lt_txn_drop(void *p){LT *t=p;if(t->lock>=0)close(t->lock);t->lock=-1;}
typedef struct { bool m_ok; bool m_missing; S m_data; LT *m_handle; I m_error; } TR;
static char *lt_path_suffix(S path,const char *post){
 size_t n=strlen(post);if(!path.n||memchr(path.p,0,path.n)||path.n>SIZE_MAX-n-1){errno=EINVAL;return NULL;}
 char *p=lt_alloc(path.n+n+1);memcpy(p,path.p,path.n);memcpy(p+path.n,post,n+1);return p;
}
static I lt_txn_close(LT *t){if(!t||t->lock<0)return EINVAL;int e=close(t->lock);int saved=errno;t->lock=-1;lt_release(t->name);t->name=NULL;return e?saved:0;}
static TR lt_txn_open(S path){
 TR r={.m_data=lt_s("",0)};
 char *name=lt_path_suffix(path,"");if(!name){r.m_error=errno;return r;}
 char *lock=lt_path_suffix(path,".lock");if(!lock){r.m_error=errno;lt_release(name);return r;}
 int fd=open(lock,O_CREAT|O_RDWR|O_CLOEXEC|O_NOFOLLOW,0600);lt_release(lock);
 if(fd<0){r.m_error=errno;lt_release(name);return r;}
 int e;do e=flock(fd,LOCK_EX);while(e&&errno==EINTR);
 if(e){r.m_error=errno;close(fd);lt_release(name);return r;}
 LT *t=lt_alloc(sizeof *t);*t=(LT){name,fd};((Block*)t-1)->h.drop=lt_txn_drop;
 int in=open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
 if(in<0){if(errno==ENOENT){r.m_ok=true;r.m_missing=true;r.m_handle=t;return r;}r.m_error=errno;lt_txn_close(t);return r;}
 struct stat st; if(fstat(in,&st)||!S_ISREG(st.st_mode)){r.m_error=EINVAL;close(in);lt_txn_close(t);return r;}
 LB *b=lt_buffer_new(); unsigned char buf[8192];ssize_t z;
 for(;;){do z=read(in,buf,sizeof buf);while(z<0&&errno==EINTR);if(z<=0)break;lt_buffer_append(b,(S){buf,(size_t)z});}
 if(z<0){r.m_error=errno;close(in);lt_txn_close(t);lt_release(b->p);lt_release(b);return r;}
 if(close(in)){r.m_error=errno;lt_txn_close(t);lt_release(b->p);lt_release(b);return r;}
 r.m_ok=true;r.m_handle=t;r.m_data=(S){b->p?b->p:(const unsigned char *)"",b->n};lt_release(b);return r;
}
/* Return 0 on fully synced publication, errno on failure before rename,
   negative errno if rename succeeded but parent directory flush failed.
   A caller must not promise rollback after a negative result. */
static I lt_txn_write(LT *t,S data){
 if(!t||t->lock<0)return EINVAL;
 char *tmp=lt_path_suffix(lt_s(t->name,strlen(t->name)),".tmp.XXXXXX");
 if(!tmp)return errno;
 int out=mkstemp(tmp);if(out<0){int e=errno;lt_release(tmp);return e;}
 size_t n=0;int err=0;
 while(n<data.n){ssize_t z=write(out,data.p+n,data.n-n);if(z<0&&errno==EINTR)continue;if(z<=0){err=z<0?errno:EIO;break;}n+=(size_t)z;}
 if(!err&&fsync(out))err=errno;
 if(close(out)&&!err)err=errno;
 if(!err&&rename(tmp,t->name))err=errno;
 if(err){unlink(tmp);lt_release(tmp);return err;}
 lt_release(tmp);
 char *dir=lt_path_suffix(lt_s(t->name,strlen(t->name)),"");if(!dir)return -errno;
 char *slash=strrchr(dir,'/');if(slash){if(slash==dir)slash[1]=0;else *slash=0;}else {lt_release(dir);dir=lt_path_suffix(lt_s(".",1),"");}
 int d=open(dir,O_RDONLY|O_CLOEXEC|O_DIRECTORY);lt_release(dir);if(d<0)return -errno;
 if(fsync(d))err=errno;if(close(d)&&!err)err=errno;
 return err?-err:0;
}

typedef struct { bool m_missing; S m_data; LT *m_handle; } TD;
static bool lt_try_txn_open(S path,TD *v,S *error){
 TR r=lt_txn_open(path);
 if(!r.m_ok){*error=lt_s("cannot open local transaction",sizeof("cannot open local transaction")-1);return false;}
 *v=(TD){r.m_missing,r.m_data,r.m_handle};return true;
}
static bool lt_try_txn_write(LT *t,S data,I *v,S *error){
 I r=lt_txn_write(t,data);
 if(r){const char *m=r<0?"snapshot published; directory sync failed":"snapshot commit failed";*error=lt_s(m,strlen(m));return false;}
 *v=0;return true;
}
static bool lt_try_txn_close(LT *t,I *v,S *error){
 if(lt_txn_close(t)){*error=lt_s("lock close failed",sizeof("lock close failed")-1);return false;}
 *v=0;return true;
}

#else
typedef struct LT LT;
typedef struct { bool m_missing; S m_data; LT *m_handle; } TD;
#endif

static size_t lt_concat_size(size_t a,size_t b){if(a>SIZE_MAX-b)lt_panic("concat overflow");size_t n=a+b;if(n>SIZE_MAX-sizeof(Block))lt_panic("allocation overflow");return n;}
static S lt_concat(S a,S b){size_t n=lt_concat_size(a.n,b.n);unsigned char*p=lt_immutable_space(n);memcpy(p,a.p,a.n);memcpy(p+a.n,b.p,b.n);return(S){p,n};}
/* All spans are materialized in source order; their original tree's size
   checks have already run. The final span has ordinary region lifetime. */
static S lt_concat_many(const S *parts,size_t count,size_t n){
 unsigned char *p=lt_immutable_space(n),*dst=p;
 for(size_t i=0;i<count;i++){if(parts[i].n){memcpy(dst,parts[i].p,parts[i].n);dst+=parts[i].n;}}
 return(S){p,n};
}
static void lt_flush(void){if(fflush(stdout))lt_panic("flush failed");}
