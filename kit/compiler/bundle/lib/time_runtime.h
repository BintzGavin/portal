/* POSIX clock boundary. No mutable runtime state or clock domain conversion. */
#include <time.h>
static bool lt_clock_error(S *err,const char *why){
 *err=lt_s(why,strlen(why));return false;
}
static bool lt_clock_ns(clockid_t id,I *out,S *err){
 struct timespec t;
 if(clock_gettime(id,&t))return lt_clock_error(err,"clock read failed");
 const I unit=1000000000;
 if(t.tv_nsec<0||t.tv_nsec>=unit||t.tv_sec<INT64_MIN/unit-1||
    t.tv_sec>INT64_MAX/unit||
    (t.tv_sec==INT64_MAX/unit&&t.tv_nsec>INT64_MAX%unit)||
    (t.tv_sec==INT64_MIN/unit-1&&t.tv_nsec<unit+INT64_MIN%unit))
  return lt_clock_error(err,"clock outside signed nanosecond range");
 I seconds=(I)t.tv_sec;
 /* At the negative endpoint seconds*unit alone is unrepresentable. */
 *out=seconds<0?(seconds+1)*unit+(t.tv_nsec-unit):seconds*unit+t.tv_nsec;
 return true;
}
static bool lt___g_time_wall(I *out,S *err){
 return lt_clock_ns(CLOCK_REALTIME,out,err);
}
static bool lt___g_time_tick(I *out,S *err){
 if(!lt_clock_ns(CLOCK_MONOTONIC,out,err))return false;
 return *out>=0||lt_clock_error(err,"negative monotonic time");
}
static bool lt___g_time_wait(I target,I *out,S *err){
 if(target<0)return lt_clock_error(err,"negative deadline");
 I sec=target/1000000000;
 if((I)(time_t)sec!=sec)return lt_clock_error(err,"deadline out of range");
#if defined(__linux__) && !defined(LT_TIME_RELATIVE)
 const struct timespec end={(time_t)sec,(long)(target%1000000000)};
 int status;
 do status=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&end,NULL);while(status==EINTR);
 if(status)return lt_clock_error(err,"deadline wait failed");
#else
 /* Recompute from the original target after interruptions or early wakeup. */
 for(;;){
  I now;if(!lt___g_time_tick(&now,err))return false;
  if(now>=target)break;
  I left=target-now;
  struct timespec delta={(time_t)(left/1000000000),(long)(left%1000000000)};
  if(nanosleep(&delta,NULL)&&errno!=EINTR)return lt_clock_error(err,"deadline wait failed");
 }
#endif
 *out=0;return true;
}
