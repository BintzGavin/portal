/* Owned bounded JSON tree. Values and decoded keys are immutable bytes in
 * document-private storage, node references are checked document-local IDs. */
#define JD_NONE UINT32_MAX
#define JD_MAX_BYTES ((size_t)16777216)
#define JD_MAX_TEXT ((size_t)33554432)
#define JD_MAX_NODES ((size_t)262144)
#define JD_MAX_DEPTH 256
/* The document limits leave room for a distinct invalid ID. Public
    arguments are checked at full i64 width before any narrowing. */
_Static_assert(JD_MAX_NODES < JD_NONE && JD_MAX_DEPTH <= UINT16_MAX,"JSON limits");
typedef struct { uint32_t *order,*slots; size_t reserved,capacity; } JDIndex;
typedef struct {
 S key,text;
 uint32_t first,last,next,count,parent;
 uint16_t depth,kind;
 JDIndex *aux;
} JDNode;
typedef struct { Region owned; JDNode *p; size_t n,c,text_bytes; } JDoc;
typedef struct { S s; size_t i; JDoc *doc; } JDParser;
static bool jd_error(S *e,const char *s){*e=lt_s(s,strlen(s));return false;}
static void jd_drop(void *raw){
 JDoc *d=raw;while(d->owned.head)lt_release(d->owned.head+1);
 while(d->owned.strings){StringChunk *c=d->owned.strings;d->owned.strings=c->next;LT_BLOCK_DROP();free(c);}
}
static JDoc *jd_new(void){JDoc *d=lt_alloc(sizeof(*d));*d=(JDoc){0};((Block*)d-1)->h.drop=jd_drop;return d;}
static bool jd_copy(JDoc *d,S s,S *out){if(s.n>JD_MAX_TEXT-d->text_bytes)return false;*out=lt_copy_in(&d->owned,s);d->text_bytes+=s.n;return true;}
static bool jd_node(JDoc *d,I kind,S key,S text,unsigned depth,size_t *id){
 if(d->n>=JD_MAX_NODES||depth>JD_MAX_DEPTH||key.n>JD_MAX_TEXT-d->text_bytes||text.n>JD_MAX_TEXT-d->text_bytes-key.n)return false;
 if(d->n==d->c){d->c=lt_grow(d->c);d->p=lt_resize_in(&d->owned,d->p,d->c,sizeof(JDNode));}
 S k,t; if(!jd_copy(d,key,&k)||!jd_copy(d,text,&t))return false;
 *id=d->n++;d->p[*id]=(JDNode){.kind=kind,.key=k,.text=t,.first=JD_NONE,.last=JD_NONE,.next=JD_NONE,.parent=JD_NONE,.depth=depth};return true;
}
/* The sibling chain remains authoritative. Only integer node IDs survive
   growth of the node table. Keys compare decoded bytes, including NUL.
   No content or cache pointer outlives its owning document. */
