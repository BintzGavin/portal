"""Scoped task lowering for plain immutable data with owned byte strings."""
from pathlib import Path
from reuse_codegen import leaves


def header(coded=False):
    return Path(__file__).with_name('fault_tasks.h' if coded else 'task_text.h').read_text()


def generate(h,e,r,cb,types,records,reuse,coded=False,shape=None,short_span_reuse=False):
    from task_codegen import TaskArgs
    spec=TaskArgs(e,types,shape)
    paths=leaves(records,r)
    fault_arg=',rv.code' if coded else ''
    failed='result.code' if coded else 'result.error.n'
    if not paths and not coded:
        raise ValueError('scoped text payload lacks text leaves')
    ct=types[r]
    store=''.join(f'{p}=lt_copy_in(&j->saved,{p});' for p in paths)
    detach='for(StringChunk *c=j->saved.strings;c;c=c->next){LT_BLOCK_DROP();}'
    # Reusable slots require individual ownership. Use their normal insertion
    # path. Ordinary output can adopt entire immutable string slabs on join.
    adopt='!out->reuse' if r in reuse else 'true'
    publish=f'''if(transfer){{
   if(out->c<{spec.n}){{
    out->p=lt_builder_grow(out->owner,out->p,0,{spec.n},sizeof({ct}),&out->scratch);
    out->c={spec.n};
   }}
   memcpy(out->p,values,{spec.n}*sizeof({ct}));out->n={spec.n};
  }}else for(size_t i=0;i<{spec.n};i++)lt_vec_push_{r}(out,values[i]);'''
    cleanup='''for(size_t k=0;k<started;k++){
  StringChunk *c=jobs[k].saved.strings;
  while(c){
   StringChunk *next=c->next;
   if(transfer){c->next=out->owner->strings;out->owner->strings=c;LT_BLOCK_ADD();}
   else free(c);
   c=next;
  }
 }'''
    if short_span_reuse:
        cleanup=cleanup.replace('c->next=out->owner->strings;out->owner->strings=c;','lt_string_link(out->owner,c);')
    return f'''typedef struct {{
 {spec.field}{ct} *values;size_t first,last;LTTextGroup *group;Region saved;
}} LTTextJob_{h};
static void *lt_text_worker_{h}(void *raw){{
 LTTextJob_{h} *j=raw;lt_thread_init();lt_task_scope=&j->group->scope;
 for(size_t i=j->first;i<j->last&&!lt_task_cancelled();i++){{
  Result_{r} rv=f_{cb}({spec.call});
  if(!rv.ok)lt_text_stop(j->group,rv.error{fault_arg});
  else if(!lt_task_cancelled()){{
   {ct} x=rv.value;{store}j->values[i]=x;
  }}
  lt_arena_end(&lt_root);lt_thread_init();
 }}
 lt_task_scope=NULL;lt_arena_end(&lt_root);
 {detach}
 lt_memory_audit();return NULL;
}}
static Result_i64 lt_scoped_{h}({spec.param},I workers,I timeout,GVec_{r} *out{spec.extra}){{
 Result_i64 result={{0}};
 if(workers<1||workers>8||timeout<0||timeout>600000||{spec.guard}||out->n{spec.alias}){{
  result.error=lt_s("task arguments",14);return result;
 }}
 if(!{spec.n}){{result.ok=true;return result;}}
 LTTextGroup group={{0}};atomic_init(&group.scope.stop,false);
 if(pthread_mutex_init(&group.scope.lock,NULL)){{result.error=lt_s("task mutex",10);return result;}}
 if(timeout){{
  uint64_t now=lt_task_now();
  if(!now){{pthread_mutex_destroy(&group.scope.lock);result.error=lt_s("task clock",10);return result;}}
  group.scope.deadline=now+(uint64_t)timeout*1000000u;
 }}
 {ct} *values=lt_resize_in(lt_region,NULL,{spec.n},sizeof({ct}));
 size_t n=(size_t)workers;if(n>{spec.n})n={spec.n};
 pthread_t threads[8];LTTextJob_{h} jobs[8];size_t off=0,started=0;
 for(size_t k=0;k<n;k++){{
  size_t count={spec.n}/n+(k<{spec.n}%n);
  jobs[k]=(LTTextJob_{h}){{{spec.designated}.values=values,.first=off,.last=off+count,.group=&group}};
  off+=count;
  if(pthread_create(&threads[k],NULL,lt_text_worker_{h},&jobs[k])){{
   lt_task_stop(&group.scope,lt_s("task creation",13));break;
  }}
  ++started;
 }}
 for(size_t k=0;k<started;k++)if(pthread_join(threads[k],NULL))lt_panic("task join failed");
 lt_text_finish(&group,&result);
 bool transfer=!{failed}&&({adopt});
 /* The caller may keep creating short batches in one long-lived arena.
  * Do not turn every small result into a retained page per worker. */
 if(transfer){{
  size_t used=0,slack=0;
  for(size_t k=0;k<started;k++)for(StringChunk *c=jobs[k].saved.strings;c;c=c->next){{
   used+=c->used;slack+=c->cap-c->used;
  }}
  if(used<slack)transfer=false;
 }}
 if(!{failed}){{
  {publish}
  result.ok=true;result.value=(I){spec.n};
 }}
 {cleanup}
 lt_release(values);return result;
}}'''
