/* Read one exact environment name from the trusted process environment.
 * Return a region-owned copy, never a borrowed getenv pointer. */
static bool lt_env_get(S name,S *out,S *error){
 if(!name.n||name.n>1048576||memchr(name.p,0,name.n)||memchr(name.p,'=',name.n)){
  *error=lt_s("invalid environment name",24);return false;
 }
 char *key=lt_alloc(name.n+1);memcpy(key,name.p,name.n);key[name.n]=0;
 const char *raw=getenv(key);lt_release(key);
 if(!raw){*error=lt_s("environment variable missing",28);return false;}
 size_t n=strlen(raw);
 if(n>1048576){*error=lt_s("environment value too large",27);return false;}
 *out=lt_copy_in(lt_region,lt_s(raw,n));return true;
}
