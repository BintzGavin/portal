"""Concrete owning string/i64 hash maps of immutable boxed nominal values."""
import int_map_codegen
import map_codegen

def lower(em,op,args,t,m,e,pre,TYPES,Error):
    plan=em.box_plan
    f=lambda op:plan.map_func(t,op)
    if op=='map_keys':return ('vec<i64>' if int_map_codegen.integer(t) else 'vec<str>'),f('keys')+f'({m})',pre
    if op=='map_length':return 'i64',f('length')+f'({m})',pre
    if op=='map_accumulate':raise Error('map_accumulate unavailable for owning box maps; use map_find and map_store')
    kt,k,kp=em.materialize(em.expr(args[1]));em.need(kt,'i64' if int_map_codegen.integer(t) else 'str');pre+=kp
    if op=='map_find':
        rt='result<'+e+'>';em.typecheck(rt,False);v=em.fresh()
        pre += [f'{TYPES[rt]} {v}={{0}};',f'{v}.ok={f("find")}({m},{k},&{v}.value);',
                f'if(!{v}.ok){v}.error=lt_s("map key missing",15);']
        return rt,v,pre
    if op=='map_erase':return 'bool',f('erase')+f'({m},{k})',pre
    et,x,xp=em.materialize(em.expr(args[2]));em.need(et,e);pre+=xp
    return ('void' if op=='map_store' else 'bool'),f('store' if op=='map_store' else 'add')+f'({m},{k},{x})',pre

RUNTIME=r'''
/* The hash table's own header, buckets, occupancy, order index and dedicated
 * string key blocks may be moved together to an active ancestor. Immutable
 * values continue to use typed box promotion, not arbitrary block moves. */
static void lt_box_map_verify_block(Region *owner,void *p){
 if(!p||!lt_box_active(owner))lt_panic("invalid box map owner");
 Block *b=(Block*)p-1;if(b->h.owner!=owner||b->h.drop)lt_panic("invalid box map block");
}
static void lt_box_map_move_block(Region *dest,Region *owner,void *p){
 lt_box_map_verify_block(owner,p);
 if(!lt_box_active(dest)||dest==owner||!lt_box_ancestor(dest,owner))lt_panic("invalid box map promotion");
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
    for t in sorted(plan.maps):
        e=plan.map_element(t);ct=TYPES[e];n=plan.map_type(t);entry=plan.map_entry(t);ident=plan.map_id(t)
        f=lambda op:plan.map_func(t,op)
        integer=int_map_codegen.integer(t);ordered=t in plan.map_ranges;unordered=t in plan.map_unordered
        copy=''.join(plan.copy_value(em,e,'x','m->owner','&q',symbol))
        policy='LTBoxQueue q={0};'+copy+'lt_box_drain(&q,m->owner);'
        generator=int_map_codegen.emit if integer else map_codegen.emit
        # All string keys use dedicated individually-owned blocks, so deletion
        # and region movement never depend on borrowed slab/key policy.
        yield from generator(ident,ct,policy,[],True,ordered,unordered,identity=(n,entry,'lt_box_map_'))
        occupancy='m->used[i]' if integer else 'm->p[i].key.p'
        verify_used='if((!m->used)!=(m->c==0))lt_panic("invalid box map occupancy");if(m->used)lt_box_map_verify_block(owner,m->used);' if integer else ''
        verify_order='if(m->ordered)lt_box_map_verify_block(owner,m->ordered);' if ordered else ''
        key_verify='' if integer else 'lt_box_map_verify_block(owner,(void*)m->p[i].key.p);'
        key_move='' if integer else 'lt_box_map_move_block(dest,owner,(void*)m->p[i].key.p);'
        used_move='if(m->used)lt_box_map_move_block(dest,owner,m->used);' if integer else ''
        order_move='if(m->ordered)lt_box_map_move_block(dest,owner,m->ordered);' if ordered else ''
        body=''.join(plan.copy_value(em,e,'m->p[i].value','dest','&q',symbol))
        yield f'''static {n} *{f("promote")}(Region *dest,{n} *m){{
 if(!m||!lt_box_active(dest)||m->n>m->c||(!m->p)!=(m->c==0)||(m->c&&(m->c&(m->c-1))))lt_panic("invalid box map");
 Region *owner=m->owner;lt_box_map_verify_block(owner,m);
 if(lt_box_ancestor(owner,dest))return m;
 if(!lt_box_ancestor(dest,owner))lt_panic("unrelated box map owner");
 if(m->p)lt_box_map_verify_block(owner,m->p);
 {verify_used}{verify_order}
 LTBoxQueue q={{0}};size_t count=0;
 for(size_t i=0;i<m->c;i++)if({occupancy}){{count++;{key_verify}{body}}}
 if(count!=m->n)lt_panic("invalid box map count");
 lt_box_drain(&q,dest);
 for(size_t i=0;i<m->c;i++)if({occupancy}){{{key_move}}}
 {used_move}{order_move}
 if(m->p)lt_box_map_move_block(dest,owner,m->p);
 lt_box_map_move_block(dest,owner,m);m->owner=dest;return m;
}}'''
        if t in em.results:yield result_decl(t)
