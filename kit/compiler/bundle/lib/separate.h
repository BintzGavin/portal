static GVec_str *lt_parts_exact_into(GVec_str *v,S s,S sep){
 if(!sep.n)lt_panic("empty separator");
 s=lt_parts_source(s);
 LtBytePattern pattern=lt_parts_pattern(sep,s.n);
 size_t start=0,b;
 while((b=lt_parts_next(s,start,pattern))!=s.n){
  lt_parts_add(v,s,start,b);
  start=b+sep.n;
 }
 lt_release(pattern.prefix);
 lt_parts_add(v,s,start,s.n);
 return v;
}
static GVec_str *lt_parts_exact(S s,S sep){return lt_parts_exact_into(lt_vec_new_str(),s,sep);}
