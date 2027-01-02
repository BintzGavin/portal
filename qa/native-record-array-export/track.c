#include <assert.h>
#include <limits.h>
static void clear(void){assert(lt_blocks==0&&lt_readers==0&&!lt_region&&!lt_root.head&&!lt_root.strings&&!lt_embed_active&&!abi_stage_live);}
int main(void){
 field_record_Sample a[]={{1,12,2,1},{2,8,0,1}};
 field_record_Reading out[2]={{77,77,1},{88,88,1}};size_t n=99;
 unsigned char prior[sizeof out];memcpy(prior,out,sizeof out);
 abi_stage_fail=1;assert(field_adjust(a,2,0,out,2,&n)==3&&n==99&&!memcmp(prior,out,sizeof out));clear();
 abi_stage_fail=0;assert(field_divide(a,2,out,2,&n)==3&&n==99&&!memcmp(prior,out,sizeof out));clear();
 a[1].m_raw=INT64_MAX;a[1].m_offset=1;
 assert(field_adjust(a,2,0,out,2,&n)==1&&n==99&&!memcmp(prior,out,sizeof out));clear();
 a[1].m_raw=8;assert(field_adjust(a,2,0,out,1,&n)==4&&n==2&&!memcmp(prior,out,sizeof out));clear();
 assert(field_adjust(a,2,0,out,2,&n)==0&&n==2&&out[1].m_value==9);clear();
 assert(field_adjust(NULL,0,0,NULL,0,&n)==0&&n==0);clear();
 return 0;
}
