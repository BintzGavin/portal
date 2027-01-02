"""Checked vector edits shared by canonical and callable native emitters."""

INDEXED = ('try_insert', 'try_remove', 'try_swap_remove')
NAMES = ('try_pop', 'vec_swap', 'sort', 'lower_bound', 'upper_bound', *INDEXED)
# Qualify builtin calls in imported source. A same-named user function in
# the entry file must never capture calls inside a library module.
QUALIFIED = {'__m_intrinsic_' + n:n for n in NAMES}


def resolve(name, local):
    if name in NAMES and name not in local:
        return '__m_intrinsic_' + name


def lower(emitter, name, args, types, error):
    op = QUALIFIED.get(name, name)
    if op in INDEXED:
        return indexed_lower(emitter,op,args,types,error)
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

def indexed_lower(emitter, op, args, types, error):
    """Checked indexed edits, retaining existing push/take ownership machinery.

    After all authored arguments have been evaluated, edit only valid positions.
    Physical slots and any reusable text-cell references move together.
    """
    insert = op == 'try_insert'
    if len(args) != (3 if insert else 2):
        raise error(op + ': wrong argument count')
    vt, vec, pre = emitter.materialize(emitter.expr(args[0]))
    legacy = vt in ('vec_str','vec_i64')
    if legacy:
        element = vt[4:]
    elif vt.startswith('vec<') and vt.endswith('>'):
        element = vt[4:-1]
    else:
        raise error(op + ': expected vector')
    plain = getattr(emitter, 'plain_owned_record', emitter.immutable_value)
    if not plain(element) and element not in emitter.payload_enums:
        raise error(op + ': expected plain data elements')
    emitter.typecheck(vt,False)
    t, idx, lines = emitter.materialize(emitter.expr(args[1]))
    emitter.need(t,'i64');pre += lines
    if insert:
        t, item, lines = emitter.materialize(emitter.expr(args[2]))
        emitter.need(t,element);pre += lines
    rt = 'result<i64>' if insert else 'result<' + element + '>'
    emitter.typecheck(rt,False)
    result = emitter.fresh()
    pos, last, count, saved = (emitter.fresh() for _ in range(4))
    managed = not legacy and element in getattr(emitter,'reuse',())
    stem = 'lt_' if legacy else 'lt_vec_'
    ct = types[element]
    relation = '>' if insert else '>='
    pre += [f'{types[rt]} {result}={{0}};',
            f'if ({idx}<0 || (uint64_t){idx}{relation}{vec}->n) {{ {result}.error=lt_s("vector index",12); }} else {{',
            f'size_t {pos}=(size_t){idx};']
    if insert:
        # The ordinary push resizes only at capacity. Refuse representational
        # overflow before changing either payload or cell storage; exhaustion
        # of real available memory retains the existing fatal allocator path.
        cap=emitter.fresh()
        cells_overflow=(f' || ({vec}->reuse && {cap}>(SIZE_MAX-sizeof(Block))/sizeof(LTCell *))' if managed else '')
        pre += [f'size_t {cap}={vec}->c;',
                f'if ({vec}->n=={vec}->c && {cap}<=SIZE_MAX/2) {cap}={cap}?{cap}*2:16;',
                f'if ({vec}->n>=INT64_MAX || ({vec}->n=={vec}->c && ({vec}->c>SIZE_MAX/2 || {cap}>(SIZE_MAX-sizeof(Block))/sizeof(*{vec}->p){cells_overflow}))) {{ {result}.error=lt_s("vector allocation overflow",26); }} else {{',
                f'size_t {last}={vec}->n;',
                f'{stem}push_{element}({vec},{item});',
                f'if ({pos}<{last}) {{',
                f'size_t {count}={last}-{pos};',
                f'{ct} {saved}={vec}->p[{last}];',
                f'memmove({vec}->p+{pos}+1,{vec}->p+{pos},{count}*sizeof(*{vec}->p));',
                f'{vec}->p[{pos}]={saved};']
        if managed:
            cell=emitter.fresh()
            pre += [f'if ({vec}->reuse) {{ LTCell *{cell}={vec}->cells[{last}];',
                    f'memmove({vec}->cells+{pos}+1,{vec}->cells+{pos},{count}*sizeof(*{vec}->cells));',
                    f'{vec}->cells[{pos}]={cell}; }}']
        pre += ['}',f'{result}.ok=true;{result}.value={idx};','}','}']
    else:
        pre += [f'size_t {last}={vec}->n-1;',
                f'if ({pos}<{last}) {{',
                f'{ct} {saved}={vec}->p[{pos}];']
        if op=='try_remove':
            pre += [f'size_t {count}={last}-{pos};',
                    f'memmove({vec}->p+{pos},{vec}->p+{pos}+1,{count}*sizeof(*{vec}->p));']
        else:
            pre += [f'{vec}->p[{pos}]={vec}->p[{last}];']
        pre += [f'{vec}->p[{last}]={saved};']
        if managed:
            cell=emitter.fresh()
            pre += [f'if ({vec}->reuse) {{ LTCell *{cell}={vec}->cells[{pos}];']
            if op=='try_remove':
                pre += [f'memmove({vec}->cells+{pos},{vec}->cells+{pos}+1,{count}*sizeof(*{vec}->cells));']
            else:
                pre += [f'{vec}->cells[{pos}]={vec}->cells[{last}];']
            pre += [f'{vec}->cells[{last}]={cell}; }}']
        take=f'lt_vec_take_{element}({vec})' if managed else f'{vec}->p[--{vec}->n]'
        pre += ['}',f'{result}.ok=true;{result}.value={take};','}']
    return rt,result,pre
