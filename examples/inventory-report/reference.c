#include <stdint.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
int ledger_open(const unsigned char*,size_t,uint64_t*);
void ledger_close(uint64_t);
int ledger_prepare(uint64_t,const unsigned char*,size_t,uint64_t*);
void ledger_finalize(uint64_t);
int ledger_bind_text(uint64_t,int,const unsigned char*,size_t);
int ledger_bind_i64(uint64_t,int,int64_t);
int ledger_step(uint64_t);
int ledger_column(uint64_t,int,int64_t*);
static int number(const char *s,int64_t *v){
 char *end;errno=0;if(!*s||(*s!='-'&&*s!='+'&&(*s<'0'||*s>'9')))return 0;
 long long n=strtoll(s,&end,10);if(errno||*end||s==end)return 0;*v=n;return 1;
}
int main(int argc,char **argv){
 int64_t lo,hi;if(argc!=5||!number(argv[3],&lo)||!number(argv[4],&hi)||lo>hi)return 1;
 uint64_t db=0,st=0;if(ledger_open((unsigned char*)argv[1],strlen(argv[1]),&db))return 2;
 const char *sql="SELECT sku,SUM(delta),COUNT(*) FROM movement WHERE location=?1 AND ts>=?2 AND ts<?3 GROUP BY sku ORDER BY sku";
 int rc=0;
 if(ledger_prepare(db,(const unsigned char*)sql,strlen(sql),&st)){rc=3;goto done;}
 if(ledger_bind_text(st,1,(unsigned char*)argv[2],strlen(argv[2]))||ledger_bind_i64(st,2,lo)||ledger_bind_i64(st,3,hi)){rc=3;goto done;}
 for(;;){int step=ledger_step(st);if(step==101)break;if(step!=100){rc=4;break;}
  int64_t x,y,z;if(ledger_column(st,0,&x)||ledger_column(st,1,&y)||ledger_column(st,2,&z)){rc=4;break;}
  printf("%" PRId64 " %" PRId64 " %" PRId64 "\n",x,y,z);
 }
 done:ledger_finalize(st);ledger_close(db);return rc;
}
