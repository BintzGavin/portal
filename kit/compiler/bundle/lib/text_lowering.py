"""Lower transient strings at audited, synchronous native built-in calls.

Only use this after symbol resolution, arity checks and callable lowering.
No view may reach user code, an FFI, a setter, a return, or a slice.
"""
import source_locations as hints
from fixed_widths import WIDTHS

_WIDTH_DECIMAL = {w + "_text": w for w in WIDTHS}

# These operations synchronously finish reading their inputs. Their result
# (including all errors) cannot reference those bytes. No callbacks.
_READERS = frozenset({
    'len', 'byte', 'find_byte', 'eq', 'cmp', 'print', 'eprint', 'valid_utf8',
    'parse_i64', 'parse_f64', 'read_u8', 'read_u16_le', 'read_u16_be',
    'read_u32_le', 'read_u32_be', 'read_i64_le', 'read_i64_be', 'read_u64_le', 'read_u64_be',
})

# These file sinks consume the final byte span synchronously. They do
# not retain it, mutate its buffer, invoke user callbacks, or return aliases.
# Do not add them to pure readers, decimal lowering, or vector view rules.
_FILE_VIEW_SINKS = frozenset({'writer_write','stage_write','txn_write','stage_write_at'})



def _inert(expr):
    # Can this later argument mutate or consume a buffer? Arithmetic
    # may still trap. Do not reorder it, hoist it, or skip its checks.
    # Traverse without using additional recursion depth. Only consider
    # pure scalar/string observers, never user functions or opaque calls.
    pending = [expr]
    while pending:
        node = pending.pop()
        kind = node[0]
        if kind in ('name', 'str', 'num', 'float', 'bool'):
            continue
        if kind == 'un':
            pending.append(node[2])
        elif kind == 'field':
            pending.append(node[1])
        elif kind == 'bin':
            pending.extend(node[2:4])
        elif kind == 'call' and node[1] in _PURE_READS:
            pending.extend(node[2])
        else:
            return False
    return True


_PURE_READS = (_READERS - {'print', 'eprint'}) | {'buffer_value', 'i64_text'}


def text_argument(emitter, consumer, args, index):
    """Return the normal (type, expression, prelude) tuple for a str argument."""
    if getattr(emitter,'reuse',None):
        transient=inline_view(emitter,consumer,args,index)
        if transient is not None:return transient
    node = args[index]
    if node[0] == 'call' and len(node[2]) == 1:
        producer = node[1]
        width = _WIDTH_DECIMAL.get(producer)
        if width is not None and (consumer in _READERS or consumer == 'buffer_append'):
            # Same non-retaining boundary as i64_text. Fixed-width signed
            # values fit i64; unsigned magnitudes use their native formatter.
            t, val, pre = emitter.materialize(emitter.expr(node[2][0]))
            if t != width:
                # Preserve the ordinary producer's type/location diagnostic.
                return emitter.expr(node)
            emitter.width_used = True
            scratch = emitter.fresh()
            pre.append(f'char {scratch}[20];')
            if width[0] == 'u':
                emitter.needs_render_unsigned = True
                helper = 'lt_unsigned_decimal_span'
            else:
                helper = 'lt_decimal_span'
            return 'str', f'{helper}({scratch},{val})', pre
        # Private scratch cannot alias buffer_append's destination. A buffer
        # view can, even if the source used two different variable names.
        decimal = producer == 'i64_text' and (
            consumer in _READERS or consumer == 'buffer_append')
        view = (producer == 'buffer_value' and consumer in (_READERS | _FILE_VIEW_SINKS)
                and all(_inert(x) for x in args[index + 1:]))
        if decimal or view:
            t, val, pre = emitter.materialize(emitter.expr(node[2][0]))
            want = 'i64' if decimal else 'buffer'
            hints.argument_need(emitter,t,want,producer,0,[want],'str')
            if decimal:
                scratch = emitter.fresh()
                pre.append(f'char {scratch}[20];')
                return 'str', f'lt_decimal_span({scratch},{val})', pre
            return 'str', f'lt_buffer_view({val})', pre
    return emitter.expr(node)


def append_snapshot(emitter, args, source_name=None):
    """Handle direct snapshot append. User calls and saved strings stay owned."""
    source = args[1]
    if source[:2] != ('call', 'buffer_value') or len(source[2]) != 1:
        return None
    t, dst, pre = emitter.materialize(emitter.expr(args[0]))
    hints.argument_need(emitter,t,'buffer',source_name,0,['buffer','str'],'void')
    t, src, tail = emitter.materialize(emitter.expr(source[2][0]))
    hints.argument_need(emitter,t,'buffer',source[1],0,['buffer'],'str')
    return 'void', f'lt_buffer_extend({dst},{src})', pre + tail


def inline_view(emitter, consumer, args, index):
    """A single get consumed synchronously. Reject any later effect."""
    if consumer not in {'len','byte','find_byte','eq','cmp','valid_utf8','print','eprint'}:
        return None
    if any(x[0] not in ('str','num','name') for x in args[index+1:]):
        return None
    base = args[index]
    while base[0]=='field':
        base=base[1]
    if base[:2] != ('call','get'):
        return None
    previous=getattr(emitter,'transient_get',None)
    emitter.transient_get=base
    try:
        return emitter.expr(args[index])
    finally:
        emitter.transient_get=previous

# Fuse only resolved builtin concatenation trees whose leaves cannot mutate
# another leaf's bytes. Keep each original inner length check in postorder:
# no later checked expression may execute before an earlier size failure.
# The final result is the same region-owned immutable S as lt_concat.
_CONCAT_PURE = frozenset({
    'i64_text', *_WIDTH_DECIMAL, 'slice', 'get', 'get_str', 'get_i64',
    'len', 'byte', 'find_byte', 'eq', 'cmp',
})

def concat_tree(emitter, args):
    if len(args) != 2:
        return None
    if ('concat' in emitter.function_bodies or 'concat' in emitter.foreign
            or emitter.sig.get('concat') != (['str','str'], 'str')):
        return None
    root=('call','concat',args)
    leaves=[]
    def pure(e,depth=0):
        if depth>32:return False
        k=e[0]
        if k in ('name','str','num','bool','float'):
            return True
        if k=='field':
            return pure(e[1],depth+1)
        if k=='call' and e[1] in _CONCAT_PURE:
            if e[1] in emitter.function_bodies or e[1] in emitter.foreign:
                return False
            return all(pure(x,depth+1) for x in e[2])
        return False
    def shape(e,depth=0):
        if depth>32:
            return False
        if e[:2]==('call','concat'):
            return len(e[2])==2 and all(shape(x,depth+1) for x in e[2])
        if not pure(e) or len(leaves)>=64:
            return False
        leaves.append(e)
        return True
    if not shape(root) or len(leaves)<3:
        return None
    pre=[];values=[]
    def emit(e,index):
        if e[:2]==('call','concat'):
            left=emit(e[2][0],0)
            right=emit(e[2][1],1)
            size=emitter.fresh()
            pre.append(f'size_t {size} = lt_concat_size({left},{right});')
            return size
        t,v,p=emitter.materialize(emitter.expr(e))
        hints.argument_need(emitter,t,'str','concat',index,['str','str'],'str')
        pre.extend(p); values.append(v)
        return v+'.n'
    total=emit(root,0)
    spans=emitter.fresh()
    pre.append(f'S {spans}[{len(values)}] = {{'+','.join(values)+'};')
    return 'str',f'lt_concat_many({spans},{len(values)},{total})',pre
