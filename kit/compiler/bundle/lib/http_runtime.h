/* Bounded native HTTP/1.x transport, IPv4 loopback ONLY. One connection/request.
 * No application routes, record schemas, or state in this implementation. */
#ifndef LT_NO_HTTP
#include <sys/socket.h>
#include <netinet/in.h>
#include <sys/time.h>
#include <unistd.h>
#include <signal.h>
#include <strings.h>
#ifdef __APPLE__
#include <poll.h>
#endif
#define LT_HTTP_HEADER 4096
#define LT_HTTP_BODY 1024
#define LT_HTTP_REPLY 16384
typedef struct {int fd; I port;} HttpServer;
typedef struct {int fd; I status; S method,path,body,headers;} HttpRequest;
typedef struct {I status; S body;} HttpResponse;
#ifdef __linux__
static HttpRequest *lt_pool_active=NULL;
static bool lt_pool_poison=false;
static bool lt_pool_ready_sent=false;
#endif
static void lt_http_server_drop(void *p){HttpServer*s=p;if(s->fd>=0)close(s->fd);}
static void lt_http_request_drop(void *p){HttpRequest*r=p;
#ifdef __linux__
 if(lt_pool_active==r){lt_pool_active=NULL;lt_pool_poison=true;}
#endif
 if(r->fd>=0)close(r->fd);
}
static bool lt_http_listen(HttpServer **out,S *err){
 int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0){*err=lt_s("socket failed",13);return false;}
 struct sockaddr_in a={.sin_family=AF_INET,.sin_port=0,.sin_addr={.s_addr=htonl(INADDR_LOOPBACK)}};
 socklen_t n=sizeof a;
 if(bind(fd,(struct sockaddr*)&a,n)||listen(fd,16)||getsockname(fd,(struct sockaddr*)&a,&n)){close(fd);*err=lt_s("listen failed",13);return false;}
 signal(SIGPIPE,SIG_IGN);
 HttpServer *s=lt_alloc(sizeof *s);*s=(HttpServer){fd,ntohs(a.sin_port)};((Block*)s-1)->h.drop=lt_http_server_drop;*out=s;return true;
}
static I lt_http_port(HttpServer*s){return s->port;}
static I lt_http_status(HttpRequest*r){return r->status;}
static S lt_http_method(HttpRequest*r){return r->method;}
static S lt_http_path(HttpRequest*r){return r->path;}
static S lt_http_body(HttpRequest*r){return r->body;}
/* Generic case-insensitive request-header lookup; first matching field, OWS trimmed. */
static S lt_http_header(HttpRequest*r,S name){
 const unsigned char *q=r->headers.p,*end=q+r->headers.n;
 while(q<end){const unsigned char *p=q;while(p<end&&*p!='\r')p++;
  const unsigned char *colon=memchr(q,':',(size_t)(p-q));
  if(colon&&(size_t)(colon-q)==name.n&&!strncasecmp((const char*)q,(const char*)name.p,name.n)){
   const unsigned char *a=colon+1,*b=p;while(a<b&&(*a==' '||*a=='\t'))a++;while(b>a&&(b[-1]==' '||b[-1]=='\t'))b--;
   return lt_copy_in(lt_region,lt_s((const char *)a,(size_t)(b-a)));
  }
  if(p==end)break;q=p+2;
 }
 return lt_s("",0);
}
#else
typedef struct HttpServer HttpServer;
typedef struct HttpRequest HttpRequest;
typedef struct HttpResponse HttpResponse;
#endif
#ifndef LT_NO_HTTP
static bool lt_http_read_connected(int fd,HttpRequest **out,S *err){
 (void)err;
 HttpRequest*r=lt_alloc(sizeof*r);*r=(HttpRequest){.fd=fd,.status=400,.method=lt_s("",0),.path=lt_s("",0),.body=lt_s("",0),.headers=lt_s("",0)};((Block*)r-1)->h.drop=lt_http_request_drop;*out=r;
 struct timeval tv={3,0};if(setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof tv)||setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&tv,sizeof tv))return true;
 char h[LT_HTTP_HEADER+1];size_t used=0;char *end=NULL;
 while(used<LT_HTTP_HEADER){size_t scan=used>3?used-3:0;ssize_t m=recv(fd,h+used,LT_HTTP_HEADER-used,0);if(m<=0){if(m<0&&errno==EINTR)continue;return true;}used+=(size_t)m;h[used]=0;
  for(;scan+4<=used;scan++){if(!memcmp(h+scan,"\r\n\r\n",4)){end=h+scan;break;}}if(end)break;}
 if(!end){r->status=431;return true;}size_t header_bytes=(size_t)(end-h)+4;if(memchr(h,0,header_bytes))return true;
 char *line=strstr(h,"\r\n");if(!line)return true;*line=0;
 char *a=strchr(h,' ');if(!a)return true;*a++=0;char *b=strchr(a,' ');if(!b)return true;*b++=0;
 if(!*h||*a!='/'||(strcmp(b,"HTTP/1.1")&&strcmp(b,"HTTP/1.0")))return true;
 r->method=lt_copy_in(lt_region,lt_s(h,strlen(h)));r->path=lt_copy_in(lt_region,lt_s(a,strlen(a)));
 size_t n=0;bool seen=false;char *q=line+2;
 r->headers=lt_copy_in(lt_region,lt_s(q,(q<end?(size_t)(end-q):0)));
 while(q<end){char *p=strstr(q,"\r\n");if(!p)return true;*p=0;char *colon=strchr(q,':');if(!colon)return true;*colon++=0;while(*colon==' '||*colon=='\t')colon++;
 if(!strcasecmp(q,"Transfer-Encoding"))return true;
 if(!strcasecmp(q,"Content-Length")){if(seen||!*colon)return true;seen=true;for(;*colon;colon++){if(*colon<'0'||*colon>'9')return true;n=n*10+(size_t)(*colon-'0');if(n>LT_HTTP_BODY){r->status=413;return true;}}}
 q=p+2;}
 unsigned char *body=lt_alloc(n);size_t buffered=used-header_bytes;size_t got=buffered<n?buffered:n;if(got)memcpy(body,h+header_bytes,got);while(got<n){ssize_t z=recv(fd,body+got,n-got,0);if(z<=0){if(z<0&&errno==EINTR)continue;return true;}got+=(size_t)z;}
 r->body=(S){body,n};r->status=0;return true;
}
/* Trusted local pool control: stdin is unnamed AF_UNIX SOCK_SEQPACKET.
 * One SCM_RIGHTS connected IPv4 loopback socket per message. */
