typedef struct {uint32_t cp;uint16_t offset;uint8_t len,compat;} UcMapping;
typedef struct {uint32_t a,b,cp;} UcPair;
typedef struct {uint32_t *v;size_t n,cap;} UcText;
static void uc_add(UcText *t,uint32_t c){
    if(t->n==t->cap){
        if(t->cap>SIZE_MAX/2)lt_panic("Unicode input too long");
        t->cap=t->cap?2*t->cap:32;
        t->v=lt_resize(t->v,t->cap,sizeof(uint32_t));
    }
    t->v[t->n++]=c;
}
static const UcMapping *uc_lookup(uint32_t c,const UcMapping *map,size_t h){
    size_t l=0;
    while(l<h){
        size_t m=l+(h-l)/2;
        if(c<map[m].cp)h=m;
        else if(c>map[m].cp)l=m+1;
        else return map+m;
    }
    return NULL;
}
static S uc_emit(UcText t){
    size_t n=0;
    for(size_t i=0;i<t.n;i++){
        uint32_t c=t.v[i];
        size_t k=c<128?1:c<2048?2:c<65536?3:4;
        if(n>SIZE_MAX-k || n>(uint64_t)INT64_MAX-k)lt_panic("Unicode result too long");
        n+=k;
    }
    unsigned char *p=lt_alloc(n);
    size_t j=0;
    for(size_t i=0;i<t.n;i++){
        uint32_t c=t.v[i];
        if(c<128){p[j++]=c;continue;}
        if(c<2048)p[j++]=192|(c>>6);
        else{
            if(c<65536)p[j++]=224|(c>>12);
            else{p[j++]=240|(c>>18);p[j++]=128|((c>>12)&63);}
            p[j++]=128|((c>>6)&63);
        }
        p[j++]=128|(c&63);
    }
    lt_release(t.v);
    return (S){p,n};
}
