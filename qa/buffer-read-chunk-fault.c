typedef struct { int consumed; } FaultCookie;
static ssize_t prefix_then_error(void *cookie,char *dst,size_t n){
 FaultCookie *c=cookie;if(c->consumed>=2){errno=EIO;return -1;}
 size_t z=n<2-(size_t)c->consumed?n:2-(size_t)c->consumed;
 memset(dst,'x',z);c->consumed+=(int)z;return (ssize_t)z;
}
int main(void){
 lt_thread_init();
 FaultCookie state={0};
 FILE *f=fopencookie(&state,"r",(cookie_io_functions_t){.read=prefix_then_error});
 if(!f)return 1;
 if(setvbuf(f,NULL,_IONBF,0))return 2;
 Reader r={.f=f};LB *b=lt_buffer_new();lt_buffer_append(b,lt_s("sentinel",8));
 I n=123;S err={0};
 if(lt_buffer_read_chunk(b,&r,4,&n,&err))return 3;
 if(state.consumed<=0||!ferror(f)||n!=123||b->n!=8||memcmp(b->p,"sentinel",8))return 4;
 fclose(f);lt_arena_end(&lt_root);lt_memory_audit();puts("partial source consumed; destination unchanged");return 0;
}
