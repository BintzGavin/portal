/* Unicode 15.1.0. Only scalar values validated below enter the tables. */
#define UC_LEN(a) (sizeof(a)/sizeof((a)[0]))
#define UC_FAIL(s) do{*err=lt_s(s,sizeof(s)-1);return false;}while(0)
typedef struct { uint32_t lo,hi; uint8_t tag; } UcRange;
#define UC_RANGE_FN(p) static unsigned uc_##p(uint32_t c){ \
    size_t l=0,h=UC_LEN(uc_##p##_range); \
    while(l<h){size_t m=l+(h-l)/2; UcRange r=uc_##p##_range[m]; \
        if(c<r.lo)h=m;else if(c>=r.hi)l=m+1;else return r.tag;} return 0; }
#define UC_PAGE_FN(p) static unsigned uc_##p(uint32_t c){ \
    return uc_##p##_pool[128u*uc_##p##_page[c>>7]+(c&127u)]; }
static bool uc_read(S s,size_t *at,uint32_t *cp){
    const unsigned char *p=s.p+*at;
    if(p[0]<128){*cp=p[0];(*at)++;return true;}
    size_t k=p[0]<224?2:p[0]<240?3:4;
    if(k>s.n-*at || !lt_valid_utf8((S){p,k}))return false;
    uint32_t c=p[0]&(127u>>k);
    for(size_t j=1;j<k;j++)c=(c<<6)|(p[j]&63);
    *at+=k;*cp=c;return true;
}