#define JD_LINEAR_LIMIT 12u
static JDIndex *jd_aux(JDoc *d, JDNode *n){
 if(!n->aux){
  n->aux=lt_alloc_in(&d->owned,sizeof(JDIndex));
  *n->aux=(JDIndex){0};
 }
 return n->aux;
}
static void jd_discard_index(JDNode *n){
 if(!n->aux)return;
 lt_release(n->aux->order);lt_release(n->aux->slots);
 lt_release(n->aux);n->aux=NULL;
}
static size_t jd_probe(JDoc *d, JDIndex *a, S key){
 size_t mask=a->capacity-1,i=(size_t)lt_hash(key)&mask;
 /* A child ID is always positive. Node zero is the document root. */
 while(a->slots[i]&&!lt_eq(d->p[a->slots[i]].key,key))i=(i+1)&mask;
 return i;
}
static void jd_rebuild_keys(JDoc *d,JDNode *n,JDIndex *a){
 size_t c=16;
 while(n->count>c-c/4)c*=2;
 a->capacity=c;
 a->slots=lt_resize_in(&d->owned,a->slots,c,sizeof(uint32_t));
 memset(a->slots,0,c*sizeof(uint32_t));
 for(uint32_t x=n->first;x!=JD_NONE;x=d->p[x].next)
  a->slots[jd_probe(d,a,d->p[x].key)]=x;
}
static size_t jd_member(JDoc *d,JDNode *n,S key){
 if(n->count<JD_LINEAR_LIMIT){
  for(uint32_t x=n->first;x!=JD_NONE;x=d->p[x].next)
   if(lt_eq(key,d->p[x].key))return x;
  return JD_NONE;
 }
 JDIndex *a=jd_aux(d,n);
 if(!a->slots)jd_rebuild_keys(d,n,a);
 uint32_t id=a->slots[jd_probe(d,a,key)];
 return id?id:JD_NONE;
}
static void jd_order_space(JDoc *d,JDIndex *a,uint32_t count){
 size_t cap=a->reserved?a->reserved:16;
 while(cap<count)cap*=2;
 if(cap!=a->reserved){
  a->order=lt_resize_in(&d->owned,a->order,cap,sizeof(uint32_t));
  a->reserved=cap;
 }
}
static size_t jd_at(JDoc *d,JDNode *n,I index){
 if(!n||(n->kind!=1&&n->kind!=4)||index<0||(uint64_t)index>=n->count)return JD_NONE;
 if(index==0)return n->first;
 if((uint64_t)index+1==n->count)return n->last;
 if(index<JD_LINEAR_LIMIT){
  uint32_t x=n->first;
  while(index-->0)x=d->p[x].next;
  return x;
 }
 JDIndex *a=jd_aux(d,n);
 if(!a->order){
  jd_order_space(d,a,n->count);
  size_t i=0;
  for(uint32_t x=n->first;x!=JD_NONE;x=d->p[x].next)a->order[i++]=x;
 }
 return a->order[index];
}
/* Called only after a successful append has linked the new node. */
static void jd_index_append(JDoc *d,JDNode *n,uint32_t id){
 JDIndex *a=n->aux;
 if(!a)return;
 if(a->slots){
  size_t c=a->capacity;
  if(n->count>c-c/4)jd_rebuild_keys(d,n,a);
  else a->slots[jd_probe(d,a,d->p[id].key)]=id;
 }
 if(a->order){
  jd_order_space(d,a,n->count);
  a->order[n->count-1]=id;
 }
}
/* Remove before count or links change. Move only entries whose probe
   passes the hole, including clusters wrapping around the last slot. */
static void jd_index_remove(JDoc *d, JDNode *n, size_t id, size_t rank){
 JDIndex *a=n->aux;
 if(!a)return;
 if(a->slots){
  size_t mask=a->capacity-1,h=jd_probe(d,a,d->p[id].key);
  for(size_t j=(h+1)&mask;a->slots[j];j=(j+1)&mask){
   size_t home=(size_t)lt_hash(d->p[a->slots[j]].key)&mask;
   if(((j-home)&mask)>((h-home)&mask)){a->slots[h]=a->slots[j];h=j;}
  }
  a->slots[h]=0;
 }
 if(a->order&&rank+1<n->count)
  memmove(a->order+rank,a->order+rank+1,(n->count-rank-1)*sizeof(uint32_t));
}
static void jd_link(JDoc *d,size_t parent,size_t child){
 d->p[child].parent=parent;JDNode *p=&d->p[parent];if(p->last==JD_NONE)p->first=child;else d->p[p->last].next=child;p->last=child;p->count++;
 jd_index_append(d,p,(uint32_t)child);
}
static bool jd_digit(unsigned char c){return c>='0'&&c<='9';}
static void jd_ws(JDParser *p){while(p->i<p->s.n){unsigned char c=p->s.p[p->i];if(c!=' '&&c!='\r'&&c!='\n'&&c!='\t')break;p->i++;}}
static bool jd_take(JDParser *p,unsigned char c){if(p->i>=p->s.n||p->s.p[p->i]!=c)return false;p->i++;return true;}
static bool jd_hex4(JDParser *p,unsigned *out){
 if(p->s.n-p->i<4)return false;unsigned v=0;
 for(unsigned j=0;j<4;j++){unsigned char c=p->s.p[p->i++];unsigned x;
 if(c>='0'&&c<='9')x=c-'0';else if(c>='a'&&c<='f')x=c-'a'+10;else if(c>='A'&&c<='F')x=c-'A'+10;else return false;v=v*16+x;}*out=v;return true;
}
static void jd_utf8(LB *b,unsigned v){
 if(v<128){lt_buffer_byte(b,v);return;}
 if(v<2048){lt_buffer_byte(b,192|(v>>6));lt_buffer_byte(b,128|(v&63));return;}
 if(v<65536){lt_buffer_byte(b,224|(v>>12));lt_buffer_byte(b,128|((v>>6)&63));lt_buffer_byte(b,128|(v&63));return;}
 lt_buffer_byte(b,240|(v>>18));lt_buffer_byte(b,128|((v>>12)&63));lt_buffer_byte(b,128|((v>>6)&63));lt_buffer_byte(b,128|(v&63));
}
/* Return exact offset of the next quote, slash, or C0 control byte.
 * All loads are contained in the supplied span. UTF-8 validation remains
 * the existing complete-document check, not a responsibility of this scan. */