#ifdef __linux__
#include <sys/un.h>
static bool lt_pool_control(void){
 int type=0;socklen_t tn=sizeof type;
 struct sockaddr_un local={0},peer={0};socklen_t ln=sizeof local,pn=sizeof peer;
 return !getsockopt(STDIN_FILENO,SOL_SOCKET,SO_TYPE,&type,&tn)&&type==SOCK_SEQPACKET&&
 !getsockname(STDIN_FILENO,(struct sockaddr*)&local,&ln)&&!getpeername(STDIN_FILENO,(struct sockaddr*)&peer,&pn)&&
 local.sun_family==AF_UNIX&&peer.sun_family==AF_UNIX&&ln==sizeof(sa_family_t)&&pn==sizeof(sa_family_t);
}
static bool lt_pool_local_tcp(int fd){
 int type=0;socklen_t tn=sizeof type;
 struct sockaddr_in local={0},peer={0};socklen_t ln=sizeof local,pn=sizeof peer;
 return !getsockopt(fd,SOL_SOCKET,SO_TYPE,&type,&tn)&&type==SOCK_STREAM&&
 !getsockname(fd,(struct sockaddr*)&local,&ln)&&!getpeername(fd,(struct sockaddr*)&peer,&pn)&&
 ln==sizeof local&&pn==sizeof peer&&local.sin_family==AF_INET&&peer.sin_family==AF_INET&&
 local.sin_addr.s_addr==htonl(INADDR_LOOPBACK)&&peer.sin_addr.s_addr==htonl(INADDR_LOOPBACK);
}
static bool lt_http_pool_next(HttpRequest **out,S *err){
 if(lt_pool_poison||lt_pool_active||!lt_pool_control()){*err=lt_s("invalid pool control",20);return false;}
 if(!lt_pool_ready_sent){
  char ready='Y';ssize_t y;do{y=send(STDIN_FILENO,&ready,1,MSG_NOSIGNAL);}while(y<0&&errno==EINTR);
  if(y!=1){*err=lt_s("pool readiness failed",21);return false;}
  lt_pool_ready_sent=true;
 }
 union {struct cmsghdr align;char b[CMSG_SPACE(sizeof(int)*8)];} anc={0};
 char tag=0;struct iovec iov={.iov_base=&tag,.iov_len=1};
 struct msghdr m={.msg_iov=&iov,.msg_iovlen=1,.msg_control=anc.b,.msg_controllen=sizeof anc.b};
 ssize_t n;do{n=recvmsg(STDIN_FILENO,&m,MSG_CMSG_CLOEXEC);}while(n<0&&errno==EINTR);
 if(n==0&&m.msg_controllen==0){*err=lt_s("pool closed",11);return false;}
 int fds[8],count=0;bool valid=n==1&&tag=='R'&&!(m.msg_flags&(MSG_TRUNC|MSG_CTRUNC));
 if(n>=0)for(struct cmsghdr*c=CMSG_FIRSTHDR(&m);c;c=CMSG_NXTHDR(&m,c)){
  if(c->cmsg_level!=SOL_SOCKET||c->cmsg_type!=SCM_RIGHTS||c->cmsg_len<CMSG_LEN(sizeof(int))){valid=false;continue;}
  size_t bytes=c->cmsg_len-CMSG_LEN(0);if(bytes%sizeof(int)){valid=false;continue;}
  size_t nf=bytes/sizeof(int);int *a=(int*)CMSG_DATA(c);
  for(size_t i=0;i<nf;i++){if(count<8)fds[count++]=a[i];else{close(a[i]);valid=false;}}
 }
 if(!valid||count!=1||!lt_pool_local_tcp(fds[0])){
  for(int i=0;i<count;i++)close(fds[i]);*err=lt_s("invalid pool request",20);return false;
 }
 signal(SIGPIPE,SIG_IGN);
 if(!lt_http_read_connected(fds[0],out,err)){close(fds[0]);return false;}
 lt_pool_active=*out;return true;
}
static bool lt_http_pool_done(HttpRequest *req,I *out,S *err){
 if(!lt_pool_active||req!=lt_pool_active||req->fd>=0||!lt_pool_control()){
  *err=lt_s("pool request not completed",26);return false;
 }
 char ack='A';ssize_t n;do{n=send(STDIN_FILENO,&ack,1,MSG_NOSIGNAL);}while(n<0&&errno==EINTR);
 if(n!=1){*err=lt_s("pool acknowledgement failed",27);return false;}
 lt_pool_active=NULL;*out=0;return true;
}
#else
static bool lt_http_pool_next(HttpRequest **out,S *err){(void)out;*err=lt_s("pool requires Linux",19);return false;}
static bool lt_http_pool_done(HttpRequest *req,I *out,S *err){(void)req;(void)out;*err=lt_s("pool requires Linux",19);return false;}
#endif
static bool lt_http_next(HttpServer*s,HttpRequest **out,S *err){
 int fd;do{fd=accept(s->fd,NULL,NULL);}while(fd<0&&errno==EINTR);
 if(fd<0){*err=lt_s("accept failed",13);return false;}
 return lt_http_read_connected(fd,out,err);
}
static bool lt_http_write(int fd,const void*p,size_t n){const unsigned char*b=p;while(n){ssize_t z=send(fd,b,n,0);if(z<=0){if(z<0&&errno==EINTR)continue;return false;}b+=z;n-=(size_t)z;}return true;}
#ifdef __APPLE__
/* Finish sending an already bounded rejection before closing. Darwin can reset
 * TCP if unread request bytes remain queued. Limit the best-effort discard to
 * 4096 bytes and at most four 25ms polls; never allocate or parse that data.
 * Shutdown write signals EOF to the peer, allowing it to close promptly. */
