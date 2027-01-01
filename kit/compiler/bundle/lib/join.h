static S lt_parts_join(const S *p,size_t n,S sep){
 size_t total=0;
 for(size_t i=0;i<n;i++){
  if(i){
   if(sep.n>SIZE_MAX-total)lt_panic("join overflow");
   total+=sep.n;
  }
  if(p[i].n>SIZE_MAX-total)lt_panic("join overflow");
  total+=p[i].n;
 }
 if(!total)return lt_s("",0);
 char *out=(char *)lt_immutable_space(total),*dst=out;
 for(size_t i=0;i<n;i++){
  if(i&&sep.n){memcpy(dst,sep.p,sep.n);dst+=sep.n;}
  if(p[i].n){memcpy(dst,p[i].p,p[i].n);dst+=p[i].n;}
 }
 return lt_s(out,total);
}
