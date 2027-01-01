#ifndef PORTAL_TCP_H
#define PORTAL_TCP_H
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
struct portal_tcp;
int tcp_connect(const unsigned char *, size_t, int64_t, int64_t, struct portal_tcp **);
int tcp_listen(const unsigned char *, size_t, int64_t, int64_t, struct portal_tcp **);
int tcp_port(struct portal_tcp *, int64_t *);
int tcp_accept(struct portal_tcp *, int64_t, bool *);
int tcp_read(struct portal_tcp *, int64_t, int64_t, unsigned char *, size_t, size_t *);
int tcp_write(struct portal_tcp *, const unsigned char *, size_t, int64_t, int64_t *);
int tcp_shutdown_write(struct portal_tcp *, bool *);
int tcp_close_peer(struct portal_tcp *, bool *);
int tcp_close(struct portal_tcp *, bool *);
int tcp_last_errno(struct portal_tcp *, int64_t *);
void tcp_drop(struct portal_tcp *);
#endif
