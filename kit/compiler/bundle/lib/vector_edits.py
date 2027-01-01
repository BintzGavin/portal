"""Checked vector edits shared by canonical and callable native emitters."""

NAMES = ('try_pop', 'vec_swap', 'sort', 'lower_bound', 'upper_bound')
# Qualify builtin calls in imported source. A same-named user function in
# the entry file must never capture calls inside a library module.
QUALIFIED = {'__m_intrinsic_' + n:n for n in NAMES}


def resolve(name, local):
    if name in NAMES and name not in local:
        return '__m_intrinsic_' + name


def lower(emitter, name, args, types, error):
    op = QUALIFIED.get(name, name)
    if op == 'sort':
        from order_codegen import lower as order
        return order(emitter,op,args,error)
    if op in ('lower_bound','upper_bound'):
        from order_codegen import bound_lower
        return bound_lower(emitter,op,args,error)
    count = 1 if op == 'try_pop' else 3
    if len(args) != count:
        raise error(op + ': wrong argument count')
    vt, vec, pre = emitter.materialize(emitter.expr(args[0]))
    if vt in ('vec_str', 'vec_i64'):
        element = vt[4:]
    elif vt.startswith('vec<'):
        element = vt[4:-1]
    else:
        raise error(op + ': expected vector')
    plain = getattr(emitter, 'plain_owned_record', emitter.immutable_value)
    if not plain(element) and not (op=='try_pop' and element in emitter.payload_enums):
        raise error(op + ': expected plain data elements')
    emitter.typecheck(vt, False)
    temp = emitter.fresh()
    managed = vt.startswith('vec<') and element in getattr(emitter, 'reuse', ())
    if op == 'try_pop':
        rt = 'result<' + element + '>'
        emitter.typecheck(rt, False)
        # Reusable storage must keep outstanding reads valid after a pop.
        take = f'lt_vec_take_{element}({vec})' if managed else f'{vec}->p[--{vec}->n]'
        pre += [f'{types[rt]} {temp}={{0}};',
                f'if ({vec}->n) {{ {temp}.ok=true; {temp}.value={take}; }}'
                f' else {{ {temp}.error=lt_s("empty vector",12); }}']
        return rt, temp, pre
    indices = []
    for expression in args[1:]:
        t, idx, lines = emitter.materialize(emitter.expr(expression))
        emitter.need(t, 'i64')
        pre += lines
        indices.append(idx)
    a, b = indices
    # Evaluate both indices first. Either argument can itself mutate the
    # vector, so bounds and storage must be observed only after both calls.
    pre += [f'if ({a}<0 || {b}<0 || (uint64_t){a}>={vec}->n || (uint64_t){b}>={vec}->n) lt_panic("vector index");',
            f'{types[element]} {temp}={vec}->p[{a}];',
            f'{vec}->p[{a}]={vec}->p[{b}];',
            f'{vec}->p[{b}]={temp};']
    if managed:
        pre += [f'if ({vec}->reuse) {{ LTCell *old={vec}->cells[{a}];'
                f' {vec}->cells[{a}]={vec}->cells[{b}]; {vec}->cells[{b}]=old; }}']
    return 'void', '(void)0', pre
