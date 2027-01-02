#include "parcel/library.h"
#include "sensor/library.h"
#include <assert.h>
#include <limits.h>
#include <pthread.h>
#include <string.h>
static void each(void){
 parcel_record_Parcel p={7,11,1,65535};parcel_record_Assessment a;
 memset(&a,0xA5,sizeof a);assert(parcel_assess(&p,5,&a)==0&&a.m_amount==82&&a.m_priority==1&&a.m_zone==65535);
 unsigned char before[sizeof a];memcpy(before,&a,sizeof a);
 p.m_mass=-1;assert(parcel_assess(&p,5,&a)==1&&!memcmp(before,&a,sizeof a));
 p.m_mass=INT64_MAX;assert(parcel_assess(&p,0,&a)==1&&!memcmp(before,&a,sizeof a));
 p.m_priority=2;assert(parcel_assess(&p,0,&a)==2&&!memcmp(before,&a,sizeof a));
 assert(parcel_assess(0,0,&a)==2&&!memcmp(before,&a,sizeof a));
 p.m_priority=0;p.m_mass=INT64_MIN;p.m_distance=INT64_MAX;
 parcel_record_Parcel e;assert(parcel_echo(&p,&e)==0&&e.m_mass==INT64_MIN&&e.m_distance==INT64_MAX&&e.m_priority==0&&e.m_zone==65535);
 sensor_record_Device d={UINT32_MAX,1,100,-3,INT8_MIN};sensor_record_Reading r;
 assert(sensor_report(&d,104,&r)==0&&r.m_channel==UINT32_MAX&&r.m_alert==1&&r.m_adjusted==101&&r.m_code==INT8_MIN);
 unsigned char rb[sizeof r];memcpy(rb,&r,sizeof r);
 d.m_enabled=0;assert(sensor_report(&d,104,&r)==1&&!memcmp(rb,&r,sizeof r));
 d.m_enabled=2;assert(sensor_report(&d,104,&r)==2&&!memcmp(rb,&r,sizeof r));
 d.m_enabled=1;d.m_offset=0;assert(sensor_divide(&d,104,&r)==3&&!memcmp(rb,&r,sizeof r));
 assert(sensor_error_size()>0);
 d.m_offset=2;assert(sensor_divide(&d,104,&r)==0&&r.m_adjusted==52&&r.m_code==INT8_MIN);
}
static void *worker(void *unused){(void)unused;for(int i=0;i<50;i++)each();return 0;}
int main(void){assert(parcel_abi()==2&&sensor_abi()==2);pthread_t t[4];for(int i=0;i<4;i++)assert(!pthread_create(t+i,0,worker,0));for(int i=0;i<4;i++)assert(!pthread_join(t[i],0));return 0;}
