/* Bounded patch of a still-unpublished unnamed stage. Existing append position
 * is untouched. Any actual write failure poisons the stage; validation
 * failures do not. No sparse growth or changes to publication semantics. */
static bool lt_stage_write_at(LTStage *w,I offset,S data,I *out,S *err){
 if(w->fd<0)return lt_stage_error(err,"stage is closed");
 if(w->failed)return lt_stage_error(err,"stage has failed");
#ifdef LT_STAGE_SUPPORTED
 if(offset<0||data.n>1048576)return lt_stage_error(err,"invalid stage patch range");
 struct stat st;int rc;
 do{rc=fstat(w->fd,&st);}while(rc<0&&errno==EINTR);
 if(rc<0||!S_ISREG(st.st_mode)||st.st_size<0||(uintmax_t)st.st_size>INT64_MAX)
  return lt_stage_error(err,"stage patch stat failed");
 uint64_t size=(uint64_t)st.st_size,pos=(uint64_t)offset;
 if(pos>size||data.n>size-pos)return lt_stage_error(err,"invalid stage patch range");
 size_t done=0;
 while(done<data.n){
  off_t at=(off_t)(pos+done);
  /* Since pos+done <= the representable st_size, this cast is exact. */
  ssize_t n=pwrite(w->fd,data.p+done,data.n-done,at);
  if(n<0&&errno==EINTR)continue;
  if(n<=0){w->failed=true;return lt_stage_error(err,"stage patch write failed");}
  done+=(size_t)n;
 }
 *out=(I)done;return true;
#else
 (void)offset;(void)data;(void)out;return lt_stage_error(err,"unnamed output unavailable");
#endif
}
