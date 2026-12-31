static inline bool lt_parts_space(unsigned char c){return c==32||(c>=9&&c<=13);}
static GVec_str *lt_parts_whitespace_into(GVec_str *v,S s){
 size_t i=0;
 while(i<s.n&&lt_parts_space(s.p[i]))i++;
 if(i==s.n)return v;
 s=lt_parts_source(s);
 while(i<s.n){
  size_t a=i;
  do{i++;}while(i<s.n&&!lt_parts_space(s.p[i]));
  lt_parts_add(v,s,a,i);
  while(i<s.n&&lt_parts_space(s.p[i]))i++;
 }
 return v;
}
static GVec_str *lt_parts_whitespace(S s){return lt_parts_whitespace_into(lt_vec_new_str(),s);}