static void lt_http_rejection_close(int fd){
 (void)shutdown(fd,SHUT_WR);
 unsigned char discard[1024];size_t remaining=4096;
 for(unsigned i=0;i<4&&remaining;i++){
  struct pollfd p={.fd=fd,.events=POLLIN};
  if(poll(&p,1,25)<=0||!(p.revents&(POLLIN|POLLHUP)))break;
  size_t want=remaining<sizeof discard?remaining:sizeof discard;
  ssize_t n=recv(fd,discard,want,MSG_DONTWAIT);if(n<=0)break;remaining-=(size_t)n;
 }
}
#endif
static bool lt_http_reply_type(HttpRequest*r,I status,S body,const char *content_type){
 const char *reason=NULL;switch(status){case 200:reason="OK";break;case 201:reason="Created";break;case 204:reason="No Content";break;case 500:reason="Internal Server Error";break;case 400:reason="Bad Request";break;case 404:reason="Not Found";break;case 405:reason="Method Not Allowed";break;case 409:reason="Conflict";break;case 413:reason="Payload Too Large";break;case 422:reason="Unprocessable Content";break;case 431:reason="Request Header Fields Too Large";break;default:return false;}
 if(r->fd<0||body.n>LT_HTTP_REPLY)return false;char h[256];int n=snprintf(h,sizeof h,"HTTP/1.1 %lld %s\r\nContent-Length: %zu\r\nContent-Type: %s\r\nConnection: close\r\n\r\n",(long long)status,reason,body.n,content_type);
 bool ok=n>0&&n<(int)sizeof h&&lt_http_write(r->fd,h,(size_t)n)&&lt_http_write(r->fd,body.p,body.n);
#ifdef __APPLE__
 if(ok&&r->status!=0)lt_http_rejection_close(r->fd);
#endif
 close(r->fd);r->fd=-1;return ok;
}

