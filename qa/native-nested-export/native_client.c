#include "library.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <float.h>
#include <assert.h>
typedef observed_record_Observation O;
typedef observed_record_Calibration C;
#ifdef __cplusplus
#define ALIGN(T) alignof(T)
#else
#define ALIGN(T) _Alignof(T)
#endif
#ifdef FLAT
#define VALID(x) ((x).m_calibration__valid)
#define OFFSET(x) ((x).m_calibration__offset)
#define SCALE(x) ((x).m_calibration__scale)
#else
#define VALID(x) ((x).m_calibration.m_valid)
#define OFFSET(x) ((x).m_calibration.m_offset)
#define SCALE(x) ((x).m_calibration.m_scale)
#endif
static uint32_t bits32(float x){uint32_t v;memcpy(&v,&x,4);return v;}
static uint64_t bits64(double x){uint64_t v;memcpy(&v,&x,8);return v;}
static float real32(uint32_t v){float x;memcpy(&x,&v,4);return x;}
static double real64(uint64_t v){double x;memcpy(&x,&v,8);return x;}
static unsigned tests=0;
#define REQUIRE(x) do{tests++;if(!(x)){fprintf(stderr,"FAIL %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static int full(const void *p,size_t n){const unsigned char *b=(const unsigned char*)p;for(size_t i=0;i<n;i++)if(b[i]!=0xa5)return 0;return 1;}
static int equal(O a,O b){return a.m_channel==b.m_channel&&VALID(a)==VALID(b)&&a.m_flags==b.m_flags&&bits32(SCALE(a))==bits32(SCALE(b))&&bits32(a.m_reading)==bits32(b.m_reading)&&bits64(OFFSET(a))==bits64(OFFSET(b))&&bits64(a.m_distance)==bits64(b.m_distance);}
static O make(size_t i,int cal){
 O x;memset(&x,0,sizeof x);x.m_channel=(uint16_t)((i*17)%65536);x.m_flags=(uint8_t)((i*13)%256);
 #ifdef FLAT
 VALID(x)=cal?1:(uint8_t)(i%2);SCALE(x)=1.5f;OFFSET(x)=-0.25;
 #else
 C c;memset(&c,0,sizeof c);c.m_valid=cal?1:(uint8_t)(i%2);c.m_scale=1.5f;c.m_offset=-0.25;x.m_calibration=c;
 #endif
 x.m_reading=((int)(i%129)-64)*0.125f;x.m_distance=1000+i*0.25;return x;
}
static O adjusted(O x){x.m_reading*=SCALE(x);x.m_distance+=OFFSET(x);return x;}
static void recover(O x){O out;memset(&out,0xa5,sizeof out);REQUIRE(observed_calibrate(&x,&out)==0);REQUIRE(equal(out,adjusted(x)));}
int main(void){
 REQUIRE(observed_abi()==4);REQUIRE(sizeof(C)==24&&ALIGN(C)==8&&offsetof(C,m_valid)==0&&offsetof(C,m_offset)==8&&offsetof(C,m_scale)==16);
 #ifdef FLAT
 REQUIRE(sizeof(O)==40&&ALIGN(O)==8&&offsetof(O,m_channel)==0&&offsetof(O,m_calibration__valid)==2&&offsetof(O,m_calibration__offset)==8&&offsetof(O,m_calibration__scale)==16&&offsetof(O,m_flags)==20&&offsetof(O,m_reading)==24&&offsetof(O,m_distance)==32);
 #else
 REQUIRE(sizeof(O)==48&&ALIGN(O)==8&&offsetof(O,m_channel)==0&&offsetof(O,m_calibration)==8&&offsetof(O,m_calibration.m_valid)==8&&offsetof(O,m_calibration.m_offset)==16&&offsetof(O,m_calibration.m_scale)==24&&offsetof(O,m_flags)==32&&offsetof(O,m_reading)==36&&offsetof(O,m_distance)==40);
 #endif
 O normal=make(0,1),out;normal.m_channel=513;normal.m_flags=166;normal.m_reading=2.5f;normal.m_distance=1024.125;
 REQUIRE(observed_pass_observation(&normal,&out)==0&&equal(out,normal));REQUIRE(observed_calibrate(&normal,&out)==0&&equal(out,adjusted(normal))&&bits32(out.m_reading)==bits32(3.75f)&&bits64(out.m_distance)==bits64(1023.875));
 const uint32_t e32[]={0,0x80000000,1,0x80000001,0x007fffff,0x00800000,0x7f7fffff,0xff7fffff};const uint64_t e64[]={0,UINT64_C(0x8000000000000000),1,UINT64_C(0x8000000000000001),UINT64_C(0x000fffffffffffff),UINT64_C(0x0010000000000000),UINT64_C(0x7fefffffffffffff),UINT64_C(0xffefffffffffffff)};
 for(size_t i=0;i<8;i++){O x=normal;SCALE(x)=x.m_reading=real32(e32[i]);OFFSET(x)=x.m_distance=real64(e64[i]);REQUIRE(observed_pass_observation(&x,&out)==0&&equal(out,x));float f;double d;REQUIRE(observed_signal_gain(x.m_reading,1,&f)==0&&bits32(f)==e32[i]);REQUIRE(observed_distance_identity(x.m_distance,&d)==0&&bits64(d)==e64[i]);}
 const uint32_t nf32[]={0x7f800000,0xff800000,0x7fc00001};const uint64_t nf64[]={UINT64_C(0x7ff0000000000000),UINT64_C(0xfff0000000000000),UINT64_C(0x7ff8000000000001)};
 for(size_t i=0;i<3;i++){
  for(int field=0;field<4;field++){O x=normal;if(field==0)SCALE(x)=real32(nf32[i]);if(field==1)x.m_reading=real32(nf32[i]);if(field==2)OFFSET(x)=real64(nf64[i]);if(field==3)x.m_distance=real64(nf64[i]);memset(&out,0xa5,sizeof out);REQUIRE(observed_pass_observation(&x,&out)==2&&full(&out,sizeof out));}
  float f;double d;memset(&f,0xa5,4);memset(&d,0xa5,8);REQUIRE(observed_signal_gain(real32(nf32[i]),1,&f)==2&&full(&f,4));REQUIRE(observed_signal_gain(1,real32(nf32[i]),&f)==2&&full(&f,4));REQUIRE(observed_distance_identity(real64(nf64[i]),&d)==2&&full(&d,8));REQUIRE(observed_distance_sum(real64(nf64[i]),1,&d)==2&&full(&d,8));REQUIRE(observed_distance_sum(1,real64(nf64[i]),&d)==2&&full(&d,8));
 }
 O x=normal;VALID(x)=2;memset(&out,0xa5,sizeof out);REQUIRE(observed_pass_observation(&x,&out)==2&&full(&out,sizeof out));VALID(x)=0;REQUIRE(observed_calibrate(&x,&out)==1&&full(&out,sizeof out));
 float f;double d;memset(&f,0xa5,4);memset(&d,0xa5,8);REQUIRE(observed_signal_gain(FLT_MAX,2,&f)==1&&full(&f,4));REQUIRE(observed_distance_sum(DBL_MAX,DBL_MAX,&d)==3&&full(&d,8));recover(normal);
 x=normal;OFFSET(x)=x.m_distance=DBL_MAX;REQUIRE(observed_calibrate(&x,&out)==3&&full(&out,sizeof out));recover(normal);
 size_t written=9977;REQUIRE(observed_batch(NULL,0,NULL,0,&written)==0&&written==0);
 O *in=(O*)malloc(8193*sizeof(O));O *buf=(O*)malloc(8193*sizeof(O));REQUIRE(in&&buf);
 const size_t counts[]={1,3,8192};
 for(size_t k=0;k<3;k++){size_t n=counts[k];for(size_t i=0;i<n;i++)in[i]=make(i,0);written=9977;REQUIRE(observed_batch(in,n,buf,n,&written)==0&&written==n);for(size_t i=0;i<n;i++)REQUIRE(equal(buf[i],in[i]));for(size_t i=0;i<n;i++)in[i]=make(i,1);written=9977;REQUIRE(observed_batch_calibrate(in,n,buf,n,&written)==0&&written==n);for(size_t i=0;i<n;i++)REQUIRE(equal(buf[i],adjusted(in[i])));}
 size_t n=3;for(size_t i=0;i<8193;i++)in[i]=make(i,1);memset(buf,0xa5,8193*sizeof(O));written=9977;
 REQUIRE(observed_batch(in,8193,buf,8193,&written)==2&&written==9977&&full(buf,8193*sizeof(O)));REQUIRE(observed_batch(in,n,buf,8193,&written)==2&&written==9977&&full(buf,8193*sizeof(O)));
 REQUIRE(observed_batch(in,n,NULL,0,&written)==4&&written==n);written=9977;REQUIRE(observed_batch(in,n,buf,2,&written)==4&&written==n&&full(buf,8193*sizeof(O)));
 REQUIRE(observed_batch(in,n,buf,n,&written)==0&&written==n&&equal(buf[2],in[2]));memset(buf,0xa5,8193*sizeof(O));written=9977;
 VALID(in[2])=2;REQUIRE(observed_batch(in,n,buf,n,&written)==2&&written==9977&&full(buf,8193*sizeof(O)));in[2]=make(2,1);SCALE(in[2])=real32(nf32[1]);REQUIRE(observed_batch(in,n,buf,n,&written)==2&&written==9977&&full(buf,8193*sizeof(O)));
 in[2]=make(2,0);VALID(in[2])=0;REQUIRE(observed_batch_calibrate(in,n,buf,n,&written)==1&&written==9977&&full(buf,8193*sizeof(O)));
 in[2]=make(2,1);OFFSET(in[2])=in[2].m_distance=DBL_MAX;REQUIRE(observed_batch_calibrate(in,n,buf,n,&written)==3&&written==9977&&full(buf,8193*sizeof(O)));in[2]=make(2,1);REQUIRE(observed_batch_calibrate(in,n,buf,n,&written)==0&&written==n&&equal(buf[2],adjusted(in[2])));
 free(in);free(buf);printf("PASS %u assertions size=%zu align=%zu\n",tests,sizeof(O),ALIGN(O));return 0;
}
