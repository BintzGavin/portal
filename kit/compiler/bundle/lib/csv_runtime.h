/* Byte-preserving bounded streaming CSV. Caller owns Reader and the region
 * containing returned rows. No encoding assumptions, network, or external library. */
#define LT_CSV_LIMIT ((size_t)16777216)
#define LT_CSV_FIELDS ((size_t)4096)
typedef struct { bool m_done; VS *m_fields; } LTCsvRow;
static bool lt_csv_error(S *err,const char *text){*err=lt_s(text,strlen(text));return false;}
static bool lt_csv_field(VS *fields,LB *part,S *err){
 if(fields->n>=LT_CSV_FIELDS)return lt_csv_error(err,"CSV field limit exceeded");
 lt_push_str(fields,(S){part->p,part->n});part->n=0;return true;
}
static bool lt_csv_read(Reader *r,LTCsvRow *out,S *err){
 if(!r||!r->f)return lt_csv_error(err,"reader is closed");
 if(r->borrowed_by)return lt_csv_error(err,"reader is borrowed");
 VS *fields=lt_vec_str();LB part={.owner=lt_region};
 size_t received=0;bool saw=false;int state=0; /* field start, unquoted, quoted, after quote */
 for(;;){
  int ch=getc_unlocked(r->f);
  if(ch==EOF){
   if(ferror(r->f))return lt_csv_error(err,"CSV read failed");
   if(state==2)return lt_csv_error(err,"unterminated CSV quote");
   if(saw&&!lt_csv_field(fields,&part,err))return false;
   *out=(LTCsvRow){.m_done=!saw,.m_fields=fields};lt_release(part.p);return true;
  }
  if(++received>LT_CSV_LIMIT)return lt_csv_error(err,"CSV row limit exceeded");
  if(state==2){
   if(ch=='"')state=3;
   else lt_buffer_byte(&part,ch);
   saw=true;continue;
  }
  if(state==3&&ch=='"'){lt_buffer_byte(&part,'"');state=2;continue;}
  if(ch==','){
   if(!lt_csv_field(fields,&part,err))return false;
   state=0;saw=true;continue;
  }
  if(ch=='\n'||ch=='\r'){
   if(ch=='\r'){
    int next=getc_unlocked(r->f);
    if(next==EOF&&ferror(r->f))return lt_csv_error(err,"CSV read failed");
    if(next!='\n')return lt_csv_error(err,"CSV requires CRLF or LF");
    if(++received>LT_CSV_LIMIT)return lt_csv_error(err,"CSV row limit exceeded");
   }
   if(saw&&!lt_csv_field(fields,&part,err))return false;
   *out=(LTCsvRow){.m_done=false,.m_fields=fields};lt_release(part.p);return true;
  }
  if(state==3)return lt_csv_error(err,"unexpected byte after CSV quote");
  if(ch=='"'){
   if(state!=0)return lt_csv_error(err,"unexpected CSV quote");
   state=2;saw=true;continue;
  }
  state=1;saw=true;lt_buffer_byte(&part,ch);
 }
}
static bool lt_csv_quote(S s,bool sole){
 if(sole&&!s.n)return true;
 for(size_t i=0;i<s.n;i++){unsigned char c=s.p[i];if(c==','||c=='"'||c=='\r'||c=='\n')return true;}
 return false;
}
static bool lt_csv_encode(VS *fields,S *out,S *err){
 if(fields->n>LT_CSV_FIELDS)return lt_csv_error(err,"CSV field limit exceeded");
 size_t bytes=2;
 for(size_t i=0;i<fields->n;i++){
  S s=fields->p[i];bool quote=lt_csv_quote(s,fields->n==1);
  size_t overhead=(i!=0)+(quote?2:0);
  if(s.n>LT_CSV_LIMIT-bytes||overhead>LT_CSV_LIMIT-bytes-s.n)return lt_csv_error(err,"CSV row limit exceeded");
  bytes+=s.n+overhead;
  if(quote)for(size_t j=0;j<s.n;j++)if(s.p[j]=='"'){if(bytes==LT_CSV_LIMIT)return lt_csv_error(err,"CSV row limit exceeded");bytes++;}
 }
 unsigned char *p=lt_alloc(bytes);size_t n=0;
 for(size_t i=0;i<fields->n;i++){
  if(i)p[n++]=',';S s=fields->p[i];bool quote=lt_csv_quote(s,fields->n==1);
  if(quote)p[n++]='"';
  if(!quote){if(s.n)memcpy(p+n,s.p,s.n);n+=s.n;}
  else for(size_t j=0;j<s.n;j++){unsigned char c=s.p[j];p[n++]=c;if(c=='"')p[n++]='"';}
  if(quote)p[n++]='"';
 }
 p[n++]='\r';p[n++]='\n';*out=(S){p,n};return true;
}
