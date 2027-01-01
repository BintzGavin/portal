#define _GNU_SOURCE
#include "tcp.h"
#include <arpa/inet.h>
#include <errno.h>
#include <poll.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
struct portal_tcp { int listener, peer, error; };

static int fail(struct portal_tcp *h, int e) { if (h) h->error=e; return 1; }
static int success(struct portal_tcp *h) { h->error=0; return 0; }
static void drop_fd(int *fd) { if (*fd>=0) { int old=*fd; *fd=-1; (void)close(old); } }
void tcp_drop(struct portal_tcp *h) { if(h) { drop_fd(&h->peer); drop_fd(&h->listener); free(h); } }
static int64_t now_ms(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int deadline(int64_t timeout, int64_t *out) {
    if(timeout<1 || timeout>60000) return EINVAL;
    int64_t now=now_ms(); if(now<0) return errno; *out=now+timeout; return 0;
}
static int wait_fd(int fd, short events, int64_t end) {
    for (;;) {
        int64_t now=now_ms(); if(now<0) return errno;
        if(now>=end) return ETIMEDOUT;
        struct pollfd p={.fd=fd,.events=events};
        int n=poll(&p,1,(int)(end-now));
        if(n>0) return (p.revents&POLLNVAL) ? EBADF : 0;
        if(n==0) return ETIMEDOUT;
        if(errno!=EINTR) return errno;
    }
}
static int address(const unsigned char *host,size_t n,int64_t port,
                   struct sockaddr_storage *a,socklen_t *len) {
    if(!n || n>=INET6_ADDRSTRLEN || memchr(host,0,n) || port<0 || port>65535) return EINVAL;
    char s[INET6_ADDRSTRLEN]; memcpy(s,host,n); s[n]=0;
    memset(a,0,sizeof *a);
    struct sockaddr_in *v4=(void*)a;
    if(inet_pton(AF_INET,s,&v4->sin_addr)==1) {
        v4->sin_family=AF_INET; v4->sin_port=htons((uint16_t)port); *len=sizeof *v4; return 0;
    }
    struct sockaddr_in6 *v6=(void*)a;
    if(inet_pton(AF_INET6,s,&v6->sin6_addr)==1) {
        v6->sin6_family=AF_INET6; v6->sin6_port=htons((uint16_t)port); *len=sizeof *v6; return 0;
    }
    return EINVAL;
}
static int create(struct portal_tcp **out,int fd,bool listen) {
    struct portal_tcp *h=malloc(sizeof *h);
    if(!h) { close(fd); return 1; }
    *h=(struct portal_tcp){.listener=listen?fd:-1,.peer=listen?-1:fd}; *out=h; return 0;
}
int tcp_connect(const unsigned char *host,size_t n,int64_t port,int64_t timeout,struct portal_tcp **out) {
    struct sockaddr_storage a; socklen_t len; int64_t end;
    *out=NULL;
    if(port==0 || address(host,n,port,&a,&len) || deadline(timeout,&end)) return 1;
    int fd=socket(a.ss_family,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0); if(fd<0)return 1;
    if(connect(fd,(struct sockaddr*)&a,len)<0) {
        if(errno!=EINPROGRESS && errno!=EINTR) {close(fd);return 1;}
        int e=wait_fd(fd,POLLOUT,end); socklen_t size=sizeof e;
        if(e || getsockopt(fd,SOL_SOCKET,SO_ERROR,&e,&size)<0 || e) {close(fd);return 1;}
    }
    return create(out,fd,false);
}
int tcp_listen(const unsigned char *host,size_t n,int64_t port,int64_t backlog,struct portal_tcp **out) {
    struct sockaddr_storage a; socklen_t len; *out=NULL;
    if(address(host,n,port,&a,&len) || backlog<1 || backlog>128)return 1;
    int fd=socket(a.ss_family,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0); if(fd<0)return 1;
    int one=1;
    if(setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one)<0 ||
       (a.ss_family==AF_INET6 && setsockopt(fd,IPPROTO_IPV6,IPV6_V6ONLY,&one,sizeof one)<0) ||
       bind(fd,(struct sockaddr*)&a,len)<0 || listen(fd,(int)backlog)<0) {close(fd);return 1;}
    return create(out,fd,true);
}
int tcp_port(struct portal_tcp *h,int64_t *out) {
    struct sockaddr_storage a; socklen_t n=sizeof a; int fd=h->listener>=0?h->listener:h->peer;
    if(fd<0)return fail(h,EBADF);
    if(getsockname(fd,(struct sockaddr*)&a,&n)<0)return fail(h,errno);
    *out=ntohs(a.ss_family==AF_INET?((struct sockaddr_in*)&a)->sin_port:((struct sockaddr_in6*)&a)->sin6_port);
    return success(h);
}
int tcp_accept(struct portal_tcp *h,int64_t timeout,bool *out) {
    int64_t end; int e=deadline(timeout,&end); if(e)return fail(h,e);
    if(h->listener<0)return fail(h,EBADF);
    if(h->peer>=0)return fail(h,EBUSY);
    for(;;) {
        e=wait_fd(h->listener,POLLIN,end); if(e)return fail(h,e);
        int fd=accept4(h->listener,NULL,NULL,SOCK_NONBLOCK|SOCK_CLOEXEC);
        if(fd>=0){h->peer=fd;*out=true;return success(h);}
        if(errno!=EINTR && errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=ECONNABORTED)return fail(h,errno);
    }
}
int tcp_read(struct portal_tcp *h,int64_t max,int64_t timeout,unsigned char *buf,size_t cap,size_t *written) {
    int64_t end; int e=deadline(timeout,&end); if(e)return fail(h,e);
    if(h->peer<0)return fail(h,EBADF);
    if(max<1 || (uint64_t)max>cap || max>65536)return fail(h,EINVAL);
    for(;;) {
        e=wait_fd(h->peer,POLLIN,end);if(e)return fail(h,e);
        ssize_t n=recv(h->peer,buf,(size_t)max,0);
        if(n>=0){*written=(size_t)n;return success(h);}
        if(errno!=EINTR && errno!=EAGAIN && errno!=EWOULDBLOCK)return fail(h,errno);
    }
}
int tcp_write(struct portal_tcp *h,const unsigned char *buf,size_t n,int64_t timeout,int64_t *out) {
    int64_t end; int e=deadline(timeout,&end); if(e)return fail(h,e);
    if(h->peer<0)return fail(h,EBADF);
    if(n>65536)return fail(h,EINVAL);
    if(!n){*out=0;return success(h);}
    for(;;) {
        e=wait_fd(h->peer,POLLOUT,end);if(e)return fail(h,e);
        ssize_t count=send(h->peer,buf,n,MSG_NOSIGNAL);
        if(count>0){*out=count;return success(h);}
        if(count==0)return fail(h,EPIPE);
        if(errno!=EINTR && errno!=EAGAIN && errno!=EWOULDBLOCK)return fail(h,errno);
    }
}
int tcp_shutdown_write(struct portal_tcp *h,bool *out) {
    if(h->peer<0)return fail(h,EBADF);
    if(shutdown(h->peer,SHUT_WR)<0)return fail(h,errno);
    *out=true;return success(h);
}
int tcp_close_peer(struct portal_tcp *h,bool *out) { drop_fd(&h->peer); *out=true; return success(h); }
int tcp_close(struct portal_tcp *h,bool *out) { drop_fd(&h->peer); drop_fd(&h->listener); *out=true; return success(h); }
int tcp_last_errno(struct portal_tcp *h,int64_t *out) { *out=h->error; return 0; }
