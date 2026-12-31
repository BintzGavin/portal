/* Small ordinary authoring conveniences, only emitted when requested. */
static bool lt_parse_i64(S s,I *out,S *err){
 size_t i=0;bool negative=false;uint64_t n=0;
 if(s.n&&(s.p[0]=='-'||s.p[0]=='+')){negative=s.p[0]=='-';i++;}
 if(i==s.n){*err=lt_s("expected decimal integer",24);return false;}
 uint64_t limit=negative?UINT64_C(9223372036854775808):UINT64_C(9223372036854775807);
 for(;i<s.n;i++){unsigned char c=s.p[i];if(c<'0'||c>'9'){*err=lt_s("expected decimal integer",24);return false;}unsigned v=c-'0';if(n>(limit-v)/10){*err=lt_s("integer overflow",16);return false;}n=n*10+v;}
 *out=negative?(n==UINT64_C(9223372036854775808)?INT64_MIN:-(I)n):(I)n;return true;
}
static S lt_i64_text(I x){char scratch[20];return lt_copy_in(lt_region,lt_decimal_span(scratch,x));}
