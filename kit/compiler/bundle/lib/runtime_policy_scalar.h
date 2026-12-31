/* Stateless scalar-only native policy module runtime. No heap, strings or IO
 * operations can be reached except the same fatal arithmetic diagnostics. */
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
typedef int64_t I;
static void lt_panic(const char *s){fputs(s,stderr);fputc('\n',stderr);exit(1);}
#include "runtime_i64.h"
