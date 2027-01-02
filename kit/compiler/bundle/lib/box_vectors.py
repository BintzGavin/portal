"""Owning mutable vectors of immutable box-backed nominal values."""
def lower(em,op,args,t,v,e,pre,TYPES,Error):
    plan=em.box_plan
    f=lambda op:plan.vector_func(t,op)
    if op=='length':return 'i64',f('length')+'('+v+')',pre
    at,ac,ap=em.materialize(em.expr(args[1]));pre+=ap
    if op=='same_vec':
        em.need(at,t);return 'bool',f'({v}=={ac})',pre
    if op=='push':
        em.need(at,e);return 'void',f('push')+f'({v},{ac})',pre
    em.need(at,'i64')
    if op=='get':return e,f('get')+f'({v},{ac})',pre
    if op=='try_get':
        rt='result<'+e+'>';em.typecheck(rt,False);r=em.fresh()
        pre += [f'{TYPES[rt]} {r}={{0}};',
                f'if({ac}>=0&&(uint64_t){ac}<{v}->n){{{r}.ok=true;{r}.value={f("get")}({v},{ac});}}else{{{r}.error=lt_s("vector index",12);}}']
        return rt,r,pre
    if op!='set':raise Error('unsupported owned box vector operation '+op)
    bt,bc,bp=em.materialize(em.expr(args[2]));em.need(bt,e);pre+=bp
    return 'void',f('set')+f'({v},{ac},{bc})',pre

RUNTIME=r'''
/* Only dedicated heap vector allocations can be moved between active regions.
 * Box nodes themselves remain immutable and use the established copy/forward
 * algorithm. Moving the mutable header preserves every outstanding alias. */
static void lt_box_vec_verify_block(Region *owner,void *p){
 if(!p||!lt_box_active(owner))lt_panic("invalid box vector owner");
 Block *b=(Block*)p-1;if(b->h.owner!=owner||b->h.drop)lt_panic("invalid box vector block");
}
static void lt_box_vec_move_block(Region *dest,Region *owner,void *p){
 lt_box_vec_verify_block(owner,p);
 if(!lt_box_active(dest)||dest==owner||!lt_box_ancestor(dest,owner))lt_panic("invalid box vector promotion");
 Block *b=(Block*)p-1;
 if(b->h.prev)b->h.prev->h.next=b->h.next;else owner->head=b->h.next;
 if(b->h.next)b->h.next->h.prev=b->h.prev;
 b->h.owner=dest;b->h.prev=NULL;b->h.next=dest->head;
 if(dest->head)dest->head->h.prev=b;dest->head=b;
}
'''

def generate(em,TYPES,symbol,result_decl):
    plan=em.box_plan
    yield RUNTIME
    for t in sorted(plan.vectors):
        e=t[4:-1];ct=TYPES[e];v=plan.vector_type(t)
        f=lambda op:plan.vector_func(t,op)
        body=''.join(plan.copy_value(em,e,'x','owner','&q',symbol))
        body_many=''.join(plan.copy_value(em,e,'v->p[i]','dest','&q',symbol))
        yield f'''typedef struct {{ {ct} *p;size_t n,c;Region *owner;bool scratch; }} {v};
static void {f("verify")}({v} *v){{
 if(!v||v->scratch||v->n>v->c||(!v->p)!=(v->c==0))lt_panic("invalid box vector");
 lt_box_vec_verify_block(v->owner,v);
 if(v->p)lt_box_vec_verify_block(v->owner,v->p);
}}
static {ct} {f("own")}(Region *owner,{ct} x){{
 LTBoxQueue q={{0}};{body}lt_box_drain(&q,owner);return x;
}}
static {v} *{f("new")}(void){{
 {v} *v=lt_alloc(sizeof(*v));*v=({v}){{.owner=lt_region}};return v;
}}
static void {f("push")}({v} *v,{ct} x){{
 {f("verify")}(v);x={f("own")}(v->owner,x);
 if(v->n==v->c){{size_t c=lt_grow(v->c);v->p=lt_resize_in(v->owner,v->p,c,sizeof(*v->p));v->c=c;}}
 v->p[v->n++]=x;
}}
static {ct} {f("get")}({v} *v,I i){{
 {f("verify")}(v);if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");
 return v->p[i];
}}
static void {f("set")}({v} *v,I i,{ct} x){{
 {f("verify")}(v);if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");
 v->p[i]={f("own")}(v->owner,x);
}}
static I {f("length")}({v} *v){{{f("verify")}(v);if(v->n>INT64_MAX)lt_panic("vector too large");return (I)v->n;}}
static {v} *{f("promote")}(Region *dest,{v} *v){{
 {f("verify")}(v);Region *owner=v->owner;
 if(!lt_box_active(dest))lt_panic("invalid box vector destination");
 if(lt_box_ancestor(owner,dest))return v;
 if(!lt_box_ancestor(dest,owner))lt_panic("unrelated box vector owner");
 LTBoxQueue q={{0}};
 for(size_t i=0;i<v->n;i++){{{body_many}}}
 lt_box_drain(&q,dest);
 if(v->p)lt_box_vec_move_block(dest,owner,v->p);
 lt_box_vec_move_block(dest,owner,v);v->owner=dest;return v;
}}'''
        if t in em.results:yield result_decl(t)
