/* Bounded owned byte snapshot of one opened regular directory entry. */
static bool lt_ns_read_entry_bounded(S parent,S name,I max,S*out,S*err){
 if(max<0||max>INT64_C(67108864))return lt_ns_fail(err,"input byte limit invalid");
 char leaf[256];if(!lt_ns_leaf(name,leaf))return lt_ns_fail(err,"invalid entry name");
 int dir=lt_ns_parent(parent);if(dir<0)return lt_ns_fail(err,"cannot open input parent");
 int fd=openat(dir,leaf,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
 int closed=close(dir);if(fd<0)return lt_ns_fail(err,"cannot open input entry");
 if(closed){close(fd);return lt_ns_fail(err,"input parent close failed");}
 struct stat st;const char*why=NULL;size_t limit=(size_t)max,n=0,c=0;StringChunk*chunk=NULL;
 if(fstat(fd,&st)!=0)why="cannot stat input entry";
 else if(!S_ISREG(st.st_mode)||st.st_size<0)why="input entry is not regular";
 else if((uintmax_t)st.st_size>(uintmax_t)limit)why="input byte limit exceeded";
 else{c=(size_t)st.st_size;if(c){chunk=malloc(sizeof(*chunk)+c);if(!chunk)lt_panic("out of memory");LT_BLOCK_ADD();}}
 while(!why){
  if(n==c){
   unsigned char next;ssize_t z;do{z=read(fd,&next,1);}while(z<0&&errno==EINTR);
   if(z<0){why="input read failed";break;}if(!z)break;
   if(n==limit){why="input byte limit exceeded";break;}
   size_t grown=c?(c>limit/2?limit:c*2):(limit<4096?limit:4096);
   if(chunk){StringChunk*p=realloc(chunk,sizeof(*chunk)+grown);if(!p)lt_panic("out of memory");chunk=p;}
   else{chunk=malloc(sizeof(*chunk)+grown);if(!chunk)lt_panic("out of memory");LT_BLOCK_ADD();}
   c=grown;chunk->bytes[n++]=next;
  }else{
   size_t amount=c-n;if(amount>1048576)amount=1048576;
   ssize_t z;do{z=read(fd,chunk->bytes+n,amount);}while(z<0&&errno==EINTR);
   if(z<0){why="input read failed";break;}if(!z)break;n+=(size_t)z;
  }
 }
 if(close(fd)!=0&&!why)why="input close failed";
 if(why){if(chunk){free(chunk);LT_BLOCK_DROP();}return lt_ns_fail(err,why);}
 if(!n){if(chunk){free(chunk);LT_BLOCK_DROP();}*out=lt_s("",0);return true;}
#if defined(__linux__) && defined(__x86_64__) && defined(UINTPTR_MAX) && !defined(PORTAL_COPY_VALUES)
 if(c!=n){StringChunk*small=realloc(chunk,sizeof(*chunk)+n);if(small)chunk=small;}
 *chunk=(StringChunk){.next=lt_region->strings,.used=n,.cap=n};lt_region->strings=chunk;*out=(S){chunk->bytes,n};return true;
#else
 *out=lt_copy_in(lt_region,(S){chunk->bytes,n});free(chunk);LT_BLOCK_DROP();return true;
#endif
}
