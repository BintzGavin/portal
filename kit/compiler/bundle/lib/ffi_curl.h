/* Optional curated libcurl adapter. No shell, process argv, redirects,
 * proxy discovery, URL credentials, or disabled TLS verification.
 * The checked result is an internal frame: status ASCII3, header count
 * little-endian u32, header bytes, then exact transfer-decoded body bytes. */
#include <curl/curl.h>
#include <strings.h>
#define LT_CURL_MAX_BODY ((size_t)64*1024*1024)
#define LT_CURL_MAX_HEADERS ((size_t)64*1024)
typedef struct {unsigned char *p;size_t n,c,limit,total;bool overflow,oom;} LTCurlBytes;
static bool lt_curl_text(S s,size_t max,bool allow_empty){
 if((!allow_empty&&!s.n)||s.n>max)return false;
 for(size_t i=0;i<s.n;i++)if(s.p[i]<32||s.p[i]==127)return false;
 return true;
}
static char *lt_curl_cstr(S s){
 char *p=malloc(s.n+1);if(!p)return NULL;if(s.n)memcpy(p,s.p,s.n);p[s.n]=0;return p;
}
static bool lt_curl_token(unsigned char c){
 return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||strchr("!#$%&'*+-.^_`|~",c)!=NULL;
}
static bool lt_curl_header(S h,bool *content_type){
 if(!h.n||h.n>8192)return false;
 size_t at=0;while(at<h.n&&h.p[at]!=':'){if(!h.p[at]||!lt_curl_token(h.p[at]))return false;at++;}
 if(!at||at==h.n)return false;
 for(size_t i=at+1;i<h.n;i++)if((h.p[i]<32&&h.p[i]!=9)||h.p[i]==127)return false;
 const char *deny[]={"host","content-length","transfer-encoding","connection","proxy-authorization","proxy-connection","upgrade","expect","te","trailer","keep-alive"};
 for(size_t i=0;i<sizeof(deny)/sizeof(deny[0]);i++)if(at==strlen(deny[i])&&!strncasecmp((const char*)h.p,deny[i],at))return false;
 if(at==12&&!strncasecmp((const char*)h.p,"content-type",at))*content_type=true;
 return true;
}
static bool lt_curl_append(LTCurlBytes *b,const char *p,size_t n){
 if(n>b->limit-b->total){b->overflow=true;return false;}
 b->total+=n;
 if(!n)return true;
 size_t need=b->n+n;
 if(need>b->c){
  size_t cap=b->c?b->c:(b->limit<4096?b->limit:4096);
  while(cap<need)cap=cap>b->limit/2?need:cap*2;
  void *next=realloc(b->p,cap);if(!next){b->oom=true;return false;}b->p=next;b->c=cap;
 }
 memcpy(b->p+b->n,p,n);b->n=need;return true;
}
static size_t lt_curl_body_cb(char *p,size_t size,size_t items,void *ctx){
 LTCurlBytes *b=ctx;if(size&&items>SIZE_MAX/size){b->overflow=true;return 0;}
 size_t n=size*items;return lt_curl_append(b,p,n)?n:0;
}
static size_t lt_curl_header_cb(char *p,size_t size,size_t items,void *ctx){
 LTCurlBytes *b=ctx;if(size&&items>SIZE_MAX/size){b->overflow=true;return 0;}
 size_t n=size*items;
 /* libcurl reports a separate status line for interim responses and the
  * final response. Keep the final block, but bound cumulative header bytes. */
 if(n>=5&&!memcmp(p,"HTTP/",5))b->n=0;
 return lt_curl_append(b,p,n)?n:0;
}
static bool lt_ffi_curl_request_bytes(S method,S url,VS *headers,S body,I timeout,I limit,S ca,S *out,S *err){
 const char *failure="invalid HTTP request";bool ok=false,initialized=false,content_type=false;
 CURL *easy=NULL;CURLU *uri=NULL;struct curl_slist *list=NULL;
 char *u=NULL,*m=NULL,*trust=NULL,*scheme=NULL,*host=NULL;
 LTCurlBytes response={0},head={.limit=LT_CURL_MAX_HEADERS};CURLcode rc=CURLE_OK;
 if(!headers||headers->n>64||!lt_curl_text(method,16,false)||!lt_curl_text(url,8192,false)||!lt_curl_text(ca,4096,true)
    ||body.n>LT_CURL_MAX_BODY||timeout<1||timeout>120000||limit<0||(uint64_t)limit>LT_CURL_MAX_BODY)goto done;
 response.limit=(size_t)limit;
 bool get=lt_eq(method,lt_s("GET",3)),is_head=lt_eq(method,lt_s("HEAD",4));
 if(!get&&!is_head&&!lt_eq(method,lt_s("POST",4))&&!lt_eq(method,lt_s("PUT",3))&&!lt_eq(method,lt_s("PATCH",5))
    &&!lt_eq(method,lt_s("DELETE",6))&&!lt_eq(method,lt_s("OPTIONS",7)))goto done;
 if((get||is_head)&&body.n)goto done;
 size_t total=0;
 for(size_t i=0;i<headers->n;i++){S h=headers->p[i];if(h.n>32768-total||!lt_curl_header(h,&content_type)){failure="invalid HTTP header";goto done;}total+=h.n;}
 if(curl_global_init(CURL_GLOBAL_DEFAULT)!=CURLE_OK){failure="HTTP client initialization failed";goto done;}
 initialized=true;
 const curl_version_info_data *version=curl_version_info(CURLVERSION_NOW);
 if(!version||!(version->features&CURL_VERSION_ASYNCHDNS)){failure="HTTP client requires asynchronous DNS";goto done;}
 u=lt_curl_cstr(url);m=lt_curl_cstr(method);if(ca.n)trust=lt_curl_cstr(ca);
 if(!u||!m||(ca.n&&!trust)){failure="HTTP allocation failed";goto done;}
 uri=curl_url();if(!uri){failure="HTTP allocation failed";goto done;}
 if(curl_url_set(uri,CURLUPART_URL,u,CURLU_DISALLOW_USER)!=CURLUE_OK
    ||curl_url_get(uri,CURLUPART_SCHEME,&scheme,0)!=CURLUE_OK
    ||curl_url_get(uri,CURLUPART_HOST,&host,0)!=CURLUE_OK||!host[0])goto done;
 if(strcmp(scheme,"http")&&strcmp(scheme,"https"))goto done;
 if(ca.n&&strcmp(scheme,"https"))goto done;
 if(!strcmp(scheme,"https")&&!(version->features&CURL_VERSION_SSL)){failure="HTTP client TLS unavailable";goto done;}
 easy=curl_easy_init();if(!easy){failure="HTTP client initialization failed";goto done;}
 for(size_t i=0;i<headers->n;i++){
  char *h=lt_curl_cstr(headers->p[i]);if(!h){failure="HTTP allocation failed";goto done;}
  struct curl_slist *next=curl_slist_append(list,h);free(h);if(!next){failure="HTTP allocation failed";goto done;}list=next;
 }
 if(!get&&!is_head){
  struct curl_slist *next=curl_slist_append(list,"Expect:");if(!next){failure="HTTP allocation failed";goto done;}list=next;
  if(!content_type){next=curl_slist_append(list,"Content-Type:");if(!next){failure="HTTP allocation failed";goto done;}list=next;}
 }
#define LT_CURL_SET(opt,val) do{rc=curl_easy_setopt(easy,opt,val);if(rc!=CURLE_OK){failure="HTTP client option failed";goto done;}}while(0)
 LT_CURL_SET(CURLOPT_CURLU,uri);LT_CURL_SET(CURLOPT_PROTOCOLS_STR,"http,https");
 LT_CURL_SET(CURLOPT_REDIR_PROTOCOLS_STR,"http,https");LT_CURL_SET(CURLOPT_FOLLOWLOCATION,0L);
 LT_CURL_SET(CURLOPT_PROXY,"");LT_CURL_SET(CURLOPT_NOPROXY,"*");LT_CURL_SET(CURLOPT_NETRC,(long)CURL_NETRC_IGNORED);
 LT_CURL_SET(CURLOPT_SSL_VERIFYPEER,1L);LT_CURL_SET(CURLOPT_SSL_VERIFYHOST,2L);
 LT_CURL_SET(CURLOPT_NOSIGNAL,1L);LT_CURL_SET(CURLOPT_TIMEOUT_MS,(long)timeout);LT_CURL_SET(CURLOPT_CONNECTTIMEOUT_MS,(long)timeout);
 LT_CURL_SET(CURLOPT_WRITEFUNCTION,lt_curl_body_cb);LT_CURL_SET(CURLOPT_WRITEDATA,&response);
 LT_CURL_SET(CURLOPT_HEADERFUNCTION,lt_curl_header_cb);LT_CURL_SET(CURLOPT_HEADERDATA,&head);
 if(trust)LT_CURL_SET(CURLOPT_CAINFO,trust);
 if(list)LT_CURL_SET(CURLOPT_HTTPHEADER,list);
 if(is_head){LT_CURL_SET(CURLOPT_NOBODY,1L);}
 else if(!get){LT_CURL_SET(CURLOPT_CUSTOMREQUEST,m);LT_CURL_SET(CURLOPT_POSTFIELDSIZE_LARGE,(curl_off_t)body.n);LT_CURL_SET(CURLOPT_POSTFIELDS,body.n?(const char*)body.p:"");}
#undef LT_CURL_SET
 rc=curl_easy_perform(easy);
 if(rc!=CURLE_OK){
  failure=head.overflow?"HTTP response header limit":response.overflow?"HTTP response body limit":(head.oom||response.oom)?"HTTP allocation failed":
          rc==CURLE_OPERATION_TIMEDOUT?"HTTP timeout":rc==CURLE_PEER_FAILED_VERIFICATION?"HTTP TLS verification failed":curl_easy_strerror(rc);
  goto done;
 }
 long status=0;
 if(curl_easy_getinfo(easy,CURLINFO_RESPONSE_CODE,&status)!=CURLE_OK||status<100||status>599){failure="invalid HTTP response status";goto done;}
 size_t bytes=7+head.n+response.n;unsigned char *frame=lt_alloc(bytes);
 frame[0]=(unsigned char)('0'+status/100);frame[1]=(unsigned char)('0'+status/10%10);frame[2]=(unsigned char)('0'+status%10);
 for(unsigned i=0;i<4;i++)frame[3+i]=(unsigned char)(head.n>>(i*8));
 if(head.n)memcpy(frame+7,head.p,head.n);if(response.n)memcpy(frame+7+head.n,response.p,response.n);
 *out=(S){frame,bytes};ok=true;
done:
 if(easy)curl_easy_cleanup(easy);if(list)curl_slist_free_all(list);if(uri)curl_url_cleanup(uri);
 if(scheme)curl_free(scheme);if(host)curl_free(host);free(u);free(m);free(trust);free(head.p);free(response.p);
 if(initialized)curl_global_cleanup();
 if(!ok)*err=lt_s(failure,strlen(failure));
 return ok;
}
#undef LT_CURL_MAX_BODY
#undef LT_CURL_MAX_HEADERS
