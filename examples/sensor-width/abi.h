#include <stdint.h>
struct Reading {uint16_t node;int16_t temp;uint8_t flags;uint32_t seq;uint64_t stamp;};
int transform(const struct Reading *in,uint8_t flags,struct Reading *out);
int record_size(uint8_t dummy,uint64_t *sz);
