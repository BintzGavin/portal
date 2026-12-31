/* Typed optional local developer-owned native policy ABI. Not a sandbox.
 * Each load must select a distinct absolute regular .so path. On failure
 * the retained active module and all application-owned state stay unchanged.
 * No threads, network, arbitrary signatures or external module discovery. */
#include <dlfcn.h>
typedef uint64_t (*LTPolicyABI)(void);
typedef I (*LTPolicyEval)(I,I,I);
#define LT_POLICY_ABI UINT64_C(0x4c54503100000301)
struct Policy {void *image; LTPolicyEval evaluate; char *path; dev_t dev; ino_t ino; I generation;};
typedef struct Policy Policy;
static void lt_policy_drop(void *p){
 Policy *s=p;
 if(s->image)dlclose(s->image);
 free(s->path);s->image=NULL;s->evaluate=NULL;s->path=NULL;
}
static bool lt_policy_reload(Policy *s,S path,I *out,S *err){
 if(path.n<4 || path.p[0]!='/' || path.n==SIZE_MAX || memchr(path.p,0,path.n)||memcmp(path.p+path.n-3,".so",3)){
  *err=lt_s("expected absolute local .so path",32);return false;
 }
 char *name=malloc(path.n+1);
 if(!name)lt_panic("out of memory");
 memcpy(name,path.p,path.n);name[path.n]=0;
 struct stat st;
 if(lstat(name,&st)||!S_ISREG(st.st_mode)||(s->path&&(!strcmp(s->path,name)||(s->dev==st.st_dev&&s->ino==st.st_ino)))){
  free(name);*err=lt_s("new regular module path required",32);return false;
 }
 void *h=dlopen(name,RTLD_NOW|RTLD_LOCAL);
 if(!h){free(name);*err=lt_s("cannot load policy",18);return false;}
 LTPolicyABI abi=(LTPolicyABI)dlsym(h,"portal_policy_abi");
 LTPolicyEval evaluate=(LTPolicyEval)dlsym(h,"portal_policy_eval");
 if(!abi||!evaluate||abi()!=LT_POLICY_ABI){
  dlclose(h);free(name);*err=lt_s("policy ABI mismatch",19);return false;
 }
 if(s->generation==INT64_MAX){dlclose(h);free(name);*err=lt_s("policy generation exhausted",27);return false;}
 lt_policy_drop(s);s->image=h;s->evaluate=evaluate;s->path=name;s->dev=st.st_dev;s->ino=st.st_ino;s->generation++;
 *out=s->generation;return true;
}
static bool lt_policy_open(S path,Policy **out,S *err){
 Policy *s=lt_alloc(sizeof *s);*s=(Policy){0};((Block*)s-1)->h.drop=lt_policy_drop;
 I generation;if(!lt_policy_reload(s,path,&generation,err)){lt_release(s);return false;}
 *out=s;return true;
}
static I lt_policy_eval(Policy *s,I priority,I age,I tries){
 if(!s->evaluate)lt_panic("policy closed");return s->evaluate(priority,age,tries);
}
static I lt_policy_generation(Policy *s){return s->generation;}
