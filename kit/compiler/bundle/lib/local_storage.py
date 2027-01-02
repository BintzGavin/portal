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


class _NamedNoescape:
    """Conservative per-candidate proof over the already resolved native AST.

    We prove one ordinary named helper parameter at a time. No transfer,
    alias, return, capture, callback/native call, deferred use or unknown
    operation is authorized. A nested named call needs its own proof.
    The existing direct-use proof is unchanged and is tried first.
    """
    _RETURNS = frozenset({
        'void','i64','bool','f64','str',
        'result<i64>','result<bool>','result<f64>','result<str>',
    })

    def __init__(self, emitter, typ, allowed):
        self.emitter=emitter
        self.typ=typ
        self.allowed=allowed
        self.params=None
        self.active=set()
        self.memo={}
        self.fuel=4096
        self.calls_left=32

    def charge(self):
        self.fuel-=1
        return self.fuel>=0

    def shadow_names(self, body, blocked):
        # A local spelling, even in an unrelated branch, conservatively
        # prevents treating that spelling as a resolved named callee.
        names=set(blocked);pending=list(body)
        while pending:
            if not self.charge():return None
            node=pending.pop()
            if isinstance(node,list):
                pending.extend(node)
            elif isinstance(node,tuple) and node:
                if node[0] in ('match','defer','lambda','pc_lambda'):
                    return None
                if node[0]=='def':names.add(node[2])
                pending.extend(node)
        return names

    def parameter(self, target, index):
        key=(target,index)
        if key in self.memo:return self.memo[key]
        if key in self.active or len(self.active)>=8 or self.calls_left<=0:return False
        self.calls_left-=1
        em=self.emitter
        if (target.startswith(('__pc_','__g_')) or target in em.foreign
                or target not in em.function_bodies):
            return False
        sig=em.sig.get(target)
        if sig is None or sig[1] not in self._RETURNS:
            return False
        # The specialized emitter's function inventory is fixed before C
        # lowering. Resolve it only when an actual eligible named target is
        # first encountered; obvious nonhelper operations never scan it.
        # Share this index only within the same emitter/source inventory;
        # no proof result, fuel, recursion stack or persistent cache is shared.
        if self.params is None:
            cached=getattr(em,'_local_noescape_params',None)
            if cached is None or cached[0] is not em.fs:
                cached=(em.fs,{n:tuple(params) for n,params,_,_ in em.fs})
                em._local_noescape_params=cached
            self.params=cached[1]
        params=self.params.get(target)
        if params is None or index>=len(params) or params[index][1]!=self.typ:
            return False
        self.active.add(key)
        try:
            result=self.scan(em.function_bodies[target],params[index][0],{n for n,_ in params})
        finally:
            self.active.remove(key)
        self.memo[key]=result
        return result

    def scan(self, body, name, blocked):
        shadows=self.shadow_names(body,blocked|{name})
        if shadows is None:return False
        pending=list(body)
        em=self.emitter
        while pending:
            if not self.charge():return False
            node=pending.pop()
            if isinstance(node,list):
                pending.extend(node)
            elif isinstance(node,tuple) and node:
                tag=node[0]
                if tag=='name' and node[1]==name:return False
                if tag=='def' and node[2]==name:return False
                if tag in ('set','set_field') and node[1]==name:return False
                if tag=='call':
                    target,args=node[1:]
                    if target==name:return False
                    direct=[i for i,a in enumerate(args) if a[:2]==('name',name)]
                    if direct:
                        # A second occurrence, including one inside another
                        # arg expression, must pass the normal scan or fail.
                        if len(direct)!=1 or target in shadows:return False
                        index=direct[0]
                        intrinsic=(index==0 and target in self.allowed
                                   and target not in em.function_bodies
                                   and target not in em.foreign)
                        if not intrinsic and not self.parameter(target,index):return False
                        pending.extend(a for i,a in enumerate(args) if i!=index)
                        continue
                pending.extend(node)
        return True


def _local_uses_with_named(emitter, stmts, pos, name, typ, allowed):
    proof=_NamedNoescape(emitter,typ,allowed)
    blocked={key for frame in emitter.scope for key in frame}
    return proof.scan(stmts[pos+1:],name,blocked)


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
        if not _local_uses_with_named(emitter,stmts,pos,name,t,allowed):
            return code
    emitter.local_slots += 1
    data,header = key+'_inline',key+'_header'
    prelude.extend([f'{elem} {data}[{capacity}];',
                 f'{ctype} {header}={{.p={data},.c={capacity},.owner=lt_region,.scratch=true}};'])
    return '&'+header
