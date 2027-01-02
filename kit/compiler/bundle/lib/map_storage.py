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


def owned_shape(t):
    """Owned checked map payload, not a raw-map escape."""
    for prefix, kind, stem, entry in (('map<','GMap_','lt_gmap_','GEntry_'),
                                      ('__g_imap<','GIntMap_','lt_gimap_','GIntEntry_')):
        if t.startswith(prefix) and t.endswith('>'):
            e=t[len(prefix):-1]
            return e,kind+e,stem,entry+e,'Result___g_map_result_'+kind+e
    return None


def owned_result(t, erasable, fault_field):
    """Copy only child-owned map results. Keep bucket layout and normal key/value custody."""
    e,n,stem,v,result=owned_shape(t)
    integer=t.startswith('__g_imap<')
    key='lt_map_key' if erasable else 'lt_copy_in'
    occupancy='source->used[i]' if integer else 'source->p[i].key.p'
    used_alloc='m->used=lt_alloc_in(dest,m->c);memcpy(m->used,source->used,m->c);' if integer else ''
    set_key='m->p[i].key=source->p[i].key;' if integer else f'm->p[i].key={key}(dest,source->p[i].key);'
    return [f'typedef struct {{ bool ok; {n} *value; S error;{fault_field} }} {result};',
        f'''static {n} *{stem}result_escape_{e}(Region *dest,{n} *source){{
 if(!source||!source->owner||source->n>source->c)lt_panic("invalid owned map result");
 for(Region *r=dest;r;r=r->parent)if(r==source->owner)return source;
 bool inside=false,active=false;
 for(Region *r=source->owner;r;r=r->parent)if(r==dest){{inside=true;break;}}
 for(Region *r=lt_region;r;r=r->parent)if(r==source->owner){{active=true;break;}}
 if(!inside||!active)lt_panic("unrelated map result region");
 {n} *m=lt_alloc_in(dest,sizeof(*m));*m=({n}){{.owner=dest,.n=source->n,.c=source->c}};
 if(!m->c)return m;
 if(m->c>SIZE_MAX/sizeof({v}))lt_panic("map overflow");
 m->p=lt_alloc_in(dest,m->c*sizeof({v}));memset(m->p,0,m->c*sizeof({v}));{used_alloc}
 for(size_t i=0;i<m->c;i++)if({occupancy}){{{set_key}{stem}assign_{e}(m,&m->p[i],source->p[i].value,true);}}
 return m;
}}''']
