/* Narrow stable SQLite C ABI for the installed Linux versioned library.
 * No dev header installed in qualification environment. Public functions
 * declared explicitly; opaque SQLite objects are never dereferenced. */
typedef struct sqlite3 sqlite3;
typedef struct sqlite3_stmt sqlite3_stmt;
typedef long long sqlite3_int64;
_Static_assert(sizeof(sqlite3_int64)==8,"SQLite ABI requires int64");
extern int sqlite3_open_v2(const char*,sqlite3**,int,const char*);
extern int sqlite3_close_v2(sqlite3*);
extern int sqlite3_db_readonly(sqlite3*,const char*);
extern int sqlite3_busy_timeout(sqlite3*,int);
extern int sqlite3_exec(sqlite3*,const char*,int(*)(void*,int,char**,char**),void*,char**);
extern int sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
extern int sqlite3_finalize(sqlite3_stmt*);
extern int sqlite3_reset(sqlite3_stmt*);
extern int sqlite3_clear_bindings(sqlite3_stmt*);
extern int sqlite3_step(sqlite3_stmt*);
extern int sqlite3_bind_parameter_count(sqlite3_stmt*);
extern int sqlite3_bind_int64(sqlite3_stmt*,int,sqlite3_int64);
extern int sqlite3_bind_double(sqlite3_stmt*,int,double);
extern int sqlite3_bind_blob(sqlite3_stmt*,int,const void*,int,void(*)(void*));
extern int sqlite3_bind_null(sqlite3_stmt*,int);
extern const void *sqlite3_column_blob(sqlite3_stmt*,int);
extern int sqlite3_bind_text(sqlite3_stmt*,int,const char*,int,void(*)(void*));
extern int sqlite3_column_count(sqlite3_stmt*);
extern int sqlite3_column_type(sqlite3_stmt*,int);
extern sqlite3_int64 sqlite3_column_int64(sqlite3_stmt*,int);
extern double sqlite3_column_double(sqlite3_stmt*,int);
extern const unsigned char *sqlite3_column_text(sqlite3_stmt*,int);
extern int sqlite3_column_bytes(sqlite3_stmt*,int);
extern int sqlite3_changes(sqlite3*);
typedef struct {sqlite3 *p; size_t stmts;} LTDB;
typedef struct {sqlite3_stmt *p; LTDB *db; bool stepped,row;} LTST;
static bool lt_db_err(S *e,const char *z){*e=lt_s(z,strlen(z));return false;}
static char *lt_db_cstr(S s){if(memchr(s.p,0,s.n)||s.n>1048576)return NULL;char *p=lt_alloc(s.n+1);memcpy(p,s.p,s.n);p[s.n]=0;return p;}
static void lt_db_drop(void *raw){LTDB *d=raw;if(d->p)sqlite3_close_v2(d->p);d->p=NULL;}
static void lt_stmt_drop(void *raw){LTST *s=raw;if(s->p){sqlite3_finalize(s->p);s->p=NULL;s->db->stmts--;}}
static bool lt_db_open_flags(S path,int flags,int readonly,LTDB **v,S *err){
 if(!path.n)return lt_db_err(err,"invalid database path");
 char *z=lt_db_cstr(path);if(!z)return lt_db_err(err,"invalid database path");
 sqlite3 *p=NULL;int rc=sqlite3_open_v2(z,&p,flags,NULL);lt_release(z);
 if(rc||!p){if(p)sqlite3_close_v2(p);return lt_db_err(err,"database open failed");}
 if(readonly>=0&&sqlite3_db_readonly(p,"main")!=readonly){sqlite3_close_v2(p);return lt_db_err(err,"database access mode unavailable");}
 if(sqlite3_busy_timeout(p,1000)||sqlite3_exec(p,"PRAGMA foreign_keys=ON",NULL,NULL,NULL)){sqlite3_close_v2(p);return lt_db_err(err,"database setup failed");}
 LTDB *d=lt_alloc(sizeof(*d));*d=(LTDB){p,0};((Block*)d-1)->h.drop=lt_db_drop;*v=d;return true;
}
static bool lt_db_open(S path,LTDB **v,S *err){
 /* Preserve the original create-or-open operation, including SQLite's
    historical read-write-to-read-only fallback behavior. */
 return lt_db_open_flags(path,2|4,-1,v,err);
}
static bool lt_db_open_mode(S path,S mode,LTDB **v,S *err){
 int flags,readonly;
 if(mode.n==9&&!memcmp(mode.p,"read-only",9)){flags=1;readonly=1;}
 else if(mode.n==10&&!memcmp(mode.p,"read-write",10)){flags=2;readonly=0;}
 else if(mode.n==6&&!memcmp(mode.p,"create",6)){flags=2|4;readonly=0;}
 else return lt_db_err(err,"invalid database mode");
 /* Explicit modes accept ordinary file paths. URI flags must not override
    a caller's access mode. Memory is allowed only with explicit creation. */
 if((path.n>=5&&!memcmp(path.p,"file:",5))||
    (flags!=6&&path.n==8&&!memcmp(path.p,":memory:",8)))
  return lt_db_err(err,"database mode requires ordinary path");
 return lt_db_open_flags(path,flags,readonly,v,err);
}
static bool lt_db_close(LTDB *d,I *v,S *err){if(!d||!d->p||d->stmts)return lt_db_err(err,"database closed or statements active");if(sqlite3_close_v2(d->p))return lt_db_err(err,"database close failed");d->p=NULL;*v=0;return true;}
static bool lt_db_exec(LTDB *d,S sql,I *v,S *err){if(!d||!d->p)return lt_db_err(err,"database closed");char *z=lt_db_cstr(sql);if(!z)return lt_db_err(err,"invalid SQL");int rc=sqlite3_exec(d->p,z,NULL,NULL,NULL);lt_release(z);if(rc)return lt_db_err(err,"database execution failed");*v=sqlite3_changes(d->p);return true;}
static bool lt_db_prepare(LTDB *d,S sql,LTST **v,S *err){if(!d||!d->p||!sql.n)return lt_db_err(err,"database closed or empty SQL");char *z=lt_db_cstr(sql);if(!z)return lt_db_err(err,"invalid SQL");sqlite3_stmt *p=NULL;const char *tail=NULL;int rc=sqlite3_prepare_v2(d->p,z,-1,&p,&tail);
 if(rc||!p){if(p)sqlite3_finalize(p);lt_release(z);return lt_db_err(err,"prepare failed");}while(tail&&(*tail==' '||*tail=='\t'||*tail=='\n'||*tail=='\r'))tail++;
 bool extra=tail&&*tail;lt_release(z);if(extra){sqlite3_finalize(p);return lt_db_err(err,"one prepared statement required");}
 LTST *s=lt_alloc(sizeof(*s));*s=(LTST){p,d,false,false};d->stmts++;((Block*)s-1)->h.drop=lt_stmt_drop;*v=s;return true;}
