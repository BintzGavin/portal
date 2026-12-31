/* Synchronous cooperative structured task group. All successfully started
 * pthreads are joined before returning, including error/deadline paths. */
#include <stdatomic.h>
#include <time.h>
typedef struct {atomic_bool stop;pthread_mutex_t lock;uint64_t deadline;char message[256];size_t n;} LTTaskScope;
static _Thread_local LTTaskScope *lt_task_scope;
static uint64_t lt_task_now(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;return (uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec;}
static void lt_task_stop(LTTaskScope *g,S error){
 pthread_mutex_lock(&g->lock);
 if(!atomic_load_explicit(&g->stop,memory_order_relaxed)){
  g->n=error.n<sizeof(g->message)?error.n:sizeof(g->message)-1;
  if(g->n)memcpy(g->message,error.p,g->n);else{memcpy(g->message,"task failed",11);g->n=11;}
  atomic_store_explicit(&g->stop,true,memory_order_release);
 }
 pthread_mutex_unlock(&g->lock);
}
static bool lt_task_cancelled(void){
 LTTaskScope *g=lt_task_scope;if(!g)return false;
 if(atomic_load_explicit(&g->stop,memory_order_acquire))return true;
 if(g->deadline&&lt_task_now()>=g->deadline){lt_task_stop(g,lt_s("task deadline",13));return true;}
 return false;
}
