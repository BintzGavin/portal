"""Small nonescaping builders. Only direct uses with known lifetimes qualify."""

from parts_codegen import SplitCall

_VECTOR = frozenset({'push', 'get', 'set', 'try_get', 'length'})
_BUFFER = frozenset({'buffer_clear', 'buffer_byte', 'buffer_append',
                     'buffer_integer', 'buffer_value'})


def _local_uses(stmts, pos, name, allowed):
    # Verify every later use of this binding. Reject aliasing, arguments of
    # user/foreign calls, returns, captures, and aggregate construction.
    # Shadowed names may cost an optimization but cannot permit an escape.
    pending = list(stmts[pos+1:])
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, tuple) and node:
            tag = node[0]
            if tag == 'name' and node[1] == name:
                return False
            if tag == 'call' and node[1] in allowed:
                args = node[2]
                if args and args[0][:2] == ('name', name):
                    pending.extend(args[1:])
                    continue
            if tag in ('set','set_field') and node[1] == name:
                return False
            pending.extend(node)
    return True


def lower(emitter, stmts, pos, key, code, prelude):
    """Emit short storage only after normal constructor validation.

    The data and header live in the declaring C block. Growth transfers the
    prefix to the original region, including when pushing inside a child arena.
    """
    _,binding,name,t,e = stmts[pos]
    if binding != 'let' or emitter.local_slots >= 4:
        return code
    if t=='vec<str>' and isinstance(code,SplitCall):
        if not _local_uses(stmts,pos,name,{'length','get','try_get'}):
            return code
        emitter.local_slots+=1
        prelude.extend([f'S {key}_slots[16];',
            f'GVec_str {key}_local={{.p={key}_slots,.c=16,.owner=lt_region,.scratch=true}};'])
        return code.local('&'+key+'_local')
    if t == 'buffer' and e[:2] == ('call','buffer_new'):
        ctype,elem,capacity,allowed = 'LB','unsigned char',128,_BUFFER
    elif (e[:2] == ('gcall','vec_new') and e[2] in ('i64','bool','f64')
          and t == 'vec<'+e[2]+'>'):
        ctype = 'GVec_'+e[2]
        elem = {'i64':'I','f64':'F','bool':'bool'}[e[2]]
        capacity,allowed = 16,_VECTOR
    else:
        return code
    if not _local_uses(stmts, pos, name, allowed):
        return code
    emitter.local_slots += 1
    data,header = key+'_inline',key+'_header'
    prelude.extend([f'{elem} {data}[{capacity}];',
                 f'{ctype} {header}={{.p={data},.c={capacity},.owner=lt_region,.scratch=true}};'])
    return '&'+header