static bool lt_http_reply(HttpRequest*r,I status,S body){return lt_http_reply_type(r,status,body,"text/plain; charset=utf-8");}
static bool lt_http_reply_json(HttpRequest*r,I status,S body){return lt_http_reply_type(r,status,body,"application/json");}

/* Synchronous one-request loopback client. Explicit lengths, no redirect,
 * connection reuse, arbitrary hosts, TLS, or transfer encoding. */
static I lt_http_response_status(HttpResponse*r){return r->status;}
static S lt_http_response_body(HttpResponse*r){return r->body;}
static bool lt_http_client_write(int fd,const void*p,size_t n){const unsigned char*b=p;while(n){
#if defined(__APPLE__)
 ssize_t z=send(fd,b,n,0);
#else
 ssize_t z=send(fd,b,n,MSG_NOSIGNAL);
#endif
if(z<=0){if(z<0&&errno==EINTR)continue;return false;}b+=z;n-=(size_t)z;}return true;}
static bool lt_http_call(I port,S method,S path,S body,HttpResponse**out,S*err){
 const char *failure="HTTP client failed";int fd=-1;char h[LT_HTTP_HEADER+1];unsigned char payload[LT_HTTP_REPLY];
 size_t used=0,n=0,got=0;char *end=NULL;bool seen=false;I status=0;
 if(port<1||port>65535||!method.n||method.n>12||!path.n||path.n>1024||path.p[0]!='/'||body.n>LT_HTTP_BODY){failure="invalid HTTP request";goto fail;}
 for(size_t i=0;i<method.n;i++)if(method.p[i]<'A'||method.p[i]>'Z'){failure="invalid HTTP method";goto fail;}
 for(size_t i=0;i<path.n;i++)if(path.p[i]<=32||path.p[i]>=127){failure="invalid HTTP path";goto fail;}
 fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)goto fail;
#ifdef __APPLE__
 int no_sigpipe=1;if(setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&no_sigpipe,sizeof no_sigpipe))goto fail;
