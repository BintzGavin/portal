"""Scoped retained callbacks for trusted same-thread native registrations.
Format 5 only. No async or hostile native bridge lifetime guarantee.
"""
from portal_sync_callback import dispatch_signature
RUNTIME=r'''
#include <pthread.h>
typedef struct {PCNode *from,*to;bool active;} PRMemo;
typedef struct {PRMemo m[64];size_t n,bytes;} PRClone;
typedef struct {Region owned;I tag;PCNode *env;pthread_t owner;bool busy;} PRCtx;
static bool pr_clone(Region *r,PCNode *src,PRClone *c,PCNode **out){
 if(!src){*out=NULL;return true;}
 for(size_t i=0;i<c->n;i++)if(c->m[i].from==src){if(c->m[i].active)return false;*out=c->m[i].to;return true;}
 if(c->n>=64||src->n>src->cap||src->n>64)return false;
 PCNode *dst=pc_new_at(r,src->n);size_t pos=c->n++;c->m[pos]=(PRMemo){src,dst,true};dst->n=src->n;
 for(size_t i=0;i<src->n;i++){
  PCField f=src->fields[i];switch(f.kind){
   case PC_I:case PC_F:case PC_B:break;
   case PC_S:if(f.as.s.n>65536-c->bytes)return false;c->bytes+=f.as.s.n;f.as.s=lt_copy_in(r,f.as.s);break;
   case PC_E:if(!pr_clone(r,f.as.e,c,&f.as.e))return false;break;
   case PC_V:return false; /* frozen capture retention unsupported */
   default:return false;
  }dst->fields[i]=f;
 }
 c->m[pos].active=false;*out=dst;return true;
}
static void pr_release(PRCtx *ctx){if(!ctx)return;if(ctx->busy||!pthread_equal(ctx->owner,pthread_self()))lt_panic("retained callback release while active/wrong thread");Region *save=lt_region;ctx->owned.parent=save;lt_region=&ctx->owned;lt_arena_end(&ctx->owned);free(ctx);}
static PRCtx *pr_new(I tag,PCNode *env){PRCtx *ctx=calloc(1,sizeof(*ctx));if(!ctx)return NULL;ctx->owner=pthread_self();ctx->tag=tag;PRClone c={0};if(!pr_clone(&ctx->owned,env,&c,&ctx->env)){pr_release(ctx);return NULL;}return ctx;}
'''
def declarations(name,spec):
 tag,drop=spec['tag'],spec['drop']
 return f'''typedef struct {{struct {tag} *ptr;PRCtx *ctx;}} PO_{name};
_Static_assert(_Generic(&{drop},void (*)(struct {tag} *):1,default:0),"retained drop signature mismatch: {name}");
static void po_drop_{name}(void *p){{PO_{name} *h=p;if(h->ctx&&(h->ctx->busy||!pthread_equal(h->ctx->owner,pthread_self())))lt_panic("retained drop while active/wrong thread");if(h->ptr){{{drop}(h->ptr);h->ptr=NULL;}}pr_release(h->ctx);h->ctx=NULL;}}'''
def open_wrapper(k,n,resources,types,Error):
 _,sym,args,r=k[:4];out=r[7:-1];sig=dispatch_signature();spec=resources[out];tag,drop=spec['tag'],spec['drop'];ct=types[sig];dispatch='f_'+sig+'_call';tramp='lt_retained_callback_'+n
 if list(args)!=[sig]:raise Error('retained registration requires exact fn(i64)->i64 constructor')
 return f'''static I {dispatch}({ct},I);
static int64_t {tramp}(void *raw,int64_t x){{PRCtx *ctx=raw;if(!ctx||ctx->busy||!pthread_equal(ctx->owner,pthread_self()))lt_panic("retained callback invalid/reentrant/wrong thread");ctx->busy=true;Region *saved=lt_region;lt_region=&ctx->owned;Region call;lt_arena_begin(&call);I value={dispatch}(({ct}){{ctx->tag,ctx->env}},x);lt_arena_end(&call);lt_region=saved;ctx->busy=false;return value;}}
_Static_assert(_Generic(&{sym},int (*)(int64_t (*)(void *,int64_t),void *,struct {tag} **):1,default:0),"retained open signature mismatch: {sym}");
static bool lt_ffi_local_{n}({ct} callback,{types[out]} *out,S *err){{PRCtx *ctx=pr_new(callback.m___pc_tag,callback.m___pc_env);if(!ctx){{*err=lt_s("retained capture rejected",25);return false;}}struct {tag} *raw=NULL;int status={sym}({tramp},ctx,&raw);if(status||!raw){{if(raw){drop}(raw);pr_release(ctx);*err=lt_s("native open failed",18);return false;}}PO_{out} *h=lt_alloc(sizeof(*h));h->ptr=raw;h->ctx=ctx;((Block*)h-1)->h.drop=po_drop_{out};*out=h;return true;}}'''
def close_wrapper(k,n,resources,types,Error):
 _,sym,args,r=k[:4];t=args[0];tag=resources[t]['tag'];ct=types[t]
 if len(args)!=1 or r!='result<bool>':raise Error('retained close requires resource and result<bool>')
 return f'''_Static_assert(_Generic(&{sym},int (*)(struct {tag} *,bool *):1,default:0),"retained close signature mismatch: {sym}");
static bool lt_ffi_local_{n}({ct} h,bool *out,S *err){{if(!h||!h->ptr){{*err=lt_s("invalid registration",20);return false;}}if(!h->ctx){{*out=false;return true;}}if(h->ctx->busy||!pthread_equal(h->ctx->owner,pthread_self())){{*err=lt_s("registration busy",17);return false;}}bool v=false;if({sym}(h->ptr,&v)){{*err=lt_s("local C close failed",20);return false;}}if(v){{pr_release(h->ctx);h->ctx=NULL;}}*out=v;return true;}}'''
