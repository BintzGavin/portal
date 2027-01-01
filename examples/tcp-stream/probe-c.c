/* Test-only, same adapter implementation; lower kernel send buffer to force
 * a real short send deterministically without adding a public tuning API. */
#include "tcp.c"
#include <stdio.h>
int main(int argc, char **argv) {
    if(argc!=3)return 2;
    struct portal_tcp *h=NULL;
    if(tcp_connect((const unsigned char*)argv[1],strlen(argv[1]),strtol(argv[2],NULL,10),1000,&h))return 3;
    int snd=4096;
    if(setsockopt(h->peer,SOL_SOCKET,SO_SNDBUF,&snd,sizeof snd)){tcp_drop(h);return 4;}
    unsigned char buf[65536];memset(buf,0xa5,sizeof buf);int64_t count=0;
    if(tcp_write(h,buf,sizeof buf,1000,&count) || count<=0 || count>=(int64_t)sizeof buf){tcp_drop(h);return 5;}
    printf("%lld\n",(long long)count);tcp_drop(h);return 0;
}
