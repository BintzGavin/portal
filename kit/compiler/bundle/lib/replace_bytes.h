static bool lt_parts_try_replace(S s,S old,S replacement,S *out,S *error){
 if(!old.n){*error=lt_s("empty search",12);return false;}
 LtBytePattern pat=lt_parts_pattern(old,s.n);
 size_t first=lt_parts_next(s,0,pat);
 if(first==s.n){
  lt_release(pat.prefix);
  *out=lt_value_in(lt_region,s);return true;
 }
 size_t total=s.n;
 if(old.n!=replacement.n){
  for(size_t i=first;i!=s.n;i=lt_parts_next(s,i+old.n,pat)){
   total-=old.n;
   if(total>SIZE_MAX-sizeof(Block)||replacement.n>SIZE_MAX-sizeof(Block)-total){
    lt_release(pat.prefix);
    *error=lt_s("replacement overflow",20);return false;
   }
   total+=replacement.n;
  }
 }
 if(!total){lt_release(pat.prefix);*out=lt_s("",0);return true;}
 unsigned char *p=lt_immutable_space(total),*dest=p;
 size_t start=0;
 for(size_t i=first;i!=s.n;i=lt_parts_next(s,start,pat)){
  if(i>start){memcpy(dest,s.p+start,i-start);dest+=i-start;}
  if(replacement.n){memcpy(dest,replacement.p,replacement.n);dest+=replacement.n;}
  start=i+old.n;
 }
 if(start<s.n)memcpy(dest,s.p+start,s.n-start);
 lt_release(pat.prefix);
 *out=(S){p,total};return true;
}
static S lt_parts_replace(S s,S needle,S replacement){
 S out,error;
 if(!lt_parts_try_replace(s,needle,replacement,&out,&error))lt_fail(error);
 return out;
}
