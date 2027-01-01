"""Place ordinary lexical cleanup on paths with replaceable reads.

This pass only estimates where lifetime shortening helps. A separate
escape check over the complete candidate block must approve each placement.
Reads still go through the usual observer, including through named calls.
"""
from collections import defaultdict
import map_storage
import int_map_codegen
import vector_edits


class _Unknown(Exception):
    pass


class _Paths:
    def __init__(self,em):
        self.em=em
        self.context={}
        self.reads=defaultdict(set)
        self.writes=set()
        self.active=set()
        self.fuel=4096

    def block(self,body,types,bindings,caller=None):
        # In the caller each branch has a distinct lexical environment.
        # In a callee attribute the operation to its visible call site.
        block=caller if caller is not None else id(body)
        if caller is None:self.context[block]=(body,types.copy())
        for stmt in body:
            self.visit(stmt,types,bindings,block)
            if stmt[0]=='def':
                _,kind,name,t,rhs=stmt
                types[name]=t
                bindings[name]=bindings.get(rhs[1]) if kind=='let' and rhs[0]=='name' else None

    def visit(self,node,types,bindings,block):
        self.fuel-=1
        if self.fuel<0:raise _Unknown
        tag=node[0]
        if tag in ('num','bool','float','str','name','break','continue'):return
        if tag in ('def','set','set_field','return','expr','field'):
            if node[-1] is not None:
                self.visit(node[1] if tag=='field' else node[-1],types,bindings,block)
            return
        if tag=='if':
            self.visit(node[1],types,bindings,block)
            for body in node[2:]:
                self.block(body,types.copy(),bindings.copy(),block if self.active else None)
            return
        if tag in ('arena','while'):
            # Preserve manual boundaries. Nested loops plan independently.
            return
        if tag in ('bin','un','gcall'):
            for part in (node[3] if tag=='gcall' else node[2:]):
                self.visit(part,types,bindings,block)
            return
        if tag!='call':raise _Unknown
        _,target,args=node
        for arg in args:self.visit(arg,types,bindings,block)
        def origin(arg):
            return bindings.get(arg[1]) if arg[0]=='name' else None
        if target in self.em.function_bodies:
            if target in self.active or len(self.active)>=24:raise _Unknown
            if not hasattr(self.em,'iteration_params'):
                self.em.iteration_params={n:dict(p) for n,p,_,_ in self.em.fs}
            params=self.em.iteration_params[target]
            if len(args)!=len(params):raise _Unknown
            self.active.add(target)
            self.block(self.em.function_bodies[target],params.copy(),
                       {p:origin(a) for p,a in zip(params,args)},block)
            self.active.remove(target)
            return
        op=vector_edits.QUALIFIED.get(target,target)
        if op not in ('map_find','map_store','map_erase','get','try_get','try_pop','set'):return
        root=origin(args[0]) if args else None
        if root is None:
            return
        if op in ('map_find','get','try_get','try_pop'):
            self.reads[block].add(root)
        if op in ('map_store','map_erase','set','try_pop'):
            self.writes.add(root)


def select(em,loop,previous,proof):
    """Retain previous lowering on uncertainty. Never authorize a view."""
    # Never replace established vector cleanup or proven views.
    if em.debug or previous is not False:return ()
    types={k:v[0] for frame in em.scope for k,v in frame.items()}
    roots={k:k for k,t in types.items()
           if (t.startswith('map<') and map_storage.fields(em,t[4:-1]))
           or (int_map_codegen.integer(t) and map_storage.fields(em,int_map_codegen.value(t)))
           or (t.startswith('vec<') and t[4:-1] in em.reuse)}
    if not roots:return ()
    paths=_Paths(em)
    try:
        paths.visit(loop[1],types,roots,0)
        if paths.reads:return ()
        paths.block(loop[2],types,roots)
        sites={b for b,r in paths.reads.items() if r & paths.writes}
        if not sites:return ()
        if id(loop[2]) in sites:sites={id(loop[2])}
        for site in sites:
            body,outer=paths.context[site]
            if not proof(em,body,outer):return ()
        return sites
    except (_Unknown,RecursionError):
        return ()


def emit(em,body):
    if id(body) not in getattr(em,'reader_blocks',()):return em.block(body)
    name=em.fresh()
    previous=em.reader_blocks
    em.reader_blocks=()
    em.region+=1
    em.arenas.append(name)
    try:
        code=em.block(body)
    finally:
        em.arenas.pop()
        em.region-=1
        em.reader_blocks=previous
    return f'{{Region {name};lt_arena_begin(&{name}); /* reader scope */\n{code}\nlt_arena_end(&{name});}}'
