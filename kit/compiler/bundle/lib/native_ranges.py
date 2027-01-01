"""Local integer facts for native expression lowering after name/type resolution.

No speculation, rewriting of guards, or reordering of expressions. Unknown
ranges retain the ordinary checked operation. Keys are emitted C bindings.
"""
MIN, MAX = -(1 << 63), (1 << 63) - 1
ANY = MIN, MAX


def affine(e):
    """Recognize a source variable plus a nonnegative integer offset."""
    if e[0] == 'name':
        return e[1], 0
    if (e[:2] == ('bin', '+') and e[2][0] == 'name'
            and e[3][0] == 'num' and int(e[3][1]) <= MAX):
        return e[2][1], int(e[3][1])
    return None


def assigns(node, name):
    # Overestimate writes even in nested blocks and under shadowing.
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, (tuple, list)):
            if len(item) >= 2 and item[0] == 'set' and item[1] == name:
                return True
            stack.extend(item)
    return False


def nonnegative_start(stmts, pos, name):
    for i in range(pos - 1, -1, -1):
        stmt = stmts[i]
        if stmt[0] == 'def' and stmt[2] == name:
            return stmt[3] == 'i64' and stmt[4][0] == 'num'
        if stmt[0] == 'set' and stmt[1] == name:
            return stmt[2][0] == 'num'
        if assigns(stmt, name):
            break
    return False


class Facts:
    def __init__(self, emitter):
        self.emitter = emitter
        self.locals = {}
        self.guard = None

    def bounds(self, e, depth=0):
        if depth > 12:
            return ANY
        if e[0] == 'num':
            n = int(e[1])
            return (n,n) if n <= MAX else ANY
        if e[0] == 'name':
            key = self.emitter.lookup(e[1])[2]
            if self.guard and self.guard[0] == key:
                return 0, MAX - self.guard[2]
            return self.locals.get(key, ANY)
        if e[0] == 'call':
            if e[1] == 'byte':
                return 0, 255
            if e[1] == 'len':
                return 0, MAX
        if e[0] == 'bin' and e[1] in ('+', '-', '*'):
            a,b = self.bounds(e[2], depth+1)
            c,d = self.bounds(e[3], depth+1)
            if e[1] == '+':
                lo,hi = a+c,b+d
            elif e[1] == '-':
                lo,hi = a-d,b-c
            else:
                products = (a*c, a*d, b*c, b*d)
                lo,hi = min(products),max(products)
            if MIN <= lo <= hi <= MAX:
                return lo,hi
        return ANY

    def enter_loop(self, stmts, pos):
        # The guard has already been emitted with its original checks.
        # Do not carry a mutable index across an unrecognized inner loop.
        self.guard = None
        _,test,body = stmts[pos]
        if test[0] != 'bin' or test[1] not in ('<','<='):
            return
        rhs = test[3]
        if rhs[:2] != ('call','len') or len(rhs[2]) != 1 or rhs[2][0][0] != 'name':
            return
        index = affine(test[2])
        if index is None:
            return
        name,limit = index
        t,mutable,span,_ = self.emitter.lookup(rhs[2][0][1])
        if t != 'str' or mutable or not nonnegative_start(stmts, pos, name):
            return
        # Require a single monotone update at the very end. Break and return
        # paths do not reach a subsequent iteration. A continue can skip the
        # update; retain ordinary checks for that loop rather than assume it.
        pending = [body]
        while pending:
            node = pending.pop()
            if isinstance(node, (tuple, list)):
                if node and node[0] == 'continue':
                    return
                pending.extend(node)
        # No indirect scalar writes.
        if not body or body[-1][:2] != ('set',name) or assigns(body[:-1],name):
            return
        step = affine(body[-1][2])
        if step is None or step[0] != name:
            return
        limit += int(test[1] == '<')
        if 0 < limit <= MAX:
            self.guard = self.emitter.lookup(name)[2],span,limit

    def covers(self, args):
        if self.guard is None or args[0][0] != 'name':
            return False
        idx = affine(args[1])
        if idx is None:
            return False
        key,span,limit = self.guard
        return (self.emitter.lookup(args[0][1])[2] == span
                and self.emitter.lookup(idx[0])[2] == key and idx[1] < limit)
