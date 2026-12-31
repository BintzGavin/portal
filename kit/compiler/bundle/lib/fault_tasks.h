/* Coded groups transfer the winning code and the full message together.
   Keep empty and embedded-NUL messages intact. Task-internal failures
   continue to use the original scope and map to Other. */
typedef struct { LTTaskScope scope; S error; I code; } LTTextGroup;
static void lt_text_stop(LTTextGroup *g,S error,I code){
 LTTaskScope *s=&g->scope;
 pthread_mutex_lock(&s->lock);
 if(!atomic_load_explicit(&s->stop,memory_order_relaxed)){
  if(error.n){
   unsigned char *copy=malloc(error.n);
   if(!copy)lt_panic("out of memory");
   memcpy(copy,error.p,error.n);g->error=(S){copy,error.n};
  }
  g->code=code?code:-1;
  atomic_store_explicit(&s->stop,true,memory_order_release);
 }
 pthread_mutex_unlock(&s->lock);
}
static void lt_text_finish(LTTextGroup *g,Result_i64 *result){
 LTTaskScope *s=&g->scope;
 if(atomic_load_explicit(&s->stop,memory_order_acquire)){
  result->code=g->code?g->code:-1;
  S msg=g->code?g->error:lt_s(s->message,s->n);
  result->error=msg.n?lt_copy_in(lt_region,msg):lt_s("",0);
 }
 free((void*)g->error.p);
 pthread_mutex_destroy(&s->lock);
}
