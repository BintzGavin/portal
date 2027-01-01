#ifndef PORTAL_HTTPS_H
#define PORTAL_HTTPS_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
struct HttpsReply { int64_t status, transport_code, header_bytes, body_bytes; bool output_limited; };
int https_request(const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,int64_t,int64_t,unsigned char *,size_t,size_t *,struct HttpsReply *);
#endif
