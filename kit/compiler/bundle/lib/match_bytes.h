/* A nonempty literal pattern. For multiple bytes, prefix lengths bound
   repeated partial matches to linear total work. No global matcher state. */
typedef struct { S pattern; size_t *prefix; } LtBytePattern;
static LtBytePattern lt_parts_pattern(S needle,size_t length){
 size_t *prefix=NULL;
 if(needle.n>1&&needle.n<=length){
  prefix=lt_resize(NULL,needle.n,sizeof(size_t));
  prefix[0]=0;
  for(size_t i=1,j=0;i<needle.n;i++){
   while(j&&needle.p[i]!=needle.p[j])j=prefix[j-1];
   if(needle.p[i]==needle.p[j])j++;
   prefix[i]=j;
  }
 }
 return (LtBytePattern){needle,prefix};
}
static inline size_t lt_parts_next(S s,size_t start,LtBytePattern pat){
 S needle=pat.pattern;
 if(needle.n>s.n-start)return s.n;
 if(needle.n==1){
  const unsigned char *p=memchr(s.p+start,needle.p[0],s.n-start);
  return p?(size_t)(p-s.p):s.n;
 }
 for(size_t i=start,j=0;i<s.n;i++){
  while(j&&s.p[i]!=needle.p[j])j=pat.prefix[j-1];
  if(s.p[i]==needle.p[j])j++;
  if(j==needle.n)return i+1-j;
 }
 return s.n;
}
