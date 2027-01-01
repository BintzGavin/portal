#include "https.h"
#include <curl/curl.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#define HEADER_CAP 16384u
#define BODY_CAP 49152u
struct Capture { unsigned char *p; size_t cap,n; bool limited; };
static size_t capture(char *p,size_t size,size_t count,void *context) {
    struct Capture *c=context;
    if(size && count>SIZE_MAX/size){c->limited=true;return 0;}
    size_t n=size*count;
    if(n>c->cap-c->n){c->limited=true;return 0;}
    memcpy(c->p+c->n,p,n);c->n+=n;return n;
}
static char *cstring(const unsigned char *p,size_t n,size_t max){
    if(n>max || (n&&memchr(p,0,n)))return NULL;
    char *s=malloc(n+1);if(!s)return NULL;
    if(n)memcpy(s,p,n);
    s[n]=0;return s;
}
static bool token(unsigned char c){
    return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||strchr("!#$%&'*+-.^_\x60|~",c)!=NULL;
}
static bool forbidden(const unsigned char *p,size_t n){
    const char *bad[]={"Host","Content-Length","Transfer-Encoding","Connection","Proxy-Authorization","Proxy-Connection","Expect","Upgrade","TE","Trailer"};
    for(size_t i=0;i<sizeof bad/sizeof bad[0];i++)if(strlen(bad[i])==n&&!strncasecmp((const char*)p,bad[i],n))return true;
    return false;
}
static bool parse_headers(const unsigned char *p,size_t n,struct curl_slist **out){
    if(n>HEADER_CAP || (n&&memchr(p,0,n)))return false;
    size_t start=0,count=0;
    while(start<n){
        size_t end=start;while(end<n&&p[end]!='\n')end++;
        size_t colon=start;while(colon<end&&p[colon]!=':')colon++;
        if(++count>64||colon==start||colon==end||colon+1==end||forbidden(p+start,colon-start))return false;
        for(size_t i=start;i<colon;i++)if(!token(p[i]))return false;
        bool nonspace=false;
        for(size_t i=colon+1;i<end;i++){
            if(p[i]<32||p[i]>126)return false;
            if(p[i]!=' ')nonspace=true;
        }
        if(!nonspace)return false;
        char *line=cstring(p+start,end-start,HEADER_CAP);if(!line)return false;
        struct curl_slist *next=curl_slist_append(*out,line);free(line);if(!next)return false;
        *out=next;start=end+1;
    }
    return true;
}
int https_request(const unsigned char *method,size_t method_n,const unsigned char *url,size_t url_n,
 const unsigned char *headers,size_t headers_n,const unsigned char *body,size_t body_n,
 const unsigned char *ca,size_t ca_n,int64_t timeout,int64_t max_body,
 unsigned char *out,size_t cap,size_t *written,struct HttpsReply *meta){
    if(!method_n||method_n>16||!url_n||url_n>4096||body_n>1048576||ca_n>4096||
       timeout<1||timeout>60000||max_body<1||max_body>BODY_CAP||cap<(size_t)max_body+HEADER_CAP)return 1;
    for(size_t i=0;i<method_n;i++)if(method[i]<'A'||method[i]>'Z')return 1;
    for(size_t i=0;i<url_n;i++)if(url[i]<=32||url[i]>=127)return 1;
    if(ca_n&&ca[0]!='/')return 1;
    char *m=cstring(method,method_n,16),*u=cstring(url,url_n,4096),*ca_path=cstring(ca,ca_n,4096);
    struct curl_slist *list=NULL;CURL *easy=NULL;CURLU *parsed=NULL;char *scheme=NULL,*host=NULL,*fragment=NULL;
    bool initialized=false;int invalid=1;CURLcode code=CURLE_FAILED_INIT;
    unsigned char header[HEADER_CAP];struct Capture h={header,HEADER_CAP,0,false},b={out,(size_t)max_body,0,false};
    *meta=(struct HttpsReply){0};*written=0;
    if(!m||!u||!ca_path||!parse_headers(headers,headers_n,&list))goto finish;
    if(body_n&&(!strcmp(m,"GET")||!strcmp(m,"HEAD")))goto finish;
    if(curl_global_init(CURL_GLOBAL_DEFAULT)!=CURLE_OK)goto finish;
    initialized=true;
    const curl_version_info_data *info=curl_version_info(CURLVERSION_NOW);
    if(!info||!(info->features&CURL_VERSION_SSL)||!(info->features&CURL_VERSION_ASYNCHDNS))goto finish;
    parsed=curl_url();if(!parsed)goto finish;
    if(curl_url_set(parsed,CURLUPART_URL,u,CURLU_DISALLOW_USER)||curl_url_get(parsed,CURLUPART_SCHEME,&scheme,0)||
       strcmp(scheme,"https")||curl_url_get(parsed,CURLUPART_HOST,&host,0)||!host[0])goto finish;
    if(curl_url_get(parsed,CURLUPART_FRAGMENT,&fragment,0)!=CURLUE_NO_FRAGMENT)goto finish;
    easy=curl_easy_init();if(!easy)goto finish;
    invalid=0;
#define OPT(k,v) do{code=curl_easy_setopt(easy,k,v);if(code!=CURLE_OK)goto finish;}while(0)
    OPT(CURLOPT_CURLU,parsed);OPT(CURLOPT_PROTOCOLS_STR,"https");OPT(CURLOPT_REDIR_PROTOCOLS_STR,"https");
    OPT(CURLOPT_SSL_VERIFYPEER,1L);OPT(CURLOPT_SSL_VERIFYHOST,2L);OPT(CURLOPT_SSLVERSION,(long)CURL_SSLVERSION_TLSv1_2);
    if(ca_n)OPT(CURLOPT_CAINFO,ca_path);
    OPT(CURLOPT_PROXY,"");OPT(CURLOPT_NOPROXY,"*");OPT(CURLOPT_NETRC,(long)CURL_NETRC_IGNORED);OPT(CURLOPT_HTTPAUTH,(long)CURLAUTH_NONE);
    OPT(CURLOPT_FOLLOWLOCATION,0L);OPT(CURLOPT_MAXREDIRS,0L);OPT(CURLOPT_NOSIGNAL,1L);
    OPT(CURLOPT_TIMEOUT_MS,(long)timeout);OPT(CURLOPT_CONNECTTIMEOUT_MS,(long)timeout);
    OPT(CURLOPT_HTTP_VERSION,(long)CURL_HTTP_VERSION_1_1);OPT(CURLOPT_FRESH_CONNECT,1L);OPT(CURLOPT_FORBID_REUSE,1L);
    OPT(CURLOPT_FAILONERROR,0L);OPT(CURLOPT_HTTPHEADER,list);OPT(CURLOPT_CUSTOMREQUEST,m);
    if(!strcmp(m,"HEAD"))OPT(CURLOPT_NOBODY,1L);
    if(body_n||!strcmp(m,"POST")||!strcmp(m,"PUT")||!strcmp(m,"PATCH")){
        OPT(CURLOPT_POSTFIELDSIZE_LARGE,(curl_off_t)body_n);OPT(CURLOPT_POSTFIELDS,body_n?(const char*)body:"");
    }
    OPT(CURLOPT_HEADERFUNCTION,capture);OPT(CURLOPT_HEADERDATA,&h);OPT(CURLOPT_WRITEFUNCTION,capture);OPT(CURLOPT_WRITEDATA,&b);
    code=curl_easy_perform(easy);
    if(code==CURLE_OK){
        long status=0;code=curl_easy_getinfo(easy,CURLINFO_RESPONSE_CODE,&status);
        if(code==CURLE_OK){
            if(status<100||status>599){code=CURLE_WEIRD_SERVER_REPLY;goto finish;}
            memmove(out+h.n,out,b.n);memcpy(out,header,h.n);*written=h.n+b.n;
            meta->status=status;meta->header_bytes=(int64_t)h.n;meta->body_bytes=(int64_t)b.n;
        }
    }
finish:
    if(!invalid){meta->transport_code=code;meta->output_limited=h.limited||b.limited;}
    if(easy)curl_easy_cleanup(easy);
    if(scheme)curl_free(scheme);
    if(host)curl_free(host);
    if(fragment)curl_free(fragment);
    if(parsed)curl_url_cleanup(parsed);
    curl_slist_free_all(list);
    if(initialized)curl_global_cleanup();
    free(m);free(u);free(ca_path);return invalid;
#undef OPT
}
