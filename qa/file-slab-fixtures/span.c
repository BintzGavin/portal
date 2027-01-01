#include "span.h"
int span_sum(const unsigned char *p,size_t n,int64_t *out){
 if(!p||n>1000000000)return 1;
 *out=0;for(size_t i=0;i<n;i++)*out+=(int64_t)p[i];return 0;
}
