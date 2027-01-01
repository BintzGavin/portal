/* Thin, application-local C ABI bridge; the same external SQLite library used
 * by Portal. No query, aggregation, or application logic lives in this file. */
#include <stdint.h>
#include <stddef.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
typedef struct sqlite3 sqlite3;
typedef struct sqlite3_stmt sqlite3_stmt;
extern int sqlite3_open_v2(const char*,sqlite3**,int,const char*);
extern int sqlite3_close_v2(sqlite3*);
extern int sqlite3_db_readonly(sqlite3*,const char*);
extern int sqlite3_busy_timeout(sqlite3*,int);
extern int sqlite3_exec(sqlite3*,const char*,int(*)(void*,int,char**,char**),void*,char**);
extern int sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
extern int sqlite3_bind_text(sqlite3_stmt*,int,const char*,int,void(*)(void*));
extern int sqlite3_bind_int64(sqlite3_stmt*,int,long long);
extern int sqlite3_step(sqlite3_stmt*);
extern int sqlite3_column_type(sqlite3_stmt*,int);
extern long long sqlite3_column_int64(sqlite3_stmt*,int);
extern int sqlite3_finalize(sqlite3_stmt*);
int ledger_open(const unsigned char *path,size_t n,uint64_t *out){
 if(!n||n>1048576||memchr(path,0,n)||(n>=5&&!memcmp(path,"file:",5))||(n==8&&!memcmp(path,":memory:",8)))return 1;
 char *p=malloc(n+1);if(!p)return 1;memcpy(p,path,n);p[n]=0;
 sqlite3 *db=NULL;int rc=sqlite3_open_v2(p,&db,1,NULL);free(p);
 if(rc||!db||sqlite3_db_readonly(db,"main")!=1||sqlite3_busy_timeout(db,1000)||sqlite3_exec(db,"PRAGMA foreign_keys=ON",NULL,NULL,NULL)){
  if(db)sqlite3_close_v2(db);return 1;
 }
 *out=(uint64_t)(uintptr_t)db;return 0;
}
void ledger_close(uint64_t h){if(h)sqlite3_close_v2((sqlite3*)(uintptr_t)h);}
int ledger_prepare(uint64_t h,const unsigned char *sql,size_t n,uint64_t *out){
 if(!n||n>INT_MAX)return 1;sqlite3_stmt *s=NULL;
 int rc=sqlite3_prepare_v2((sqlite3*)(uintptr_t)h,(const char*)sql,(int)n,&s,NULL);
 if(rc||!s){if(s)sqlite3_finalize(s);return 1;}
 *out=(uint64_t)(uintptr_t)s;return 0;
}
void ledger_finalize(uint64_t h){if(h)sqlite3_finalize((sqlite3_stmt*)(uintptr_t)h);}
int ledger_bind_text(uint64_t h,int i,const unsigned char *p,size_t n){
 if(n>1048576)return 1;
 return sqlite3_bind_text((sqlite3_stmt*)(uintptr_t)h,i,n?(const char*)p:"",(int)n,(void(*)(void*))-1);
}
int ledger_bind_i64(uint64_t h,int i,int64_t v){return sqlite3_bind_int64((sqlite3_stmt*)(uintptr_t)h,i,(long long)v);}
int ledger_step(uint64_t h){return sqlite3_step((sqlite3_stmt*)(uintptr_t)h);}
int ledger_column(uint64_t h,int i,int64_t *v){
 sqlite3_stmt *s=(sqlite3_stmt*)(uintptr_t)h;if(sqlite3_column_type(s,i)!=1)return 1;*v=(int64_t)sqlite3_column_int64(s,i);return 0;
}
