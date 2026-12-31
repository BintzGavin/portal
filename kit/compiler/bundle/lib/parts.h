/* These builders always construct a new, ordinary GVec_str in lt_region. */
static inline S lt_parts_source(S s){
#ifdef LT_PARTS_COPY
 return s;
#else
 return lt_value_in(lt_region,s);
#endif
}
static inline void lt_parts_add(GVec_str *v,S s,size_t a,size_t b){
 S part=a==b?lt_s("",0):(S){s.p+a,b-a};
#ifdef LT_PARTS_COPY
 lt_vec_push_str(v,part);
#else
 /* The backing string is immutable and already lives at least as long as v.
    Use normal region storage so subsequent vector mutation and return work. */
 if(v->n==v->c){
  v->c=lt_grow(v->c);
  v->p=lt_builder_grow(v->owner,v->p,v->n,v->c,sizeof(S),&v->scratch);
 }
 v->p[v->n++]=part;
#endif
}
