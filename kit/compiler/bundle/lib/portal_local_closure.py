"""Explicit plain-value closure conversion candidate; never automatically selected.

The checked source-level branch graph stays conservative for effects and worker
checking. In native output each branch is an independently typed invoke thunk.
The original region DAG owns and copies capture data; no integer tags are emitted.
"""
from portal_types import P
from portal_callable_widths import CALLABLE_SCALARS
import portal_core

class LocalEmit(portal_core.Emit):
    def __init__(self,*args,**kw):
        self.initial_types=portal_core.TYPES.copy()
        self.lowered_program=args[0] if args else kw['program']
        super().__init__(*args,**kw)
        self.local_sigs={}
        # Only the by-value call boundary can carry Result. Environment
        # capture slots still have no result encoding.
        self.local_results=set()
        self.local_makes={}
        self.local_thunks={}
        self.local_dispatch={}
        self.local_current=None
        if self.foreign or self.opaque_resources:
            if not getattr(self,'prepared',False) or not self.foreign or self.foreign!=self.local_foreign:
                raise portal_core.Error('graph native calls require an explicit static preparation receipt')
            if any('close' in x for x in self.opaque_resources.values()):
                raise portal_core.Error('retained native callback ABI unavailable in graph-v1')
        for n,m in self.records.items():
            if not n.startswith(P+'sig_'):continue
            if m!={P+'tag':'i64',P+'env':P+'env'}:raise portal_core.Error('unexpected callable record')
            params,result=self.sig[n+'_call']
            for t in [*params[1:],result]:
                wrapped=t.startswith('result<') and t.endswith('>')
                payload=t[7:-1] if wrapped else t
                vector=wrapped and payload.startswith('vec<') and payload.endswith('>')
                if not self.local_plain_value(payload[4:-1] if vector else payload):
                    raise portal_core.Error('graph callback requires plain values or a result wrapping a plain value or vector of plain values')
                if wrapped:self.local_results.add(payload)
            self.local_sigs[n]=(params[1:],result)
        for n,p,r,b in self.fs:
            if n.startswith(P+'make_'):
                if any(not self.local_plain_value(t) for _,t in p):
                    raise portal_core.Error('local closure candidate requires immutable scalar/string or plain nominal record captures')
                ret=b[-1]
                if ret[0]!='return' or ret[1][0]!='call' or ret[1][1]!=r or ret[1][2][0][0]!='num':
                    raise portal_core.Error('unexpected callable constructor')
                key=(r,int(ret[1][2][0][1]))
                if key in self.local_makes.values():raise portal_core.Error('duplicate closure variant')
                self.local_makes[n]=key
            if n.endswith('_call') and n[:-5] in self.local_sigs:
                sig=n[:-5]
                self.local_dispatch[n]=sig
                for branch in b[:-2]:
                    if branch[0]!='if' or branch[1][0]!='bin' or branch[1][1]!='==' or branch[1][3][0]!='num':
                        raise portal_core.Error('unexpected closure branch')
                    i=int(branch[1][3][1]);key=(sig,i)
                    self.local_thunks[key]=(p,r,branch[2])
        if set(self.local_makes.values())!=set(self.local_thunks):
            raise portal_core.Error('closure constructor / invoke mismatch')
    def local_plain_value(self,t,stack=()):
        # Exactly the immutable scalar/nominal product subset. Capturing a
        # callable (directly or nested in a record) would require re-encoding
        # the native invoke pointer, not the checked IR's integer tag. Keep
        # those and owned/borrowed collection/native forms outside this pilot.
        if t in self.payload_enums:return False
        if t in CALLABLE_SCALARS or t in self.enums:return True
        if t.startswith(P+'sig_') or t in self.native_records or t in stack:return False
        return t in self.records and all(self.local_plain_value(ft,stack+(t,)) for ft in self.records[t].values())
    def local_record_order(self):
        # Typed frontend records put abstract callable IR tag/env shapes first.
        # Native pointer declarations mention the real argument/result C
        # types, so lower the full record declaration graph in dependency order.
        # Retain existing order unless a dependency requires moving a type.
        done=set();visiting=set();ordered=[]
        def visit(n):
            if n in done or n in self.native_records:return
            if n in visiting:raise portal_core.Error('cyclic native record declaration dependency: '+n)
            visiting.add(n)
            if n in self.local_sigs:
                args,r=self.local_sigs[n]
                deps=[*args,r]
            else:deps=self.records[n].values()
            for t in deps:
                if t in self.records:visit(t)
            visiting.remove(n);done.add(n);ordered.append(n)
        for n in self.records:visit(n)
        return [(n,self.records[n]) for n in ordered]
    def local_name(self,key):return 'pc_invoke_'+key[0]+'_'+str(key[1])
    def local_record_decl(self,n):
        if n not in self.local_sigs:return None
        args,r=self.local_sigs[n];ty=portal_core.TYPES
        return 'typedef struct {'+ty[r]+' (*m_'+P+'invoke)(PCNode *'+''.join(','+ty[t] for t in args)+');PCNode *m_'+P+'env;} '+ty[n]+';'
    def local_thunk_sig(self,key):
        p,r,_=self.local_thunks[key];ty=portal_core.TYPES
        return 'static '+ty[r]+' '+self.local_name(key)+'(PCNode *a_pc_env'+''.join(','+ty[t]+' a_'+n for n,t in p[1:])+')'
    def local_constructor(self,n,a):
        if self.local_current not in self.local_makes or n not in self.local_sigs:return None
        key=self.local_makes[self.local_current]
        if n!=key[0] or a[0]!=('num',str(key[1])):raise portal_core.Error('unexpected closure constructor argument')
        t,v,pre=self.materialize(self.expr(a[1]));self.need(t,P+'env')
        return n,'(('+portal_core.TYPES[n]+'){'+self.local_name(key)+','+v+'})',pre
    def local_variant(self,key):
        tp,tr,branch=self.local_thunks[key]
        sig=key[0];fp=tp[0][0]
        self.scope=[{x:(t,False,'a_'+x,0) for x,t in tp}]
        self.ret=tr
        code=self.block(branch,False)
        prefix=portal_core.TYPES[sig]+' a_'+fp+'={NULL,a_pc_env};'
        return self.local_thunk_sig(key)+'{'+prefix+code+'}'
    def local_body(self,f,checked):
        n,p,r,_=f
        if self.local_partition and n in self.local_makes:
            # The thunk is emitted immediately before its constructor, in the
            # same object; its address never needs an externally linked symbol.
            key=self.local_makes[n]
            return self.local_variant(key)+'\n'+checked
        if n not in self.local_dispatch:return checked
        sig=self.local_dispatch[n];fp=p[0][0]
        body=self.sigc(f)+'{return a_'+fp+'.m_'+P+'invoke(a_'+fp+'.m_'+P+'env'+''.join(',a_'+x for x,_ in p[1:])+');}'
        if self.local_partition:return body
        return '\n'.join([self.local_variant(key) for key in self.local_thunks if key[0]==sig]+[body])
    def local_partition_body(self,f,body):
        # Only the core function itself has external object linkage. Static
        # thunk declarations remain private to the owning translation unit.
        sig=self.sigc(f)
        if sig not in body:raise portal_core.Error('missing partition function definition')
        return body.replace(sig,sig.removeprefix('static '),1)

    def compile(self, partition=False):
        self.__dict__.pop('link_view',None)
        self.closed_program=(type(self) is LocalEmit and not partition and not self.debug
                             and not self.policy_module and not self.foreign and not self.opaque_resources)
        checked=super().compile(partition)
        if not self.closed_program:
            return checked
        # Concrete source bodies have already passed type, worker and
        # ownership checks. Preserve all source metadata for effect reporting.
        records,functions=self.lowered_program
        if [f[0] for f in functions]!=[f[0] for f in self.fs]:
            return checked
        # Follow all symbol mentions, including callbacks passed by name.
        # Retain every lowered closure family as a unit (indirect dispatch).
        # A local name collision may retain extra code, which is safe.
        bodies=self.function_bodies
        live={'main'} | {n for n in bodies if n.startswith('__pc_')}
        pending=list(live)
        while pending:
            parts=[bodies[pending.pop()]]
            while parts:
                node=parts.pop()
                if isinstance(node,(tuple,list)):
                    parts.extend(node)
                elif isinstance(node,str) and node in bodies and node not in live:
                    live.add(node)
                    pending.append(node)
        if len(live)==len(bodies):
            return checked
        # Build independently from the original lowered IR. Never remove a
        # declaration from the checked object. Restore the global type table
        # even if conservative re-emission declines this representation.
        selected=[f for f in functions if f[0] in live]
        types=portal_core.TYPES
        saved=types.copy()
        try:
            types.clear()
            types.update(self.initial_types)
            view=LocalEmit((records,selected),diagnostics=self.diagnostics)
            view.closed_program=True
            compact=portal_core.Emit.compile(view)
            if view.faults!=self.faults or view.reuse!=self.reuse:
                return checked
            self.link_view=view
            return compact
        except portal_core.Error:
            return checked
        finally:
            types.clear()
            types.update(saved)
