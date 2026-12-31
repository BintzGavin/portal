/* Decimal conversions avoid locale and floating-point intermediates. */
static bool lt_num_parse(S s,I places,I *out,S *err){
 if(places<0||places>18)goto scale;
 size_t i=0;
 bool neg=s.n&&s.p[0]=='-';
 if(neg||(s.n&&s.p[0]=='+'))i++;
 if(i==s.n||!lt_decimal_digit(s.p[i]))goto syntax;
 uint64_t n=0,limit=(uint64_t)INT64_MAX+(uint64_t)neg;
 bool dot=false,up=false;
 I remain=places;
 for(;i<s.n;i++){
  unsigned char ch=s.p[i];
  if(!dot&&ch=='.'){
   if(i+1==s.n)goto syntax;
   dot=true;continue;
  }
  if(!lt_decimal_digit(ch))goto syntax;
  if(dot&&remain<=0){
   if(remain==0){up=ch>='5';remain=-1;}
   continue;
  }
  unsigned d=ch-'0';
  if(n>(limit-d)/10)goto overflow;
  n=n*10+d;
  if(dot)remain--;
 }
 while(remain>0){
  if(n>limit/10)goto overflow;
  n*=10;remain--;
 }
 if(up){if(n==limit)goto overflow;n++;}
 *out=n>(uint64_t)INT64_MAX?INT64_MIN:neg?-(I)n:(I)n;
 return true;
syntax:*err=lt_s("invalid fixed decimal",sizeof("invalid fixed decimal")-1);return false;
overflow:*err=lt_s("fixed decimal overflow",sizeof("fixed decimal overflow")-1);return false;
scale:*err=lt_s("scale outside 0..18",sizeof("scale outside 0..18")-1);return false;
}
static bool lt_num_text(I n,I places,S *out,S *err){
 if(places<0||places>18){*err=lt_s("scale outside 0..18",sizeof("scale outside 0..18")-1);return false;}
 char tmp[20];S digits=lt_decimal_span(tmp,n);
 size_t sign=n<0,scale=(size_t)places,len=digits.n-sign;
 size_t pad=len<=scale?scale+1-len:0;
 size_t whole=len+pad-scale;
 size_t size=sign+whole+(scale!=0)+scale;
 char *p=lt_alloc(size);
 if(sign)*p='-';
 for(size_t i=0;i<len+pad;i++){
  if(scale&&i==whole)p[sign+i]='.';
  p[sign+i+(i>=whole)]=i<pad?'0':digits.p[sign+i-pad];
 }
 *out=lt_s(p,size);return true;
}
static bool lt_num_try_round(F x,I *out,S *err){
 if(!isfinite(x)||x < -0x1p63 || x>=0x1p63){
  *err=lt_s("rounded value outside i64",sizeof("rounded value outside i64")-1);return false;
 }
 I i=(I)x;
 /* At magnitudes >= 2^52 every binary64 value is already integral. */
 F delta=x-(F)i;
 *out=delta>=0.5?i+1:delta<=-0.5?i-1:i;
 return true;
}
static I lt_num_round(F x){I i;S err;if(!lt_num_try_round(x,&i,&err))lt_fail(err);return i;}
