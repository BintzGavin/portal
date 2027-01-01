"""Refine an already eligible iteration. Unknowns retain its lexical arena.

Only immutable fresh handles and their immutable copies have identities.
A read without a persistent observation also requires an unchanged source
object throughout the iteration and the original no-escape checks.
"""

# Synchronous operations with no temporary region allocations or callbacks.
# In particular, map keys, text conversion, concatenation, destructive reads
# and collection constructors are not on this list.
_PURE = frozenset("""
len byte find_byte eq cmp valid_utf8 slice is_ok value error
length same_vec map_length map_find print print_i64 eprint
""".split())


def remember(emitter, statement, symbol):
    """After validation, before the new binding hides its initializer."""
    _, binding, _, typ, expr = statement
    if binding != 'let' or not typ.startswith('vec<'):
        return
    if expr[:2] == ('gcall', 'vec_reuse'):
        emitter.origins[symbol] = symbol
    elif expr[0] == 'name':
        source = emitter.lookup(expr[1])[2]
        if source in emitter.origins:
            emitter.origins[symbol] = emitter.origins[source]


class _Unknown(Exception):
    pass


def _origin(expr, env):
    return env.get(expr[1]) if expr[0] == 'name' else None


class _Effects:
    def __init__(self, emitter):
        self.emitter = emitter
        self.reads = set()
        self.writes = set()
        self.sites = set()
        self.active = set()
        # Limit codegen cost on recursive or heavily shared call graphs.
        self.remaining = 4096

    def visit(self, node, env):
        self.remaining -= 1
        if self.remaining < 0:
            raise _Unknown
        tag = node[0]
        if tag in ('num','float','bool','str','name','break','continue'):
            return
        if tag == 'def':
            self.visit(node[4], env)
            # Every declaration hides the previous spelling, including a
            # mutable binding or a non-vector. Only immutable copies propagate.
            env[node[2]] = _origin(node[4], env) if node[1]=='let' else None
        elif tag == 'set':
            # Only 'var' can be assigned. Its origin is always unknown.
            if env.get(node[1]) is not None:
                raise _Unknown
            self.visit(node[2], env)
        elif tag == 'set_field':
            self.visit(node[3], env)
        elif tag == 'if':
            self.visit(node[1], env)
            for block in node[2:]:
                self.block(block, env.copy())
        elif tag in ('expr','return','field'):
            if node[1] is not None:
                self.visit(node[1], env)
        elif tag in ('un','bin'):
            for sub in node[2:]:
                self.visit(sub, env)
        elif tag == 'call':
            self.call(node[1], node[2], node, env)
        else:
            # Nested loops and explicit arenas keep their original boundaries.
            raise _Unknown

    def block(self, body, env):
        for stmt in body:
            self.visit(stmt, env)

    def call(self, name, args, node, env):
        for arg in args:
            self.visit(arg, env)
        em = self.emitter
        if name in em.foreign:
            raise _Unknown
        if name in em.function_bodies:
            if name in self.active or len(self.active) >= 24:
                raise _Unknown
            # Revisit every call site with actual origins. Reusing a summary
            # keyed only by function name would miss a second aliased call.
            params = em.iteration_params[name]
            if len(params) != len(args):
                raise _Unknown
            actuals = {p:_origin(x, env) for p,x in zip(params,args)}
            self.active.add(name)
            self.block(em.function_bodies[name], actuals)
            self.active.remove(name)
        elif name in em.records:
            # The original eligibility pass has verified this is plain data.
            return
        elif name in ('get','try_get','set'):
            obj = _origin(args[0], env) if args else None
            if obj is None:
                raise _Unknown
            if name == 'set':
                self.writes.add(obj)
            else:
                # A separately compiled callee could still leave an observer
                # in the enclosing arena. Only change reads emitted here.
                if self.active:
                    raise _Unknown
                self.reads.add(obj)
                self.sites.add(id(node))
        elif name not in _PURE:
            raise _Unknown


def analyze(emitter, loop):
    """Return the per-object effects after the original safety checks.

    None means incomplete information. A conflict is positive evidence even
    when the old type filter missed a branch-local immutable alias.
    """
    env = {n:emitter.origins.get(info[2])
           for frame in emitter.scope for n,info in frame.items()}
    effects = _Effects(emitter)
    try:
        effects.visit(loop[1], env)
        effects.block(loop[2], env)
    except (_Unknown, RecursionError):
        return None
    if not effects.reads or not effects.writes:
        return None
    return effects
