#define _GNU_SOURCE
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

/* Fault injection closes the actual descriptor, then reports a close error.
   This exercises runtime close-error cleanup without leaking the stream. */
static int fail_close;
static int controlled_fclose(FILE *f) {
  int result=fclose(f);
  if(fail_close){fail_close=0;errno=EIO;return EOF;}
  return result;
}
#define fclose controlled_fclose
#define LT_TRACK 1
#include "runtime_base.h"
#undef fclose
#include "value_storage.h"
#ifndef EXPECT_SHARED_READ
#define EXPECT_SHARED_READ 0
#endif
static S path(const char *p){return lt_s(p,strlen(p));}

static S read_ok(const char *p){
  S s={0},err={0};assert(lt_try_read_file(path(p),&s,&err));
  assert(s.p);return s;
}
static void expect_failure(S p,const char *why,int inject){
  size_t before=lt_blocks;StringChunk *strings=lt_region->strings;Block *head=lt_region->head;
  S out=lt_s("sentinel",8),err={0};fail_close=inject;
  assert(!lt_try_read_file(p,&out,&err));
  assert(lt_eq(out,lt_s("sentinel",8)));
  assert(lt_eq(err,path(why)));
  assert(lt_blocks==before&&lt_region->strings==strings&&lt_region->head==head);
}
static void compare_regular(const char *p){
  struct stat st;assert(!stat(p,&st));size_t n=(size_t)st.st_size;
  FILE *f=fopen(p,"rb");assert(f);
  unsigned char *want=malloc(n?n:1);assert(want);
  assert(fread(want,1,n,f)==n&&!fclose(f));
  Region child;lt_arena_begin(&child);
  S s=read_ok(p);assert(s.n==n&&!memcmp(s.p,want,n));
  lt_arena_end(&child);free(want);
}
int main(int argc,char **argv){
  assert(argc>=6);
  lt_thread_init();
  const char *large=argv[1],*empty=argv[2],*missing=argv[3],*directory=argv[4],*shorten=argv[5];
  for(int i=6;i<argc;i++)compare_regular(argv[i]);
  S zero=read_ok(empty);assert(!zero.n&&zero.p);
  S exact=read_ok(large);assert(exact.n>=1024);
  unsigned char *oracle=malloc(exact.n);assert(oracle);memcpy(oracle,exact.p,exact.n);
  S reused=lt_value_in(&lt_root,exact);
  assert(lt_eq(exact,reused));
  assert((exact.p==reused.p)==EXPECT_SHARED_READ);
  Region inner;lt_arena_begin(&inner);
  S s=read_ok(large),alias=s;
  StringChunk *source=inner.strings;
  if(EXPECT_SHARED_READ){assert(source&&source->bytes==s.p&&source->cap==s.n&&source->used==s.n);}
  S outer=lt_value_in(&lt_root,s);
  assert((s.p==outer.p)==EXPECT_SHARED_READ);
  assert(!memcmp(alias.p,oracle,alias.n));
  if(EXPECT_SHARED_READ){assert(inner.strings!=source&&lt_root.strings==source);}
  lt_arena_end(&inner);
  assert(!memcmp(outer.p,oracle,outer.n));
  (void)lt_copy_in(&lt_root,lt_s("unrelated",9));
  assert(!memcmp(outer.p,oracle,outer.n));
  Region child;lt_arena_begin(&child);
  S whole=read_ok(large),part=lt_slice(whole,1,(I)whole.n-1);
  S moved=lt_value_in(&lt_root,part);
  assert(moved.p!=part.p);assert(moved.n==whole.n-2);
  lt_arena_end(&child);assert(!memcmp(moved.p,oracle+1,moved.n));

  expect_failure(path(missing),"cannot open input",0);
  expect_failure(lt_s("a\0b",3),"NUL in path",0);
  expect_failure(path(directory),"read failed",0);
  expect_failure(path(large),"close failed",1);
  expect_failure(path(empty),"close failed",1);

  S before=read_ok(shorten);assert(before.n==65537);
  unsigned char first=before.p[0],last=before.p[before.n-1];
  assert(!truncate(shorten,1));
  S now=read_ok(shorten);assert(now.n==1&&now.p[0]==first);
  assert(before.n==65537&&before.p[0]==first&&before.p[before.n-1]==last);
  free(oracle);
  lt_arena_end(&lt_root);
  assert(lt_blocks==0&&lt_readers==0);
  printf("native storage ownership, alias/slice, 16 byte boundaries, errors, close injection, shortened snapshot, cleanup PASS (sharing=%d)\n",EXPECT_SHARED_READ);
  return 0;
}