static bool lt_stmt_bind_i64(LTST *s,I index,I x,I *v,S *err){if(!s||!s->p||s->stepped||index<1||index>sqlite3_bind_parameter_count(s->p)||sqlite3_bind_int64(s->p,(int)index,(sqlite3_int64)x))return lt_db_err(err,"bind failed");*v=0;return true;}
static bool lt_stmt_bind_text(LTST *s,I index,S x,I *v,S *err){if(!s||!s->p||s->stepped||index<1||index>sqlite3_bind_parameter_count(s->p)||x.n>1048576||sqlite3_bind_text(s->p,(int)index,(const char*)x.p,(int)x.n,(void(*)(void*))-1))return lt_db_err(err,"bind failed");*v=0;return true;}
static bool lt_stmt_step(LTST *s,I *v,S *err){if(!s||!s->p||(s->stepped&&!s->row))return lt_db_err(err,"statement completed");s->stepped=true;int rc=sqlite3_step(s->p);s->row=rc==100;if(rc!=100&&rc!=101)return lt_db_err(err,"step failed");*v=s->row?1:0;return true;}
static bool lt_stmt_i64(LTST *s,I index,I *v,S *err){if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p)||sqlite3_column_type(s->p,(int)index)!=1)return lt_db_err(err,"integer column required");*v=(I)sqlite3_column_int64(s->p,(int)index);return true;}
static bool lt_stmt_text(LTST *s,I index,S *v,S *err){if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p)||sqlite3_column_type(s->p,(int)index)!=3)return lt_db_err(err,"text column required");const unsigned char *p=sqlite3_column_text(s->p,(int)index);int n=sqlite3_column_bytes(s->p,(int)index);if(!p||n<0||n>1048576)return lt_db_err(err,"text column unavailable");*v=lt_copy_in(lt_region,(S){p,(size_t)n});return true;}
/* Reuse a prepared statement: reset the cursor and clear every binding.
 * SQLite reset reports the previous execution error, but still rewinds its VM.
 * Return that prior error (if any) after clearing, allowing safe explicit retry. */
