"""Type check shared tasks and emit scoped groups for scalar or POD outputs."""

def validate_width_workers(em, payloads, Error, *, read=False):
    """Admit exact-width numeric POD only across newly enabled worker boundaries.
    Preserve existing non-width acceptance, ownership, and effect checks.
    """
    import fixed_widths as fw
    if not any(fw.has_width(t,em.records) for t in payloads):
        return
    memo={}
    def pod(t):
        if t in (*fw.WIDTHS,'i64','f32','f64','bool'):
            return True
        # Generated optional/frozen wrappers are not newly admitted POD.
        if t.startswith(('__g_presence_','__g_array_')):
            return False
        if t in em.enums:
            return t not in em.payload_enums
        if t not in memo:
            memo[t]=False
            memo[t]=(t in em.records and t not in em.native_records
                     and all(pod(x) for x in em.records[t].values()))
        return memo[t]
    if read or not all(pod(t) for t in payloads):
        raise Error('fixed-width named workers require numeric or plain non-reference POD payloads; read workers unchanged')


def shared(em,args,Error):
    if args[1][0]!='name':
        raise Error('parallel_try_map requires a named worker')
    source,src,pre=em.materialize(em.expr(args[0]))
    indexed=source=='i64'
    if not (indexed or source.startswith('vec<')):
        raise Error('parallel_try_map requires an i64 count or typed input vector')
    item='i64' if indexed else source[4:-1]
    cb=args[1][1]
    if cb not in em.function_bodies:raise Error('task callback must be a named function')
    params,rt=em.sig[cb]
    if len(params)!=2 or params[0]!=item or not rt.startswith('result<'):
        raise Error('shared task worker must have signature fn(item, context) -> result<value>')
    context=params[1]
    plain=getattr(em,'plain_owned_record',em.immutable_value)
    if not plain(context):raise Error('task context must be plain immutable data')
    if not plain(item):raise Error('task input must be plain immutable data')
    result=rt[7:-1]
    validate_width_workers(em,(item,context,result),Error)
    if not plain(result):raise Error('task output must be plain immutable data')
    output='vec<'+result+'>'
    em.typecheck(output,False);em.typecheck('result<i64>',False)
    # A shared context never grants additional effects. Only the existing
    # path-vector form has read access, including through named helpers.
    em.check_worker(cb,item=='str',True)
    values=[src]
    for arg,want in zip(args[2:],('i64','i64',output,context)):
        got,expr,steps=em.materialize(em.expr(arg))
        em.need(got,want);pre+=steps;values.append(expr)
    h=('__index_task_' if indexed else '__context_task_')+cb
    em.scoped[h]=(item,result,cb)
    if not hasattr(em,'shared_tasks'):em.shared_tasks={}
    em.shared_tasks[h]=(context,indexed)
    em.task_used=True
    return 'result<i64>',f'lt_scoped_{h}({",".join(values)})',pre


class TaskArgs:
    """C arguments shared by the scalar and text-result generators."""
    def __init__(self,element,types,shape):
        context,indexed=shape or (None,False)
        self.param='I extent' if indexed else f'GVec_{element} *in'
        self.n='((size_t)extent)' if indexed else 'in->n'
        self.guard='extent<0||extent>65536' if indexed else 'in->n>65536'
        self.alias='' if indexed else '||(void*)in==(void*)out'
        self.scalar_alias='' if indexed else '||((void*)in==(void*)out)'
        self.field='' if indexed else self.param+';'
        self.initial='' if indexed else 'in,'
        self.designated='' if indexed else '.in=in,'
        self.call='(I)i' if indexed else 'j->in->p[i]'
        self.extra=''
        if context:
            # A single by-value snapshot in the joining frame. Its immutable
            # leaves are stable until every started pthread has been joined.
            ty=types[context]
            self.extra=f',{ty} shared'
            self.field+=f'const {ty} *context;'
            self.initial+='&shared,'
            self.designated+='.context=&shared,'
            self.call+=',*j->context'