static size_t jd_special_scalar(const unsigned char *p,size_t n){
 size_t i=0;while(i<n){unsigned char c=p[i];if(c<32||c=='"'||c=='\\')break;i++;}return i;
}
static size_t jd_special_word(const unsigned char *p,size_t n){
 const uint64_t ones=UINT64_C(0x0101010101010101),high=UINT64_C(0x8080808080808080);
 size_t i=0;
 for(;n-i>=8;i+=8){
  uint64_t w;memcpy(&w,p+i,8);
  uint64_t q=w^UINT64_C(0x2222222222222222),b=w^UINT64_C(0x5c5c5c5c5c5c5c5c);
  /* May report an extra affected lane; scalar check resolves full word. */
  if((((q-ones)&~q)|((b-ones)&~b)|((w-UINT64_C(0x2020202020202020))&~w))&high){
   size_t k=jd_special_scalar(p+i,8);if(k<8)return i+k;
  }
 }
 return i+jd_special_scalar(p+i,n-i);
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <emmintrin.h>
static inline unsigned jd_special_mask(__m128i v){
 __m128i q=_mm_cmpeq_epi8(v,_mm_set1_epi8('"')),b=_mm_cmpeq_epi8(v,_mm_set1_epi8('\\'));
 __m128i c=_mm_cmpeq_epi8(_mm_subs_epu8(v,_mm_set1_epi8(31)),_mm_setzero_si128());
 return (unsigned)_mm_movemask_epi8(_mm_or_si128(_mm_or_si128(q,b),c));
}
static size_t jd_special_sse(const unsigned char *p,size_t n){
 size_t i=0;
 for(;n-i>=16;i+=16){
  unsigned mask=jd_special_mask(_mm_loadu_si128((const __m128i*)(p+i)));
  if(mask)return i+(unsigned)__builtin_ctz(mask);
 }
 return i+jd_special_word(p+i,n-i);
}
#endif

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
__attribute__((target("avx2"))) static size_t jd_special_avx(const unsigned char *p,size_t n){
 size_t i=0;
 for(;n-i>=32;i+=32){
  __m256i v=_mm256_loadu_si256((const __m256i*)(p+i));
  __m256i q=_mm256_cmpeq_epi8(v,_mm256_set1_epi8('"')),b=_mm256_cmpeq_epi8(v,_mm256_set1_epi8('\\'));
  __m256i c=_mm256_cmpeq_epi8(_mm256_subs_epu8(v,_mm256_set1_epi8(31)),_mm256_setzero_si256());
  unsigned mask=(unsigned)_mm256_movemask_epi8(_mm256_or_si256(_mm256_or_si256(q,b),c));
  if(mask)return i+(unsigned)__builtin_ctz(mask);
 }
 return i+jd_special_sse(p+i,n-i);
}
#endif
static inline size_t jd_special(const unsigned char *p,size_t n){
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
 /* Typical small strings finish in the first vector before ISA dispatch. */
 if(n>=16){
  unsigned mask=jd_special_mask(_mm_loadu_si128((const __m128i*)p));
  if(mask)return (unsigned)__builtin_ctz(mask);
  if(n-16>=128&&__builtin_cpu_supports("avx2"))return 16+jd_special_avx(p+16,n-16);
  return 16+jd_special_sse(p+16,n-16);
 }
#endif
 return jd_special_word(p,n);
}
/* Result borrowed input for plain strings, temporary owned decoded bytes otherwise. */
static bool jd_string(JDParser *p,S *out,LB *scratch){
 if(!jd_take(p,'"'))return false;size_t start=p->i;
 p->i+=jd_special(p->s.p+p->i,p->s.n-p->i);
 if(p->i==p->s.n)return false;
 unsigned char c=p->s.p[p->i];
 if(c=='"'){*out=(S){p->s.p+start,p->i-start};p->i++;return true;}
 if(c<32){p->i++;return false;}
 /* The first special byte is a backslash. Preserve ordinary runs by span,
    not one buffer append per byte after the first escape. */
 lt_buffer_append(scratch,(S){p->s.p+start,p->i-start});
 while(p->i<p->s.n){
  p->i++; /* consume the known backslash */
  if(p->i>=p->s.n)return false;c=p->s.p[p->i++];
  switch(c){
   case '"':case '\\':case '/':lt_buffer_byte(scratch,c);break;
   case 'b':lt_buffer_byte(scratch,8);break;case 'f':lt_buffer_byte(scratch,12);break;
   case 'n':lt_buffer_byte(scratch,10);break;case 'r':lt_buffer_byte(scratch,13);break;case 't':lt_buffer_byte(scratch,9);break;
   case 'u':{unsigned v,lo;if(!jd_hex4(p,&v))return false;
    if(v>=0xd800&&v<=0xdbff){if(!jd_take(p,'\\')||!jd_take(p,'u')||!jd_hex4(p,&lo)||lo<0xdc00||lo>0xdfff)return false;v=0x10000+((v-0xd800)<<10)+(lo-0xdc00);}
    else if(v>=0xdc00&&v<=0xdfff)return false;jd_utf8(scratch,v);break;}
   default:return false;
  }
  size_t run=jd_special(p->s.p+p->i,p->s.n-p->i);
  if(run)lt_buffer_append(scratch,(S){p->s.p+p->i,run});p->i+=run;
  if(p->i==p->s.n)return false;
  c=p->s.p[p->i];
  if(c=='"'){p->i++;*out=(S){scratch->p,scratch->n};return true;}
  if(c<32){p->i++;return false;}
 }
 return false;
}
static bool jd_number(JDParser *p,S *out){
 size_t start=p->i;jd_take(p,'-');if(p->i>=p->s.n||!jd_digit(p->s.p[p->i]))return false;
 if(p->s.p[p->i]=='0')p->i++;else while(p->i<p->s.n&&jd_digit(p->s.p[p->i]))p->i++;
 if(jd_take(p,'.')){size_t a=p->i;while(p->i<p->s.n&&jd_digit(p->s.p[p->i]))p->i++;if(a==p->i)return false;}
 if(p->i<p->s.n&&(p->s.p[p->i]=='e'||p->s.p[p->i]=='E')){p->i++;if(p->i<p->s.n&&(p->s.p[p->i]=='+'||p->s.p[p->i]=='-'))p->i++;size_t a=p->i;while(p->i<p->s.n&&jd_digit(p->s.p[p->i]))p->i++;if(a==p->i)return false;}
 *out=(S){p->s.p+start,p->i-start};return true;
}
static bool jd_word(JDParser *p,const char *z,S *text){
 size_t n=strlen(z);if(n>p->s.n-p->i||memcmp(p->s.p+p->i,z,n))return false;p->i+=n;*text=lt_s(z,n);return true;
}
static bool jd_value(JDParser *p,S key,unsigned depth,size_t *id);
static bool jd_container(JDParser *p,size_t id,unsigned depth,bool obj){
 unsigned char close=obj?'}':']';jd_ws(p);if(jd_take(p,close))return true;
 /* Reuse decoded document keys for duplicate checking. Keep only string scratch in the temporary region. */
 Region tmp;lt_arena_begin(&tmp);bool ok=false;
 for(;;){
  S key=lt_s("",0);LB scratch={.owner=lt_region};size_t child;
  if(obj){
   if(!jd_string(p,&key,&scratch)||jd_member(p->doc,p->doc->p+id,key)!=JD_NONE)break;
   jd_ws(p);if(!jd_take(p,':'))break;
  }
  if(!jd_value(p,key,depth+1,&child))break;
  lt_release(scratch.p);jd_link(p->doc,id,child);jd_ws(p);
  if(jd_take(p,close)){ok=true;break;}if(!jd_take(p,','))break;jd_ws(p);
 }
 lt_arena_end(&tmp);return ok;
}
static bool jd_value(JDParser *p,S key,unsigned depth,size_t *id){
 jd_ws(p);if(p->i>=p->s.n||depth>JD_MAX_DEPTH)return false;
 unsigned char c=p->s.p[p->i];I kind;S text=lt_s("",0);LB scratch={.owner=lt_region};bool ok;
 if(c=='{'||c=='['){p->i++;kind=c=='{'?1:4;
  if(!jd_node(p->doc,kind,key,text,depth,id))return false;return jd_container(p,*id,depth,c=='{');}
 if(c=='"'){kind=3;ok=jd_string(p,&text,&scratch);}
 else if(c=='-'||jd_digit(c)){kind=2;ok=jd_number(p,&text);}
 else if(c=='t'||c=='f'){kind=5;ok=jd_word(p,c=='t'?"true":"false",&text);}
 else if(c=='n'){kind=6;ok=jd_word(p,"null",&text);}
 else return false;
 if(ok)ok=jd_node(p->doc,kind,key,text,depth,id);lt_release(scratch.p);return ok;
}
static bool jd_payload(I kind,S s){
 if(s.n>JD_MAX_BYTES)return false;
 if(kind==1||kind==4)return !s.n;
 if(kind==3)return lt_valid_utf8(s);
 if(kind==5)return lt_eq(s,lt_s("true",4))||lt_eq(s,lt_s("false",5));
 if(kind==6)return lt_eq(s,lt_s("null",4));
 if(kind==2){JDParser p={.s=s};S n;return jd_number(&p,&n)&&p.i==s.n;}
 return false;
}
static bool lt_jdoc_parse(S s,JDoc **out,S *err){
 if(s.n>JD_MAX_BYTES||!lt_valid_utf8(s))return jd_error(err,"invalid or oversized JSON input");
 JDoc *d=jd_new();JDParser p={s,0,d};size_t id;bool ok=jd_value(&p,lt_s("",0),0,&id);jd_ws(&p);
 if(!ok||p.i!=s.n){lt_release(d);return jd_error(err,"invalid JSON or document limit");}*out=d;return true;
}
static bool lt_jdoc_new(I kind,S text,JDoc **out,S *err){
 if(!jd_payload(kind,text))return jd_error(err,"invalid JSON value");JDoc *d=jd_new();size_t id;
 if(!jd_node(d,kind,lt_s("",0),text,0,&id)){lt_release(d);return jd_error(err,"JSON document limit");}*out=d;return true;
}
static JDNode *jd_valid(JDoc *d,I i){return i>=0&&(uint64_t)i<d->n&&d->p[i].kind?&d->p[i]:NULL;}
static bool lt_jdoc_kind(JDoc *d,I id,I *v,S *err){JDNode *n=jd_valid(d,id);if(!n)return jd_error(err,"invalid JSON node");*v=n->kind;return true;}
static bool lt_jdoc_text(JDoc *d,I id,S *v,S *err){JDNode *n=jd_valid(d,id);if(!n||n->kind==1||n->kind==4)return jd_error(err,"expected JSON scalar");*v=lt_copy_in(lt_region,n->text);return true;}
static bool lt_jdoc_size(JDoc *d,I id,I *v,S *err){JDNode *n=jd_valid(d,id);if(!n||(n->kind!=1&&n->kind!=4))return jd_error(err,"expected JSON container");*v=(I)n->count;return true;}
static bool lt_jdoc_at(JDoc *d,I id,I index,I *v,S *err){size_t x=jd_at(d,jd_valid(d,id),index);if(x==JD_NONE)return jd_error(err,"JSON index missing");*v=(I)x;return true;}
static bool lt_jdoc_key(JDoc *d,I id,I index,S *v,S *err){JDNode *n=jd_valid(d,id);if(!n||n->kind!=1)return jd_error(err,"expected JSON object");size_t x=jd_at(d,n,index);if(x==JD_NONE)return jd_error(err,"JSON index missing");*v=lt_copy_in(lt_region,d->p[x].key);return true;}
static bool lt_jdoc_first(JDoc *d,I id,I *v,S *err){JDNode *n=jd_valid(d,id);if(!n||(n->kind!=1&&n->kind!=4)||n->first==JD_NONE)return jd_error(err,"JSON child missing");*v=(I)n->first;return true;}
static bool lt_jdoc_next(JDoc *d,I id,I *v,S *err){JDNode *n=jd_valid(d,id);if(!n||n->next==JD_NONE)return jd_error(err,"JSON sibling missing");*v=(I)n->next;return true;}
static bool lt_jdoc_name(JDoc *d,I id,S *v,S *err){JDNode *n=jd_valid(d,id);if(!n||n->parent==JD_NONE||d->p[n->parent].kind!=1)return jd_error(err,"expected JSON object member");*v=lt_copy_in(lt_region,n->key);return true;}
static bool lt_jdoc_get(JDoc *d,I id,S key,I *v,S *err){
 JDNode *n=jd_valid(d,id);if(!n||n->kind!=1)return jd_error(err,"expected JSON object");
 size_t x=jd_member(d,n,key);if(x!=JD_NONE){*v=(I)x;return true;}
 return jd_error(err,"JSON key missing");
}
static bool lt_jdoc_set(JDoc *d,I id,I kind,S text,I *v,S *err){
 JDNode *n=jd_valid(d,id);if(!n||n->kind==1||n->kind==4||kind==1||kind==4||!jd_payload(kind,text))return jd_error(err,"expected valid JSON scalar edit");
 S copy;if(!jd_copy(d,text,&copy))return jd_error(err,"JSON document limit");n->kind=kind;n->text=copy;*v=id;return true;
}
static bool lt_jdoc_add(JDoc *d,I id,S key,I kind,S text,I *v,S *err){
 JDNode *n=jd_valid(d,id);if(!n||(n->kind!=1&&n->kind!=4)||!jd_payload(kind,text)||!lt_valid_utf8(key)||(n->kind==4&&key.n))return jd_error(err,"invalid JSON container insertion");
 if(n->kind==1&&jd_member(d,n,key)!=JD_NONE)return jd_error(err,"duplicate JSON key");
 size_t child;unsigned depth=n->depth+1;if(!jd_node(d,kind,key,text,depth,&child))return jd_error(err,"JSON document limit");
 jd_link(d,(size_t)id,child);*v=(I)child;return true;
}
static void jd_invalidate(JDoc *d,size_t i){for(size_t x=d->p[i].first;x!=JD_NONE;){size_t next=d->p[x].next;jd_invalidate(d,x);x=next;}jd_discard_index(d->p+i);d->p[i].kind=0;}
static bool lt_jdoc_remove(JDoc *d,I id,I index,I *v,S *err){
 JDNode *n=jd_valid(d,id);size_t at=jd_at(d,n,index);if(at==JD_NONE)return jd_error(err,"JSON index missing");
 size_t prev=index?jd_at(d,n,index-1):JD_NONE;
 jd_index_remove(d,n,at,(size_t)index);
 size_t next=d->p[at].next;if(prev==JD_NONE)n->first=next;else d->p[prev].next=next;if(n->last==at)n->last=prev;n->count--;
 jd_invalidate(d,at);*v=id;return true;
}
static bool jd_append(LB *b,S s){if(s.n>JD_MAX_BYTES-b->n)return false;lt_buffer_append(b,s);return true;}
static bool jd_char(LB *b,unsigned char c){return jd_append(b,(S){&c,1});}
static bool jd_quote(LB *b,S s){
 if(!jd_char(b,'"'))return false;size_t start=0;static const char hex[]="0123456789abcdef";
 while(start<s.n){
  size_t run=jd_special(s.p+start,s.n-start);
  if(run&&!jd_append(b,(S){s.p+start,run}))return false;start+=run;
  if(start==s.n)break;
  unsigned char c=s.p[start++],z[6]={'\\',0,0,0,0,0};size_t n=2;
  if(c=='"'||c=='\\')z[1]=c;else if(c==8)z[1]='b';else if(c==12)z[1]='f';else if(c==10)z[1]='n';else if(c==13)z[1]='r';else if(c==9)z[1]='t';
  else{z[1]='u';z[2]='0';z[3]='0';z[4]=hex[c>>4];z[5]=hex[c&15];n=6;}
  if(!jd_append(b,(S){z,n}))return false;
 }
 return jd_char(b,'"');
}
static bool jd_write(JDoc *d,size_t id,LB *b){
 JDNode *n=&d->p[id];if(n->kind==3)return jd_quote(b,n->text);
 if(n->kind!=1&&n->kind!=4)return jd_append(b,n->text);
 if(!jd_char(b,n->kind==1?'{':'['))return false;
 bool first=true;for(size_t x=n->first;x!=JD_NONE;x=d->p[x].next){
  if(!first&&!jd_char(b,','))return false;first=false;
  if(n->kind==1&&(!jd_quote(b,d->p[x].key)||!jd_char(b,':')))return false;
  if(!jd_write(d,x,b))return false;
 }
 return jd_char(b,n->kind==1?'}':']');
}
static bool lt_jdoc_serialize(JDoc *d,I id,S *out,S *err){
 if(!jd_valid(d,id))return jd_error(err,"invalid JSON node");LB b={.owner=lt_region};
 if(!jd_write(d,(size_t)id,&b)){lt_release(b.p);return jd_error(err,"JSON output limit");}*out=b.p?(S){b.p,b.n}:lt_s("",0);return true;
}