static bool lt_stmt_reset(LTST *s,I *v,S *err){
 if(!s||!s->p)return lt_db_err(err,"statement closed");
 int rc=sqlite3_reset(s->p);
 s->row=false;
 if(sqlite3_clear_bindings(s->p)){
  s->stepped=true;return lt_db_err(err,"statement binding clear failed");
 }
 s->stepped=false;
 if(rc)return lt_db_err(err,"statement reset reported previous step error");
 *v=0;return true;
}
static bool lt_stmt_close(LTST *s,I *v,S *err){if(!s||!s->p)return lt_db_err(err,"statement closed");int rc=sqlite3_finalize(s->p);s->p=NULL;s->db->stmts--;if(rc)return lt_db_err(err,"statement finalize failed");*v=0;return true;}

/* Typed nullable/binary columns. Empty BLOB is not SQL NULL. */
static bool lt_stmt_bind_blob(LTST *s,I index,S x,I *v,S *err){if(!s||!s->p||s->stepped||index<1||index>sqlite3_bind_parameter_count(s->p)||x.n>1048576||sqlite3_bind_blob(s->p,(int)index,x.n?x.p:(const unsigned char*)"", (int)x.n,(void(*)(void*))-1))return lt_db_err(err,"blob bind failed");*v=0;return true;}
static bool lt_stmt_bind_null(LTST *s,I index,I *v,S *err){if(!s||!s->p||s->stepped||index<1||index>sqlite3_bind_parameter_count(s->p)||sqlite3_bind_null(s->p,(int)index))return lt_db_err(err,"null bind failed");*v=0;return true;}
static bool lt_stmt_is_null(LTST *s,I index,bool *v,S *err){if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p))return lt_db_err(err,"column unavailable");*v=sqlite3_column_type(s->p,(int)index)==5;return true;}
static bool lt_stmt_blob(LTST *s,I index,S *v,S *err){if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p)||sqlite3_column_type(s->p,(int)index)!=4)return lt_db_err(err,"blob column required");const void *p=sqlite3_column_blob(s->p,(int)index);int n=sqlite3_column_bytes(s->p,(int)index);if(n<0||n>1048576||(!p&&n))return lt_db_err(err,"blob column unavailable");*v=n?lt_copy_in(lt_region,(S){p,(size_t)n}):lt_s("",0);return true;}

/* Metadata-only strict BLOB length; no region-owned byte materialization. */
static bool lt_stmt_blob_size(LTST *s,I index,I *v,S *err){if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p)||sqlite3_column_type(s->p,(int)index)!=4)return lt_db_err(err,"blob column required");int n=sqlite3_column_bytes(s->p,(int)index);if(n<0||n>1048576)return lt_db_err(err,"blob column unavailable");*v=(I)n;return true;}

/* SQLite REAL values use the existing finite IEEE binary64 language type.
 * Do not silently coerce INTEGER/TEXT/BLOB/NULL or propagate SQL infinities. */
static bool lt_stmt_bind_f64(LTST *s,I index,F x,I *v,S *err){
 if(!s||!s->p||s->stepped||index<1||index>sqlite3_bind_parameter_count(s->p))return lt_db_err(err,"real bind failed");
 if(!isfinite(x))return lt_db_err(err,"nonfinite real bind");
 if(sqlite3_bind_double(s->p,(int)index,x))return lt_db_err(err,"real bind failed");
 *v=0;return true;
}
static bool lt_stmt_f64(LTST *s,I index,F *v,S *err){
 if(!s||!s->p||!s->row||index<0||index>=sqlite3_column_count(s->p)||sqlite3_column_type(s->p,(int)index)!=2)return lt_db_err(err,"real column required");
 F x=(F)sqlite3_column_double(s->p,(int)index);
 if(!isfinite(x))return lt_db_err(err,"nonfinite real column");
 *v=x;return true;
}

static bool lt_stmt_param_count(LTST *s,I *v,S *err){if(!s||!s->p||s->stepped)return lt_db_err(err,"parameter count unavailable");*v=sqlite3_bind_parameter_count(s->p);return true;}
