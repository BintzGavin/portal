"""Generate optional vector storage for plain values with immutable text leaves."""
from pathlib import Path

BORROW = True


def constructors(functions):
    # Work on specialized ASTs so an unused template changes no layout.
    pending = list(functions)
    result = set()
    while pending:
        part = pending.pop()
        if isinstance(part, (tuple, list)):
            if isinstance(part, tuple) and part[:2] == ('gcall', 'vec_reuse'):
                result.add(part[2])
            pending.extend(part)
    return result


def leaves(records, element, path='x'):
    if element == 'str':
        return [path]
    return [leaf for name,field in records.get(element,{}).items()
            for leaf in leaves(records, field, path+'.m_'+name)]


def header(lines):
    lines.append(Path(__file__).with_name('reuse_runtime.h').read_text())


def generate(records, element, ct, owned, nominal, ordinary_copy, fault_field='', *, nominal_decl=None, ancestor="pc_ancestor"):
    e = element
    v = 'GVec_'+e
    fields = leaves(records,e)
    count = ''.join(f'lt_cell_count(&bytes,{s});' for s in fields)
    pack = ''.join(f'{s}=lt_cell_write(&dst,{s});' for s in fields)
    snapshot = ''.join(f'{s}=lt_copy_in(lt_region,{s});' for s in fields)
    observe = 'lt_cell_observe(v->cells[i]);' if BORROW else snapshot
    retire = 'if(v->reuse)lt_cell_retire(&v->cells[i],lt_cell_reader(v->cells[i]));' if BORROW else ''
    decl = f'struct {v} {{ {ct} *p; size_t n,c; Region *owner; bool scratch,reuse; LTCell **cells; }}'
    if not owned:
        decl = 'typedef '+decl+' '+v
    code = [decl+';', f'''
static {v} *lt_vec_new_{e}(void){{
 {v} *v=lt_alloc(sizeof(*v));*v=({v}){{.owner=lt_region}};return v;
}}
static {v} *lt_vec_reuse_{e}(void){{
 {v} *v=lt_vec_new_{e}();v->reuse=true;return v;
}}
static void lt_vec_store_{e}({v} *v,size_t i,{ct} x){{
 if(v->reuse){{
  size_t bytes=0;{count}
  unsigned char *dst=lt_cell_storage(v->owner,&v->cells[i],bytes);
  {pack}
 }}else{{{ordinary_copy}}}
 v->p[i]=x;
}}
static void lt_vec_push_{e}({v} *v,{ct} x){{
 if(v->n==v->c){{
  size_t cap=lt_grow(v->c);
  v->p=lt_builder_grow(v->owner,v->p,v->n,cap,sizeof({ct}),&v->scratch);
  if(v->reuse){{
   v->cells=lt_resize_in(v->owner,v->cells,cap,sizeof(LTCell*));
   for(size_t j=v->c;j<cap;j++)v->cells[j]=NULL;
  }}
  v->c=cap;
 }}
 lt_vec_store_{e}(v,v->n,x);v->n++;
}}
static {ct} lt_vec_view_{e}({v} *v,I i){{
 if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");
 return v->p[i];
}}
static {ct} lt_vec_get_{e}({v} *v,I i){{
 if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");
 {ct} x=v->p[i];if(v->reuse){{{observe}}}return x;
}}
static {ct} lt_vec_take_{e}({v} *v){{
 if(!v->n || v->n>INT64_MAX)lt_panic("vector index");
 size_t i=v->n-1;{ct} x=lt_vec_get_{e}(v,(I)i);
 {retire}
 v->n=i;return x;
}}
static void lt_vec_set_{e}({v} *v,I i,{ct} x){{
 if(i<0||(uint64_t)i>=v->n)lt_panic("vector index");
 lt_vec_store_{e}(v,(size_t)i,x);
}}
static I lt_vec_length_{e}({v} *v){{if(v->n>INT64_MAX)lt_panic("vector too large");return (I)v->n;}}
''']
    if owned:
        # Same primitive-vector identity on promotion, including retained
        # capacity. No payload refers back to a dead region after promotion.
        assert e=='str'
        code.append(f'''
static {v} *lt_result_vec_return_{e}(Region *dest,{v} *v){{
 if(!v||!v->owner||v->n>v->c)lt_panic("invalid result vector");
 Region *owner=v->owner;
 if(lt_result_vec_ancestor(owner,dest))return v;
 if(!lt_result_vec_ancestor(dest,owner)||!lt_result_vec_ancestor(owner,lt_region))lt_panic("unrelated result vector region");
 if(v->reuse){{
  for(size_t j=0;j<v->c;j++)lt_cell_move(v->cells[j],dest);
  lt_cell_move(v->cells,dest);
 }}else for(size_t j=0;j<v->n;j++)v->p[j]=lt_copy_in(dest,v->p[j]);
 lt_result_vec_rehome(dest,owner,v->p);lt_result_vec_rehome(dest,owner,v);
 v->owner=dest;return v;
}}
''')
    elif nominal:
        if nominal_decl is None:
            nominal_decl=f'typedef struct {{ bool ok; {v} *value; S error;{fault_field} }} Result___pc_vec_{e};'
        code.append(f'''
static {v} *lt_vec_result_escape_{e}(Region *dest,{v} *source){{
 if(!source)lt_panic("null owned vector result");
 if({ancestor}(source->owner,dest))return source;
 if(!{ancestor}(dest,source->owner))lt_panic("unrelated vector result region");
 {v} *v=lt_alloc_in(dest,sizeof(*v));*v=({v}){{.owner=dest,.reuse=source->reuse}};
 for(size_t j=0;j<source->n;j++)lt_vec_push_{e}(v,source->p[j]);
 return v;
}}
{nominal_decl}
''')
    return code