def generate(h,e,r,cb,types,shape=None):
    spec=TaskArgs(e,types,shape)
    return f'''typedef struct {{ {spec.field} {types[r]} *out; size_t begin,end; LTTaskScope *scope; }} LTScoped_{h};
static void *lt_scoped_worker_{h}(void *raw){{
 LTScoped_{h} *j=raw;lt_thread_init();lt_task_scope=j->scope;
 for(size_t i=j->begin;i<j->end&&!lt_task_cancelled();i++){{
  Result_{r} rv=f_{cb}({spec.call});
  if(!rv.ok)lt_task_stop(j->scope,rv.error);
  else if(!lt_task_cancelled())j->out[i]=rv.value;
  lt_arena_end(&lt_root);lt_thread_init();
 }}
 lt_task_scope=NULL;lt_arena_end(&lt_root);lt_memory_audit();return NULL;
}}
static Result_i64 lt_scoped_{h}({spec.param},I workers,I timeout,GVec_{r} *out{spec.extra}){{
 Result_i64 result={{0}};
 if(workers<1||workers>8||timeout<0||timeout>600000||{spec.guard}||out->n{spec.scalar_alias}){{
  result.error=lt_s("task arguments",14);return result;
 }}
 if(!{spec.n}){{result.ok=true;return result;}}
 LTTaskScope scope={{.stop=ATOMIC_VAR_INIT(false)}};
 if(pthread_mutex_init(&scope.lock,NULL)){{result.error=lt_s("task mutex",10);return result;}}
 if(timeout){{uint64_t now=lt_task_now();if(!now){{pthread_mutex_destroy(&scope.lock);result.error=lt_s("task clock",10);return result;}}scope.deadline=now+(uint64_t)timeout*1000000u;}}
 {types[r]} *values=lt_resize_in(out->owner,NULL,{spec.n},sizeof({types[r]}));
 size_t n=(size_t)workers;if(n>{spec.n})n={spec.n};
 pthread_t threads[8];LTScoped_{h} jobs[8];size_t off=0,started=0;
 for(size_t k=0;k<n;k++){{
  size_t count={spec.n}/n+(k<{spec.n}%n);
  jobs[k]=(LTScoped_{h}){{{spec.initial}values,off,off+count,&scope}};off+=count;
  if(pthread_create(&threads[k],NULL,lt_scoped_worker_{h},&jobs[k])){{lt_task_stop(&scope,lt_s("task creation",13));break;}}started++;
 }}
 for(size_t k=0;k<started;k++)if(pthread_join(threads[k],NULL))lt_panic("task join failed");
 if(atomic_load_explicit(&scope.stop,memory_order_acquire))result.error=lt_copy_in(lt_region,(S){{(const unsigned char*)scope.message,scope.n}});
 else{{
  /* All workers joined. The output was empty and is still unchanged.
     Reuse existing backing if it fits; otherwise adopt staging. Never
     free a caller stack-backed builder address. These results are POD. */
  if(out->c>={spec.n})memcpy(out->p,values,{spec.n}*sizeof({types[r]}));
  else{{if(!out->scratch)lt_release(out->p);out->p=values;out->c={spec.n};out->scratch=false;values=NULL;}}
  out->n={spec.n};result.ok=true;result.value=(I){spec.n};
 }}
 lt_release(values);pthread_mutex_destroy(&scope.lock);return result;
}}'''

def generate_owned(h,e,r,cb,types,records):
    """Collect immutable text values in ordered slots with explicit staging ownership.
    No Portal arena crosses a worker thread. Existing POD lowering remains unchanged.
    """
    def leaves(t,z):
        if t=='str':return [z]
        return [a for f,ft in records.get(t,{}).items() for a in leaves(ft,z+'.m_'+f)]
    ct=types[r];paths=leaves(r,'x')
    if not paths:raise ValueError('owned parallel result lacks text fields')
    clone=''.join(f'{a}=lt_owned_clone_{h}({a});' for a in paths)
    free=''.join(f'free((void*){a}.p);' for a in paths)
    promote=''.join(f'{{S old={a};{a}=lt_copy_in(out->owner,old);free((void*)old.p);}}' for a in paths)
    return f'''typedef struct {{GVec_{e} *in;GVec_{r} *out;size_t *next;}} LTOwnedJob_{h};
static S lt_owned_clone_{h}(S s){{
 if(!s.n)return (S){{0}};
 if(!s.p)lt_panic("invalid parallel text");
 unsigned char *p=malloc(s.n);if(!p)lt_panic("out of memory");
 memcpy(p,s.p,s.n);return (S){{p,s.n}};
}}
static void *lt_owned_worker_{h}(void *raw){{
 LTOwnedJob_{h} *j=raw;lt_thread_init();
 for(;;){{
  size_t i=__atomic_fetch_add(j->next,1,__ATOMIC_RELAXED);if(i>=j->in->n)break;
  {ct} x=f_{cb}(j->in->p[i]);{clone}j->out->p[i]=x;
  lt_arena_end(&lt_root);lt_thread_init();
 }}
 lt_arena_end(&lt_root);lt_memory_audit();return NULL;
}}
static GVec_{r} *lt_parallel_{h}(GVec_{e} *in,I workers){{
 if(workers<1||workers>8||in->n>65536)lt_panic("parallel owned arguments");
 GVec_{r} *out=lt_vec_new_{r}();if(!in->n)return out;
 out->p=lt_resize_in(out->owner,NULL,in->n,sizeof({ct}));out->n=out->c=in->n;
 for(size_t i=0;i<in->n;i++)out->p[i]=({ct}){{0}};
 size_t n=(size_t)workers;if(n>in->n)n=in->n;
 pthread_t threads[8];LTOwnedJob_{h} jobs[8];size_t next=0;
 for(size_t k=0;k<n;k++){{
  jobs[k]=(LTOwnedJob_{h}){{in,out,&next}};
  if(pthread_create(&threads[k],NULL,lt_owned_worker_{h},&jobs[k])){{
   for(size_t i=0;i<k;i++)if(pthread_join(threads[i],NULL))lt_panic("worker join failed");
   for(size_t i=0;i<in->n;i++){{{ct} x=out->p[i];{free}}}
   lt_panic("worker creation failed");
  }}
 }}
 for(size_t k=0;k<n;k++)if(pthread_join(threads[k],NULL))lt_panic("worker join failed");
 for(size_t i=0;i<in->n;i++){{{ct} x=out->p[i];{promote}out->p[i]=x;}}
 return out;
}}'''