#endif
 struct timeval tv={3,0};if(setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof tv)||setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&tv,sizeof tv))goto fail;
 struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons((uint16_t)port),.sin_addr={.s_addr=htonl(INADDR_LOOPBACK)}};
 if(connect(fd,(struct sockaddr*)&a,sizeof a)){failure="HTTP connect failed";goto fail;}
 int z=snprintf(h,sizeof h,"%.*s %.*s HTTP/1.1\r\nHost: 127.0.0.1:%lld\r\nContent-Length: %zu\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n",(int)method.n,(const char*)method.p,(int)path.n,(const char*)path.p,(long long)port,body.n);
 if(z<=0||z>=(int)sizeof h||!lt_http_client_write(fd,h,(size_t)z)||!lt_http_client_write(fd,body.p,body.n)){failure="HTTP send failed";goto fail;}
 while(used<LT_HTTP_HEADER){size_t scan=used>3?used-3:0;ssize_t m=recv(fd,h+used,LT_HTTP_HEADER-used,0);
  if(m<=0){if(m<0&&errno==EINTR)continue;failure="HTTP response header incomplete";goto fail;}used+=(size_t)m;h[used]=0;
  for(;scan+4<=used;scan++)if(!memcmp(h+scan,"\r\n\r\n",4)){end=h+scan;break;}if(end)break;}
 if(!end){failure="HTTP response header too large";goto fail;}
 size_t header_bytes=(size_t)(end-h)+4;failure="invalid HTTP response";
 if(memchr(h,0,header_bytes))goto fail;
 char *line=strstr(h,"\r\n");if(!line||line-h<12)goto fail;*line=0;
 if(strncmp(h,"HTTP/1.0 ",9)&&strncmp(h,"HTTP/1.1 ",9))goto fail;
 if(h[9]<'2'||h[9]>'5'||h[10]<'0'||h[10]>'9'||h[11]<'0'||h[11]>'9'||(h[12]&&h[12]!=' '))goto fail;
 status=(h[9]-'0')*100+(h[10]-'0')*10+h[11]-'0';
 for(char*q=line+2;q<end;){char*p=strstr(q,"\r\n");if(!p)goto fail;*p=0;char*colon=strchr(q,':');if(!colon||colon==q)goto fail;*colon++=0;while(*colon==' '||*colon=='\t')colon++;
  if(!strcasecmp(q,"Transfer-Encoding"))goto fail;
  if(!strcasecmp(q,"Content-Length")){if(seen||!*colon)goto fail;seen=true;for(;*colon;colon++){if(*colon<'0'||*colon>'9')goto fail;n=n*10+(size_t)(*colon-'0');if(n>LT_HTTP_REPLY){failure="HTTP response body too large";goto fail;}}}
  q=p+2;}
 if(!seen||(status==204&&n))goto fail;
 if(used-header_bytes>n)goto fail;
 got=used-header_bytes;if(got)memcpy(payload,h+header_bytes,got);
 while(got<n){ssize_t m=recv(fd,payload+got,n-got,0);if(m<=0){if(m<0&&errno==EINTR)continue;failure="HTTP response body incomplete";goto fail;}got+=(size_t)m;}
 close(fd);HttpResponse*r=lt_alloc(sizeof*r);*r=(HttpResponse){status,lt_copy_in(lt_region,lt_s((const char *)payload,n))};*out=r;return true;
 fail:if(fd>=0)close(fd);*err=lt_s(failure,strlen(failure));return false;
}

#endif

#ifndef LT_NO_HTTP
/* Explicit stable local port; old ephemeral listen remains byte-identical. */
static bool lt_http_listen_on(I port,HttpServer **out,S *err){
 if(port<0||port>65535){*err=lt_s("invalid port",12);return false;}
 int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0){*err=lt_s("socket failed",13);return false;}
 int yes=1;struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons((uint16_t)port),.sin_addr={.s_addr=htonl(INADDR_LOOPBACK)}};socklen_t n=sizeof a;
 if(setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&yes,sizeof yes)||bind(fd,(struct sockaddr*)&a,n)||listen(fd,16)||getsockname(fd,(struct sockaddr*)&a,&n)){close(fd);*err=lt_s("listen failed",13);return false;}
 signal(SIGPIPE,SIG_IGN);HttpServer *s=lt_alloc(sizeof *s);*s=(HttpServer){fd,ntohs(a.sin_port)};((Block*)s-1)->h.drop=lt_http_server_drop;*out=s;return true;
}
#endif
