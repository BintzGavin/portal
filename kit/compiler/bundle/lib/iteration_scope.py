"""Conservative iteration ownership on the specialized native AST.

No outer reference assignment, reference return, hidden callback, native
handle or unclassified operation. Mutating approved collections is safe
because typed slots, maps and legacy vectors already own their payloads.
"""
import vector_edits
import vector_origins
import reader_paths
import int_map_codegen

_SCALARS = {'i64','f64','bool','void'}
_PLAIN = _SCALARS | {'str','vec_str','vec_i64','map_str_i64'}
# No resource creation, borrowed readers, retained callbacks or foreign calls.
# Any new effect must be reviewed before inclusion.
_ALLOWED = frozenset("""
len byte find_byte valid_utf8 eq cmp slice concat parse_i64 i64_text
try_i64_add try_i64_sub try_i64_mul try_i64_div try_i64_mod try_i64_neg parse_f64 f64_text f64_signbit i64_to_f64 f64_to_i64 is_ok value error
push get try_get set length same_vec try_pop vec_swap
map_store map_add map_find map_erase map_length map_keys
push_str get_str len_str push_i64 get_i64 set_i64 len_i64
map_get map_put vec_str vec_i64 map_str_i64
print print_i64 eprint
""".split())
_READ = {'get','try_get','try_pop'}


def plan(emitter, loop, checked_outer=None):
    """Require evidence of a reusable element read and prove the extent safe.

    Unknown shapes use ordinary lowering. This analysis never issues a
    diagnostic, creates a binding or shortens a user-visible outer assignment.
    """
    if (not emitter.reuse and checked_outer is None) or emitter.debug:
        return False
    outer = {name:info[0] for frame in emitter.scope for name,info in frame.items()}
    if checked_outer is not None:outer=checked_outer
    plain = getattr(emitter, 'plain_owned_record', emitter.immutable_value)

    def supported(t):
        while (t.startswith(('vec<','map<','result<')) and t.endswith('>')) or int_map_codegen.integer(t):
            t=int_map_codegen.value(t) if int_map_codegen.integer(t) else t[t.index('<')+1:-1]
        return t in _PLAIN or plain(t)

    reusable = {'vec<'+t+'>' for t in emitter.reuse}
    # A read alone never retires a cell. Avoid an arena per iteration
    # unless the same storage type can also be overwritten or popped.
    reads, writes = set(), set()
    local_alias = saw_read = saw_write = False
    visited = set()
    # A separate parameter environment per named callee prevents a local
    # spelling from being mistaken for a write to the caller's binding.
    pending = [(loop,outer)]
    while pending:
        node, scope = pending.pop()
        if isinstance(node,list):
            pending.extend((item,scope) for item in node)
            continue
        if not isinstance(node,tuple) or not node:
            return False
        tag = node[0]
        if tag in ('num','bool','float','str','name','break','continue'):
            continue
        if tag == 'def':
            if not supported(node[3]):return False
            if node[1]=='let' and node[3] in reusable and node[4][0]=='name':
                local_alias=True
            children = (node[4],)
        elif tag in ('set','set_field'):
            if scope is outer and node[1] in outer:
                # A same-named local may conservatively forgo this optimization.
                # Do not infer ownership from an unevaluated record field path.
                if outer[node[1]] in emitter.payload_enums or (outer[node[1]] not in _SCALARS and outer[node[1]] not in emitter.enums):
                    return False
            children = (node[-1],)
        elif tag == 'return':
            if scope is outer and (emitter.ret in emitter.payload_enums or (emitter.ret not in _SCALARS and emitter.ret not in emitter.enums)):
                return False
            children = () if node[1] is None else (node[1],)
        elif tag in ('while','if','arena','expr'):
            children = node[1:]
        elif tag == 'field':
            children = (node[1],)
        elif tag in ('bin','un'):
            children = node[2:]
        elif tag == 'gcall':
            if node[1] not in ('ok','err','vec_new','vec_reuse','vec_filled','map_new',int_map_codegen.NAME) or not supported(node[2]):
                return False
            children = node[3]
        elif tag == 'call':
            target,args = node[1:]
            if target in emitter.foreign:
                return False
            if target in emitter.function_bodies:
                if target not in visited:
                    visited.add(target)
                    if not hasattr(emitter,'iteration_params'):
                        emitter.iteration_params={n:dict(params) for n,params,_,_ in emitter.fs}
                    params=emitter.iteration_params[target]
                    if not supported(emitter.sig[target][1]) or not all(supported(t) for t in params.values()):
                        return False
                    pending.append((emitter.function_bodies[target],params))
            elif target in emitter.records:
                if not plain(target):return False
            else:
                op=vector_edits.QUALIFIED.get(target,target)
                if op not in _ALLOWED:return False
                if op in _READ:saw_read=True
                if op in ('set','try_pop'):saw_write=True
                if args and args[0][0]=='name':
                    vt=scope.get(args[0][1])
                    if vt in reusable:
                        if op in _READ:reads.add(vt)
                        if op in ('set','try_pop'):writes.add(vt)
            children=args
        else:
            # Includes ? propagation, pattern matching and future AST nodes.
            return False
        pending.extend((child,scope) for child in children)
    if checked_outer is not None:return True
    # The old type filter sees enclosing names and formal parameters.
    # A let inside a branch can source or sink a write too. Extend that
    # decision only with a complete proof of overlap or disjointness.
    original = bool(reads & writes)
    if not original and not (local_alias and saw_read and saw_write):
        return False
    effects = vector_origins.analyze(emitter,loop)
    if effects is None:
        return original
    if effects.reads & effects.writes:
        return True
    # The proof identifies stable read sites even when both handles
    # were introduced inside the loop. Marking those sites as persistent
    # observations would pin old payloads across later outer overwrites.
    return effects.sites


def emit_loop(emitter, stmts, pos):
    """Use existing lexical unwind machinery including break and return."""
    s=stmts[pos]
    # True selects lexical cleanup. False keeps existing lowering.
    # Only a nonempty set grants a checked view at those exact AST sites.
    choice=plan(emitter,s)
    parent=getattr(emitter,'reader_blocks',())
    emitter.reader_blocks=reader_paths.select(emitter,s,choice,plan)
    scoped=choice is True
    previous=emitter.stable_reads
    if isinstance(choice,set):
        emitter.stable_reads=choice
    emitter.loop+=1
    emitter.loop_regions.append(emitter.region)
    emitter.loop_blocks.append(len(emitter.cleanup_frames))
    lines=['for (;;) {']
    cleanup=''
    if scoped:
        region=emitter.fresh()
        emitter.region+=1
        emitter.arenas.append(region)
        lines.append(f'Region {region};lt_arena_begin(&{region}); /* iteration scope */')
        cleanup=f'lt_arena_end(&{region});'
    t,e,pre=emitter.expr(s[1])
    emitter.need(t,'bool')
    saved=emitter.facts.guard
    emitter.facts.enter_loop(stmts,pos)
    stop=f'if (!({e})) break;'
    if scoped:
        stop=f'if (!({e})) {{ {cleanup} break; }}'
    lines.extend(pre)
    lines.extend([stop,reader_paths.emit(emitter,s[2])])
    if scoped:
        lines.append(cleanup)
        emitter.arenas.pop()
        emitter.region-=1
    lines.append('}')
    emitter.loop_regions.pop()
    emitter.loop_blocks.pop()
    emitter.loop-=1
    emitter.reader_blocks=parent
    emitter.stable_reads=previous
    emitter.facts.guard=saved
    return lines
