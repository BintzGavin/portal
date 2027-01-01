#include "abi.h"
int transform(const struct Reading *in,uint8_t flags,struct Reading *out){*out=*in;out->flags^=flags;return 0;}
int record_size(uint8_t dummy,uint64_t *sz){*sz=sizeof(struct Reading);return 0;}
