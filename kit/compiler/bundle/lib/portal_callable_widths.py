"""Local typed callable native-width slots, without changing legacy DAG bytes.

Only compiler-generated exact get/put calls select the widened internal union.
No public raw memory representation or retained/foreign callable ABI changes.
"""
from portal_types import SCALARS
import fixed_widths as fw

WIDTH_CTYPES={**fw.CTYPES,'f32':'float'}
CALLABLE_SCALARS=SCALARS|set(WIDTH_CTYPES)
_NAMES={prefix+t for prefix in ('__pc_put_','__pc_get_') for t in WIDTH_CTYPES}

def uses_width_slots(functions):
    pending=list(functions)
    while pending:
        x=pending.pop()
        if isinstance(x,(tuple,list)):
            if isinstance(x,tuple) and len(x)>=2 and x[0]=='call' and isinstance(x[1],str) and x[1] in _NAMES:
                return True
            pending.extend(x)
    return False

def dag_runtime(root,functions):
    base=(root/'portal_dag_runtime.h').read_text().removesuffix("\n")
    if not uses_width_slots(functions):return base
    # Extend only the scalar alternatives. All ownership-bearing slots and
    # region forwarding/promotion are still implemented by the original DAG.
    kinds="PC_E, PC_V"
    fields="PCFrozenI64 *v;"
    if base.count(kinds)!=1 or base.count(fields)!=1:
        raise ValueError("callable DAG layout drift")
    base=base.replace(kinds,kinds+''.join(', PC_W_'+t.upper() for t in WIDTH_CTYPES))
    base=base.replace(fields,fields+''.join(' '+ctype+' w_'+t+';' for t,ctype in WIDTH_CTYPES.items()))
    helpers=[]
    for t,ctype in WIDTH_CTYPES.items():
        field='w_'+t;kind='PC_W_'+t.upper()
        helpers.append(f'static void lt___pc_put_{t}(PCNode *p,{ctype} v){{pc_put(p,(PCField){{.kind={kind},.as.{field}=v}});}}')
        helpers.append(f'static {ctype} lt___pc_get_{t}(PCNode *p,I i){{return pc_get(p,i,{kind}).as.{field};}}')
    return base+'\n'+'\n'.join(helpers)
