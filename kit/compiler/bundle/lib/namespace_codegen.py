"""Explicit trusted local namespace operations, preserving local declarations."""
from pathlib import Path
import source_locations as hints

OPS={'directory_create':('str','str'),
     'entry_move':('str','str','str','str'),
     'entry_unlink':('str','str'),
     'directory_remove':('str','str')}
QUALIFIED={'__m_intrinsic_'+name:name for name in OPS}
RESULT='result<i64>'
READ='read_entry_bounded'
READ_PARAMS=('str','str','i64')
READ_RESULT='result<str>'
QUALIFIED['__m_intrinsic_'+READ]=READ
PATCH='entry_patch'
PATCH_PARAMS=('str','str','i64','str','bool')
PATCH_RESULT='FilePatchReceipt'
PATCH_QUALIFIED='__m_intrinsic_'+PATCH
PATCH_CONFLICT=PATCH_QUALIFIED+'_receipt_conflict'
QUALIFIED[PATCH_QUALIFIED]=PATCH
QUALIFIED[PATCH_CONFLICT]=PATCH
PATCH_CTYPE='LTFilePatchReceipt'
PATCH_FIELDS={'status':'i64','written':'i64','os_error':'i64','size_before':'i64','size_after':'i64','attempted':'bool','synced':'bool'}
PATCH_CONFLICT_MESSAGE='entry_patch intrinsic conflicts with a user declaration of FilePatchReceipt; rename the declaration or avoid the intrinsic'

def clear_patch_type(types):
    if types.get(PATCH_RESULT)==PATCH_CTYPE:types.pop(PATCH_RESULT)

def activate_patch_type(em,records,functions,foreign,types,error):
    # Contextual native type: unrelated user code retains its nominal namespace.
    local={n.split('<',1)[0] for n,_ in records}|{n.split('<',1)[0] for n,_,_,_ in functions}|set(foreign)
    selected=set()
    def visit(x):
        if isinstance(x,(tuple,list)):
            if isinstance(x,tuple) and len(x)>=2 and x[0]=='call':
                target=x[1]
                if target in (PATCH_QUALIFIED,PATCH_CONFLICT) or (target==PATCH and PATCH not in local):selected.add(target)
            for y in x:visit(y)
    for _,_,_,body in functions:visit(body)
    if not selected:return
    if PATCH_CONFLICT in selected or any(n.split('<',1)[0]==PATCH_RESULT for n,_ in records):
        raise error(PATCH_CONFLICT_MESSAGE)
    types[PATCH_RESULT]=PATCH_CTYPE
    em.records[PATCH_RESULT]=dict(PATCH_FIELDS)
    em.native_records.add(PATCH_RESULT)


def resolve(name,local):
    if name==PATCH and name not in local and PATCH_RESULT in local:return PATCH_CONFLICT
    if (name in OPS or name in (READ,PATCH)) and name not in local:return '__m_intrinsic_'+name

def lower(em,name,args,types,error):
    if name==PATCH_CONFLICT:raise error(PATCH_CONFLICT_MESSAGE)
    if em.policy_module:raise error('namespace operations unavailable in live policy modules')
    op=QUALIFIED.get(name,name);reading=op==READ;patching=op==PATCH;params=READ_PARAMS if reading else PATCH_PARAMS if patching else OPS[op];result=READ_RESULT if reading else PATCH_RESULT if patching else RESULT
    if len(args)!=len(params):raise hints.call_arity(error(op+': wrong argument count'),name,params,result,len(args))
    vals=[];pre=[]
    for i,arg in enumerate(args):
        t,v,p=em.materialize(em.expr(arg))
        hints.argument_need(em,t,params[i],name,i,params,result)
        vals.append(v);pre.extend(p)
    em.namespace_used=True
    if reading:em.namespace_read_used=True
    if patching:
        if PATCH_RESULT not in em.native_records:raise error(PATCH_CONFLICT_MESSAGE)
        em.namespace_patch_used=True
    em.typecheck(result,False);r=em.fresh()
    if patching:return result,r,pre+[f'{types[result]} {r}={{0}};',f'lt_ns_{op}({",".join(vals)},&{r});']
    return result,r,pre+[f'{types[result]} {r}={{0}};',f'{r}.ok=lt_ns_{op}({",".join(vals)},&{r}.value,&{r}.error);']

def runtime(read=False,patch=False,short_span_reuse=False):
    base=Path(__file__).with_name('namespace_runtime.h').read_text()
    if read:
        bounded=Path(__file__).with_name('bounded_entry_runtime.h').read_text()
        if short_span_reuse:
            old='*chunk=(StringChunk){.next=lt_region->strings,.used=n,.cap=n};lt_region->strings=chunk;'
            if bounded.count(old)!=1:raise RuntimeError('unexpected bounded-entry slab link')
            bounded=bounded.replace(old,'*chunk=(StringChunk){.used=n,.cap=n};lt_string_link(lt_region,chunk);')
        base+='\n'+bounded
    if patch:base+='\n'+Path(__file__).with_name('entry_patch_runtime.h').read_text()
    return base
