/* Scoped owned results. Only workers mutate their own output ranges.
 * Return values and the first error must outlive the worker root. */
typedef struct { LTTaskScope scope; S error; } LTTextGroup;
static S lt_task_duplicate(S s){
 if(!s.n)return (S){0};
 if(!s.p)lt_panic("invalid task text");
 unsigned char *p=malloc(s.n);if(!p)lt_panic("out of memory");
 memcpy(p,s.p,s.n);return (S){p,s.n};
}
static void lt_text_stop(LTTextGroup *g,S error){
 LTTaskScope *s=&g->scope;
 pthread_mutex_lock(&s->lock);
 if(!atomic_load_explicit(&s->stop,memory_order_relaxed)){
  g->error=lt_task_duplicate(error.n?error:lt_s("task failed",11));
  atomic_store_explicit(&s->stop,true,memory_order_release);
 }
 pthread_mutex_unlock(&s->lock);
}
static void lt_text_finish(LTTextGroup *g,Result_i64 *result){
 LTTaskScope *s=&g->scope;
 if(atomic_load_explicit(&s->stop,memory_order_acquire)){
  S error=g->error.n?g->error:lt_s(s->message,s->n);
  result->error=lt_copy_in(lt_region,error);
 }
 free((void*)g->error.p);
 pthread_mutex_destroy(&s->lock);
}
