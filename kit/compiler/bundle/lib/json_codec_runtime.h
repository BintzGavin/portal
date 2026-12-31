/* Checked record codecs. Reuse the strict document scanner and quoting rules.
   The scratch region owns every temporary, even after a malformed escape.
   Copy strings only after the complete input has been accepted. */
typedef struct {
 JDParser p;
 const char *path[64];
 const char *why;
 size_t depth, item;
 bool indexed;
} TJ;
static bool tj_bad(TJ *j,const char *msg){j->why=msg;return false;}
static void tj_msg(LB *b,const char *s){lt_buffer_append(b,lt_s(s,strlen(s)));}
static S tj_error(TJ *j, Region *owner){
 LB b={.owner=lt_region};
 tj_msg(&b,"JSON byte ");lt_buffer_integer(&b,(I)j->p.i);tj_msg(&b," at $");
 if(j->indexed){lt_buffer_byte(&b,'[');lt_buffer_integer(&b,(I)j->item);lt_buffer_byte(&b,']');}
 for(size_t i=0;i<j->depth;i++){lt_buffer_byte(&b,'.');tj_msg(&b,j->path[i]);}
 tj_msg(&b," - ");tj_msg(&b,j->why?j->why:"invalid input");
 return lt_copy_in(owner,lt_buffer_view(&b));
}
static bool tj_start(TJ *j,S s){
 if(s.n>JD_MAX_BYTES)return tj_bad(j,"input exceeds 16 MiB");
 if(!lt_valid_utf8(s))return tj_bad(j,"invalid UTF-8 in document");
 j->p.s=s;jd_ws(&j->p);return true;
}
static bool tj_end(TJ *j){
 jd_ws(&j->p);return j->p.i==j->p.s.n||tj_bad(j,"trailing data");
}
static bool tj_get_str(TJ *j,S *out){
 LB b={.owner=lt_region};
 return jd_string(&j->p,out,&b)||tj_bad(j,"expected string or invalid escape");
}
static bool tj_get_i64(TJ *j,I *out){
 S s,err;
 return (jd_number(&j->p,&s)&&lt_parse_i64(s,out,&err))||tj_bad(j,"expected i64 integer");
}
static bool tj_get_f64(TJ *j,F *out){
 S s,err;
 return (jd_number(&j->p,&s)&&lt_parse_f64(s,out,&err))||tj_bad(j,"expected finite f64");
}
static bool tj_get_bool(TJ *j,bool *out){
 S s;
 if(jd_word(&j->p,"true",&s)){*out=true;return true;}
 if(jd_word(&j->p,"false",&s)){*out=false;return true;}
 return tj_bad(j,"expected boolean");
}
static bool tj_put_str(LB *b,const S *s){return lt_valid_utf8(*s)&&jd_quote(b,*s);}
static bool tj_put_i64(LB *b,const I *v){char z[20];return jd_append(b,lt_decimal_span(z,*v));}
static bool tj_put_f64(LB *b,const F *v){
 if(!isfinite(*v))return false;
 S text=lt_f64_text(*v);return lt_decimal_lexeme(text)&&jd_append(b,text);
}
static bool tj_put_bool(LB *b,const bool *v){return jd_append(b,*v?lt_s("true",4):lt_s("false",5));}
