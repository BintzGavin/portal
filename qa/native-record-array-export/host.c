#include "stock/library.h"
#include "field/library.h"
#include <assert.h>
#include <limits.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
static void one(void){
 stock_record_Entry s[]={{2,7,1,1},{3,5,0,2},{4,11,1,3}};
 stock_record_Summary a={-9,-9};
 assert(stock_assess(s,3,&a)==0&&a.m_amount==58&&a.m_count==2);
 assert(stock_assess(NULL,0,&a)==0&&a.m_amount==0&&a.m_count==0);
 s[2].m_eligible=2;a.m_count=-9;
 assert(stock_assess(s,3,&a)==2&&a.m_count==-9);
 s[2].m_eligible=1;s[2].m_units=INT64_MAX;
 assert(stock_assess(s,3,&a)==1&&a.m_count==-9);
 assert(stock_assess(s,STOCK_RECORD_ARRAY_MAX+1,&a)==2&&a.m_count==-9);
 assert(stock_assess(NULL,1,&a)==2&&a.m_count==-9);
 field_record_Sample f[]={{11,5,1,1},{22,18,3,0},{33,7,4,1}};
 field_record_Reading out[4];memset(out,0xA5,sizeof out);size_t n=77;
 unsigned char before[sizeof out];memcpy(before,out,sizeof out);
 assert(field_adjust(f,3,9,out,1,&n)==4&&n==2&&!memcmp(before,out,sizeof out));
 n=77;assert(field_adjust(f,3,9,NULL,0,&n)==4&&n==2&&!memcmp(before,out,sizeof out));
 n=77;assert(field_adjust(f,3,9,out,4,&n)==0&&n==2&&out[0].m_device==11&&out[0].m_value==6&&out[0].m_alert==0&&out[1].m_device==33&&out[1].m_value==11&&out[1].m_alert==1);
 assert(!memcmp(before+2*sizeof(*out),(unsigned char *)out+2*sizeof(*out),2*sizeof(*out)));
 memcpy(before,out,sizeof out);n=77;f[2].m_active=255;
 assert(field_adjust(f,3,9,out,4,&n)==2&&n==77&&!memcmp(before,out,sizeof out));
 f[2].m_active=1;f[2].m_raw=INT64_MAX;
 assert(field_adjust(f,3,9,out,4,&n)==1&&n==77&&!memcmp(before,out,sizeof out));
 f[2].m_raw=7;f[2].m_offset=0;
 assert(field_divide(f,3,out,4,&n)==3&&n==77&&!memcmp(before,out,sizeof out));
 assert(field_error_size()==16&&!memcmp(field_last_error(),"invalid division",16));
 f[2].m_offset=1;assert(field_divide(f,3,out,4,&n)==0&&n==3&&out[2].m_value==7);
 n=77;assert(field_adjust(NULL,0,9,NULL,0,&n)==0&&n==0);
 n=77;assert(field_adjust(f,3,9,out,FIELD_RECORD_ARRAY_MAX+1,&n)==2&&n==77);
 n=77;assert(field_adjust(f,3,9,NULL,1,&n)==2&&n==77);
 assert(field_adjust(f,3,9,out,4,NULL)==2);
}
static void *worker(void *unused){(void)unused;for(int i=0;i<32;i++)one();return NULL;}
int main(void){
 assert(stock_abi()==3&&field_abi()==3);
 pthread_t t[4];for(int i=0;i<4;i++)assert(!pthread_create(t+i,NULL,worker,NULL));for(int i=0;i<4;i++)assert(!pthread_join(t[i],NULL));
 field_record_Reading item={UINT32_MAX,INT64_MIN,1};size_t n=88;
 assert(field_repeat(&item,FIELD_RECORD_ARRAY_MAX+1,NULL,0,&n)==1&&n==88);
 field_record_Reading *out=calloc(FIELD_RECORD_ARRAY_MAX,sizeof *out);assert(out);
 assert(field_repeat(&item,FIELD_RECORD_ARRAY_MAX,out,FIELD_RECORD_ARRAY_MAX,&n)==0&&n==FIELD_RECORD_ARRAY_MAX);
 for(size_t i=0;i<n;i++)assert(out[i].m_device==UINT32_MAX&&out[i].m_value==INT64_MIN&&out[i].m_alert==1);
 free(out);return 0;
}
