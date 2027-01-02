"""Specialize typed map storage only after lowering the complete module graph."""
import reuse_codegen


def fields(em, element):
    # Only the active union member can be inspected. Scalar/unit variants
    # need no cell; switching into one still retires a prior string cell.
    if element in em.payload_enums:
        groups=[]
        for variant,t in em.payload_enums[element].items():
            if t is None:continue
            paths=reuse_codegen.leaves(em.records,t,'x.data.v_'+variant)
            if paths:groups.append(('E_'+str(len(element))+'_'+element+'_'+variant,paths))
        return groups
    # Captured environments and frozen native objects have independent
    # lifetime protocols. Do not handle even a mixed record as a cell.
    def eligible(t):
        return t not in ('__pc_env','frozen_i64') and all(
            eligible(child) for child in em.records.get(t,{}).values())
    return reuse_codegen.leaves(em.records,element) if eligible(element) else []


def emit_policy(paths, erasable, copy):
    if not paths:
        return '',copy,'',''
    if isinstance(paths[0],tuple):
        # Pack all unstable leaves of the active variant before retiring
        # old storage. Readers may still retain that old cell, including
        # an aliased RHS read from this same entry.
        code=[' LTCell *next=NULL;']
        for tag,leaves in paths:
            code.append(f'if(x.tag=={tag}){{size_t bytes=0;')
            for i,path in enumerate(leaves):
                code.append(f'bool keep{i}=lt_map_stable(m->owner,{path});if(!keep{i})lt_cell_count(&bytes,{path});')
            code.append('unsigned char *dst=bytes?lt_cell_storage(m->owner,&next,bytes):NULL;')
            for i,path in enumerate(leaves):
                code.append(f'if(!keep{i}){path}=lt_cell_write(&dst,{path});')
            code.append('}')
        code.append('lt_map_drop(p->storage);p->storage=next;')
        return 'LTCell *storage;', ''.join(code), 'if(m->p[i].storage)lt_cell_observe(m->p[i].storage);', 'lt_map_drop(m->p[h].storage);'
    # Store every unstable field together in one allocation. Do not mutate
    # old bytes until all RHS values (including accumulator slices) are read.
    count,write=[],[]
    for i,path in enumerate(paths):
        count.append(f'bool keep{i}=lt_map_stable(m->owner,{path});if(!keep{i})lt_cell_count(&bytes,{path});')
        write.append(f'if(!keep{i}){path}=lt_cell_write(&dst,{path});')
    # A map with no erase retains one small insertion per distinct key at
    # most. Existing slabs are cheaper than individual allocations here.
    small=''
    if not erasable:
        fits='&&'.join(f'{p}.n<=4096/{len(paths)}' for p in paths)
        small=f'if(first&&{fits}){{{copy}p->value=x;return;}}'
    assign=f"""
 {small}
 size_t bytes=0;
 {''.join(count)}
 LTCell *next=NULL;
 unsigned char *dst=bytes?lt_cell_storage(m->owner,&next,bytes):NULL;
 {''.join(write)}
 lt_map_drop(p->storage);
 p->storage=next;
 """
    observe='if(m->p[i].storage)lt_cell_observe(m->p[i].storage);'
    return 'LTCell *storage;',assign,observe,'lt_map_drop(m->p[h].storage);'


KEY=r"""
static S lt_map_key(Region *owner,S key){
 unsigned char *p=lt_alloc_in(owner,key.n);
 if(key.n)memcpy(p,key.p,key.n);
 return (S){p,key.n};
}
"""
POLICY=r"""
/* A map entry can be removed. Only reference storage that independently
   outlives the entry. Never move a younger chunk into a permanent arena. */
static bool lt_map_stable(Region *owner,S s){
#ifdef LT_SLAB_VIEWS
 size_t budget=s.n/256;
 if(budget>64)budget=64;
 unsigned depth=8;
 for(Region *r=owner;r&&depth&&budget;r=r->parent,--depth){
  for(StringChunk *c=r->strings;c&&budget;c=c->next,--budget){
   uintptr_t p=(uintptr_t)s.p,base=(uintptr_t)c->bytes;
   if(s.n<=c->used&&p>=base&&p-base<=c->used-s.n)return true;
  }
 }
#endif
 return false;
}
static void lt_map_drop(LTCell *old){
 if(!old)return;
 Region *reader=lt_cell_reader(old);
 if(reader)lt_cell_move(old,reader);
 else lt_release(old);
}
"""

POLICY_SHORT=POLICY.replace('static bool lt_map_stable(Region *owner,S s){\n#ifdef LT_SLAB_VIEWS','static bool lt_map_stable(Region *owner,S s){\n#ifdef LT_SLAB_VIEWS\n if(s.n<256)return lt_short_stable(owner,s);')
