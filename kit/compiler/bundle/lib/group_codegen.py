"""Stable dense grouping derived from the normal immutable array slot layout."""
def render(t,ct,r,width,length,write):
    return f"""
static inline bool fa_extra_{t}({ct} x,size_t budget,size_t *bytes){{
 size_t total=0;
 {''.join(length)}
 *bytes=total;return true;
}}
static {r} fa_group_dense_{t}(I count,GVec_i64 *keys,GVec_{t} *items){{
 {r} r={{0}};
 const size_t width={width};
 if(keys->n!=items->n){{r.error=lt_s("group length mismatch",21);return r;}}
 if(count<0||(uint64_t)count>FA_COUNT){{r.error=lt_s("group count",11);return r;}}
 const size_t n=(size_t)count;
 if(!n){{if(items->n)r.error=lt_s("group index",11);else r.ok=true;return r;}}
 typedef struct {{uint32_t slots,bytes,offset,cursor;}} Bin;
 Bin *bins=lt_alloc(n*sizeof(Bin));memset(bins,0,n*sizeof(Bin));
 size_t budget=FA_LIMIT,total=4+8*n;
 for(size_t i=0;i<items->n;i++){{
  I k=keys->p[i];
  if(k<0||(uint64_t)k>=n){{r.error=lt_s("group index",11);goto done;}}
  Bin *b=bins+k;
  size_t base=(b->slots?0:4)+width,extra;
  if(b->slots==FA_COUNT||base>budget-total||
     !fa_extra_{t}(items->p[i],budget-total-base,&extra)){{
   r.error=lt_s("array limit exceeded",20);goto done;
  }}
  b->slots++;b->bytes+=(uint32_t)(base+extra);total+=base+extra;
 }}
 unsigned char *flat=lt_frozen_space(total);
 uint32_t rows=(uint32_t)n,off=4+8*rows;memcpy(flat,&rows,4);
 for(size_t k=0;k<n;k++){{
  Bin *b=bins+k;b->offset=off;
  memcpy(flat+4+8*k,&off,4);memcpy(flat+8+8*k,&b->bytes,4);
  if(b->slots)memcpy(flat+off,&b->slots,4);
  b->cursor=(uint32_t)(4+width*b->slots);b->slots=0;off+=b->bytes;
 }}
 for(size_t i=0;i<items->n;i++){{
  Bin *b=bins+keys->p[i];unsigned char *p=flat+b->offset,*h=p+4+width*b->slots++;
  size_t at=b->cursor;const {ct} x=items->p[i];
  {''.join(write)}
  b->cursor=(uint32_t)at;
 }}
 r.value.m___g_storage=(S){{flat,total}};r.ok=true;
done:
 lt_release(bins);return r;
}}
"""
