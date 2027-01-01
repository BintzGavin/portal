/* Kernel-provided cryptographic random bytes. No fallback or seed API.
   The caller never sees a partial result. */
#include <sys/random.h>
static bool lt_random_bytes(I count,S *out,S *error){
 if(count<0||count>1048576){*error=lt_s("invalid entropy count",21);return false;}
 if(!count){*out=lt_s("",0);return true;}
 size_t n=(size_t)count,at=0;
 unsigned char *p=lt_alloc(n);
 while(at<n){
  ssize_t got=getrandom(p+at,n-at,GRND_NONBLOCK);
  if(got<0&&errno==EINTR)continue;
  if(got<=0||(size_t)got>n-at){lt_release(p);*error=lt_s("entropy unavailable",19);return false;}
  at+=(size_t)got;
 }
 *out=(S){p,n};return true;
}
