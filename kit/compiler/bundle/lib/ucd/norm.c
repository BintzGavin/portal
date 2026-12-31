/* UAX #15. Recursive expansion depth depends only on the pinned data. */
static void uc_expand(UcText *t,uint32_t c,bool compatibility){
    if(c<160){uc_add(t,c);return;}
    if(c>=0xac00 && c<0xac00+11172){
        uint32_t i=c-0xac00;
        uc_add(t,0x1100+i/588);uc_add(t,0x1161+(i%588)/28);
        if(i%28)uc_add(t,0x11a7+i%28);
        return;
    }
    const UcMapping *m=uc_lookup(c,uc_decomp,UC_LEN(uc_decomp));
    if(!m || (m->compat&&!compatibility)){uc_add(t,c);return;}
    for(unsigned i=0;i<m->len;i++)uc_expand(t,uc_decomp_data[m->offset+i],compatibility);
}
/* Stable by combining class. Bound insertion work on long nonstarter runs. */
static void uc_sort(uint32_t *p,size_t n){
    if(n<=16){
        for(size_t i=1;i<n;i++){
            uint32_t c=p[i];unsigned cc=uc_ccc(c);size_t j=i;
            while(j && uc_ccc(p[j-1])>cc){p[j]=p[j-1];j--;}
            p[j]=c;
        }
        return;
    }
    size_t bins[256]={0},base=0;
    for(size_t i=0;i<n;i++)bins[uc_ccc(p[i])]++;
    for(unsigned i=0;i<256;i++){size_t count=bins[i];bins[i]=base;base+=count;}
    uint32_t *tmp=lt_resize(NULL,n,sizeof(uint32_t));
    for(size_t i=0;i<n;i++)tmp[bins[uc_ccc(p[i])]++]=p[i];
    memcpy(p,tmp,n*sizeof(uint32_t));lt_release(tmp);
}
static void uc_order(UcText *t){
    size_t start=0;unsigned prev=0;bool unordered=false;
    for(size_t i=0;i<t->n;i++){
        unsigned cc=uc_ccc(t->v[i]);
        if(!cc){
            if(unordered)uc_sort(t->v+start,i-start);
            start=i+1;unordered=false;
        }else if(cc<prev)unordered=true;
        prev=cc;
    }
    if(unordered)uc_sort(t->v+start,t->n-start);
}
static uint32_t uc_pair(uint32_t a,uint32_t b){
    if(a>=0x1100 && a<0x1100+19 && b>=0x1161 && b<0x1161+21)
        return 0xac00+((a-0x1100)*21+(b-0x1161))*28;
    if(a>=0xac00 && a<0xac00+11172 && (a-0xac00)%28==0 && b>0x11a7 && b<0x11a7+28)
        return a+b-0x11a7;
    size_t l=0,h=UC_LEN(uc_compose);
    while(l<h){
        size_t m=l+(h-l)/2;UcPair p=uc_compose[m];
        if(a<p.a || (a==p.a && b<p.b))h=m;
        else if(a==p.a && b==p.b)return p.cp;
        else l=m+1;
    }
    return 0;
}
static void uc_combine(UcText *t){
    size_t start=SIZE_MAX,j=0;unsigned prev=0;
    for(size_t i=0;i<t->n;i++){
        uint32_t c=t->v[i];unsigned cc=uc_ccc(c);
        if(start!=SIZE_MAX && (!prev || prev<cc)){
            uint32_t joined=uc_pair(t->v[start],c);
            if(joined){t->v[start]=joined;continue;}
        }
        if(!cc)start=j;
        prev=cc;t->v[j++]=c;
    }
    t->n=j;
}
static bool uc_normalize(S s,S *out,S *err,bool compatibility,bool compose){
    UcText t={0};size_t i=0;
    while(i<s.n){
        uint32_t c;
        if(!uc_read(s,&i,&c)){lt_release(t.v);UC_FAIL("invalid UTF-8");}
        uc_expand(&t,c,compatibility);
    }
    uc_order(&t);
    if(compose)uc_combine(&t);
    *out=uc_emit(t);return true;
}
