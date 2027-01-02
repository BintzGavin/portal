#include "library.h"
#include <assert.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>
#include <limits.h>
#include <stdio.h>
static void error_has(const char *message){size_t n=strlen(message);assert(portal_quote_error_size()==n);assert(!memcmp(portal_quote_last_error(),message,n));}
static void one(void){
 int64_t out=-999;
 assert(portal_quote_shipment(12,17,3,&out)==0&&out==207&&portal_quote_error_size()==0);
 out=-999;assert(portal_quote_shipment(-1,17,3,&out)==1&&out==-999);error_has("negative quote input");
 sched_yield();error_has("negative quote input");
 out=-999;assert(portal_quote_shipment(INT64_MAX,2,0,&out)==1&&out==-999);error_has("i64 overflow");
 out=-999;assert(portal_quote_unit_price(7,0,&out)==3&&out==-999);error_has("invalid division");
 sched_yield();error_has("invalid division");
 assert(portal_quote_unit_price(7,2,&out)==0&&out==3&&portal_quote_error_size()==0);
 out=-999;assert(portal_quote_unit_price(INT64_MIN,-1,&out)==3&&out==-999);error_has("invalid division");
 assert(portal_quote_shipment(0,0,0,&out)==0&&out==0);
 uint8_t raw[3]={'A',0,255}, expected[6]={'A',0,255,':','4','2'}, buf[12];
 memset(buf,0xcc,sizeof buf);size_t n=999;
 assert(portal_quote_pack_label(raw,3,42,buf,2,&n)==4&&n==6);
 for(size_t i=0;i<sizeof buf;i++)assert(buf[i]==0xcc);
 n=999;assert(portal_quote_pack_label(raw,3,42,NULL,0,&n)==4&&n==6);
 n=999;assert(portal_quote_pack_label(raw,3,42,buf,sizeof buf,&n)==0&&n==6&&!memcmp(buf,expected,6)&&buf[6]==0xcc);
 n=999;assert(portal_quote_pack_label(NULL,1,42,buf,sizeof buf,&n)==2&&n==999);error_has("invalid host argument");
 n=999;assert(portal_quote_pack_label(raw,1048577,42,buf,sizeof buf,&n)==2&&n==999);
 uint8_t first=0;assert(portal_quote_first_byte(raw+2,1,&first)==0&&first==255);
 first=55;assert(portal_quote_first_byte(NULL,0,&first)==1&&first==55);error_has("empty bytes");
 n=999;uint8_t big[81];memset(big,'x',sizeof big);assert(portal_quote_pack_label(big,sizeof big,42,buf,sizeof buf,&n)==1&&n==999);error_has("label too long");
}
static void *worker(void *arg){(void)arg;for(int i=0;i<250;i++)one();return NULL;}
int main(void){assert(portal_quote_abi()==1);for(int i=0;i<10;i++)one();pthread_t jobs[4];for(int j=0;j<4;j++)assert(!pthread_create(&jobs[j],NULL,worker,NULL));for(int j=0;j<4;j++)assert(!pthread_join(jobs[j],NULL));one();puts("C host checked failures, trap recovery, caller buffers and four TLS threads PASS");return 0;}
