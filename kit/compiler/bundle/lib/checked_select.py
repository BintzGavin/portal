"""Lower tiny conditional scalar updates without speculating an effect or trap."""
OPS = {'+':'add', '-':'sub', '*':'mul'}

def binding(em, name):
    return next((frame[name] for frame in reversed(em.scope) if name in frame), None)

def atom(em, expr):
    if expr[0] == 'num':
        return 0 <= int(expr[1]) < 1 << 63
    if expr[0] != 'name' or expr[1] in em.enum_values or '::' in expr[1]:
        return False
    var = binding(em, expr[1])
    return var is not None and var[0] == 'i64'

def lower(em, stmt, condition):
    if em.debug or stmt[3] or not 1 <= len(stmt[2]) <= 2:
        return None
    edits = []
    for update in stmt[2]:
        if update[0] != 'set':
            return None
        _, name, expr = update
        var = binding(em,name)
        if not var or var[:2] != ('i64',True):
            return None
        if expr[0] != 'bin' or expr[1] not in OPS:
            return None
        if not atom(em,expr[2]) or not atom(em,expr[3]):
            return None
        edits.append((var[2],OPS[expr[1]],expr[2],expr[3]))
    # Evaluate the original condition once, before any local write. A second
    # assignment may use the value stored by the first.
    take = em.fresh()
    code = [f'bool {take} = {condition};']
    for dest,op,left,right in edits:
        a,b = em.expr(left)[1],em.expr(right)[1]
        temp, overflow, mask = em.fresh(),em.fresh(),em.fresh()
        code += [f'I {temp};',
                 f'bool {overflow}=__builtin_{op}_overflow({a},{b},&{temp});',
                 f'if ({take} & {overflow}) lt_panic("i64 overflow");',
                 f'I {mask}=-(I){take};',
                 f'{dest} = ({temp} & {mask}) | ({dest} & ~{mask});']
    return code
