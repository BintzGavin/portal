"""Scoped immutable typed nominal boxes; conditional C11 region promotion."""
import hashlib
from portal_types import split_type_app
import payload_enums

OPS=frozenset(('box_new','box_value'))
SCALARS=payload_enums.SCALARS
MARK='__m_enum_variant'
WRAPPERS=('__g_presence_','__g_array_')
WORKERS={'parallel_map','parallel_read_map','parallel_try_map'}

def is_box(t):
    return isinstance(t,str) and t.startswith('box<') and t.endswith('>')
def inner(t):return t[4:-1]
def unmark(t):return payload_enums.unmark(t) if payload_enums.is_payload(t) else t

def scan(program):
    records,functions=program
    types=[];targets=set();ops=set();generic=False;callable_value=False
    def add(t):
        if not isinstance(t,str):return
        t=unmark(t);types.append(t)
    for n,fields in records:
        generic|='<' in n
        for _,t in fields:add(t)
    for n,params,r,body in functions:
        generic|='<' in n
        for _,t in params:add(t)
        add(r);pending=list(body)
        while pending:
            x=pending.pop()
            if not isinstance(x,(tuple,list)):continue
            if isinstance(x,tuple) and x:
                tag=x[0]
                if tag=='def' and len(x)==5:add(x[3])
                if tag=='gcall' and len(x)==4:
                    ops.add(x[1]);add(x[2])
                    if x[1] in OPS:targets.add(x[2])
                if tag=='call' and len(x)==3:ops.add(x[1])
                if tag=='tcall':
                    generic=True
                    for t in x[2]:add(t)
                if tag=='pc_lambda':
                    callable_value=True
                    for _,t in x[2]:add(t)
                    add(x[3])
            pending.extend(y for y in x if isinstance(y,(tuple,list)))
    def collect(t):
        if is_box(t):
            targets.add(inner(t));return
        if t.startswith(WRAPPERS):
            for prefix in WRAPPERS:
                if t.startswith(prefix):collect(t[len(prefix):]);return
        if '<' in t and t.endswith('>'):
            for a in split_type_app(t)[1]:collect(a)
    for t in types:collect(t)
    return types,targets,ops,generic,callable_value

def active(program):
    ts,targets,ops,_,_=scan(program)
    # Existing user generic records named box are not opt-in typed boxes.
    if any(n.split('<',1)[0]=='box' for n,_ in program[0]):
        pending=[f[3] for f in program[1]]
        while pending:
            x=pending.pop()
            if isinstance(x,tuple) and len(x)>=2 and x[0]=='gcall' and x[1] in OPS:return True
            if isinstance(x,(tuple,list)):pending.extend(y for y in x if isinstance(y,(tuple,list)))
        return False
    return bool(targets)

def precheck(program,Error,*,signatures=None,native=False):
    if not active(program):return False
    ts,targets,ops,generic,callable_value=scan(program)
    if native:raise Error('typed boxes unavailable with native/retained bindings or policy')
    if any('<' in n for n,_ in program[0]):raise Error('typed box profile excludes generic record declarations')
    if callable_value or signatures:raise Error('typed box profile excludes first-class callable values')
    if ops&WORKERS:raise Error('typed box profile excludes named worker dispatch')
    if any(t.startswith(WRAPPERS) or any(x in t for x in WRAPPERS) for t in ts):
        raise Error('typed box profile excludes optional/frozen-array wrappers')
    if any(n in ('box','box_new','box_value') for n,_ in program[0]) or any(n.split('<',1)[0] in OPS for n,_,_,_ in program[1]):
        raise Error('typed box name collides with reserved box operation')
    if not targets:raise Error('box requires one concrete nominal target')
    return True

class Plan:
    """Concrete nominal box graph; only explicit box edges break layout cycles."""
    def __init__(self,program,Error):
        self.Error=Error
        records,_=program
        self.table=dict(records)
        if len(self.table)!=len(records):raise Error('duplicate nominal declaration')
        self.types,targets,_,_,_=scan(program)
        self.targets=tuple(sorted(targets))
        for t in self.targets:
            if t not in self.table or '<' in t or t.startswith(('__g_','__pc_')):
                raise Error('box target must be a concrete ordinary nominal record/enum: '+t)
        self.names={t:'LTBox_'+hashlib.sha256(t.encode()).hexdigest()[:24] for t in self.targets}
        if len(set(self.names.values()))!=len(self.names):raise Error('box nominal identity collision')
        # Inline graph checks independent of indirection graph.
        done=set();stack=set();self.order=[]
        def visit(n):
            if n in done:return
            if n in stack:raise Error('recursive inline nominal declaration requires explicit box: '+n)
            stack.add(n)
            for _,raw in self.table[n]:
                t=unmark(raw)
                if t in self.table:visit(t)
            stack.remove(n);done.add(n);self.order.append(n)
        for n,_ in records:visit(n)
        # Validate recursively through boxes only in this finite declaration graph.
        visited=set()
        def plain(t):
            if t in SCALARS or t==MARK:return
            if is_box(t):
                if not self.direct(t):raise Error('unknown box target '+t)
                plain(inner(t));return
            if t not in self.table or t.startswith(('__g_','__pc_')):
                raise Error('box target must contain only scalar/string/nominal/box fields: '+t)
            if t in visited:return
            visited.add(t)
            for _,raw in self.table[t]:plain(unmark(raw))
        for t in self.targets:plain(t)
        # The transitive wrapper guard must cover box-containing nominal names.
        self.affected=set()
        while True:
            more={n for n,fields in records if any(self.contains(unmark(t)) for _,t in fields)}-self.affected
            if not more:break
            self.affected.update(more)
        for _,fields in records:
            for _,raw in fields:
                if self.vector(unmark(raw)) or (self.checked_result(unmark(raw)) and self.vector(unmark(raw)[7:-1])):
                    raise Error('mutable box vectors cannot be nominal fields')
        self.vectors=set();self.maps=set();self.map_ranges=set();self.map_unordered=set()
        for _,fields in records:
            for _,raw in fields:
                if self.map(unmark(raw)) or (self.checked_result(unmark(raw)) and self.map(unmark(raw)[7:-1])):
                    raise Error('mutable box maps cannot be nominal fields')
        for t in self.types:self.guard(t)

    def direct(self,t):return is_box(t) and inner(t) in self.names
    def contains(self,t):
        if is_box(t) or t in self.affected:return True
        for prefix in WRAPPERS:
            if t.startswith(prefix):return self.contains(t[len(prefix):])
        if '<' in t and t.endswith('>'):
            return any(self.contains(a) for a in split_type_app(t)[1])
        return False
    def vector(self,t):
        return t.startswith('vec<') and t.endswith('>') and (self.direct(t[4:-1]) or t[4:-1] in self.affected)
    def vector_id(self,t):
        return hashlib.sha256(t.encode()).hexdigest()[:24]
    def vector_type(self,t):
        return 'LTBoxVector_'+self.vector_id(t)
    def vector_func(self,t,op):
        return 'lt_box_vec_'+op+'_'+self.vector_id(t)
    def register_vector(self,t,TYPES):
        if t not in self.vectors and any(self.vector_id(t)==self.vector_id(old) for old in self.vectors):raise self.Error("box vector nominal identity collision")
        self.vectors.add(t)
        TYPES[t]=self.vector_type(t)+' *'
        return t
    def map_element(self,t):
        for prefix in ('map<','__g_imap<'):
            if t.startswith(prefix) and t.endswith('>'):return t[len(prefix):-1]
        return None
    def map(self,t):
        e=self.map_element(t)
        return e is not None and (self.direct(e) or e in self.affected)
    def map_id(self,t):return hashlib.sha256(t.encode()).hexdigest()[:24]
    def map_type(self,t):return 'LTBoxMap_'+self.map_id(t)
    def map_entry(self,t):return 'LTBoxMapEntry_'+self.map_id(t)
    def map_func(self,t,op):return 'lt_box_map_'+op+'_'+self.map_id(t)
    def register_map(self,t,TYPES):
        if t not in self.maps and any(self.map_id(t)==self.map_id(old) for old in self.maps):raise self.Error('box map nominal identity collision')
        self.maps.add(t);TYPES[t]=self.map_type(t)+' *';return t
    def checked_result(self,t):
        if not (t.startswith('result<') and t.endswith('>')):return False
        payload=t[7:-1]
        return self.direct(payload) or payload in self.affected or self.vector(payload) or self.map(payload)
    def result_name(self,t):
        payload=t[7:-1]
        if self.vector(payload):return 'Result___box_vec_'+self.vector_id(payload)
        if self.map(payload):return 'Result___box_map_'+self.map_id(payload)
        return 'Result___box_'+self.names[inner(payload)] if self.direct(payload) else 'Result_'+payload
    def guard(self,t):
        if self.direct(t) or t in self.affected or self.vector(t) or self.map(t) or self.checked_result(t):return
        if self.contains(t):raise self.Error('box-containing wrapper or collection is not supported: '+t)
    def register(self,TYPES):
        for t,n in self.names.items():
            k='box<'+t+'>'
            if k in TYPES:raise self.Error('duplicate internal box type '+k)
            TYPES[k]=n+' *'
    def ordered(self,records):
        table=dict(records)
        return [(n,table[n]) for n in self.order]
    def layout(self,em):
        return [(n,em.records.get(n)) for n in self.order if n in em.records or n in em.payload_enums]
    def typedefs(self):return ['typedef struct '+n+' '+n+';' for n in self.names.values()]
    def func(self,t,kind):return 'lt_box_'+kind+'_'+self.names[t]
    def return_copy(self,t,v,dest):
        return [f'{v}={self.func(inner(t),"promote")}({dest},{v});']
    def lower(self,em,op,t,a,TYPES,Error):
        bt='box<'+t+'>'
        if not self.direct(bt):raise Error('box requires a known concrete nominal target')
        if len(a)!=1:raise Error(op+' expects one argument')
        at,v,p=em.materialize(em.expr(a[0]))
        em.need(at,t if op=='box_new' else bt)
        rt=bt if op=='box_new' else t
        return rt,self.func(t,'new' if op=='box_new' else 'value')+'('+v+')',p
    def copy_value(self,em,t,v,dest,q,symbol):
        if t=='str':return [f'{v}=lt_copy_in({dest},{v});']
        if self.direct(t):return [f'{v}={self.func(inner(t),"ref")}({dest},{v},{q});']
        if t in SCALARS or (t in em.enums and t not in em.payload_enums):return []
        if t in em.payload_enums:
            lines=['switch('+v+'.tag){']
            for var,pt in em.payload_enums[t].items():
                lines.append('case '+symbol(t,var)+':')
                if pt is not None:lines.extend(self.copy_value(em,pt,v+'.data.v_'+var,dest,q,symbol))
                lines.append('break;')
            lines.extend(['default: lt_panic("invalid boxed enum tag");','}'])
            return lines
        if t in em.records and t not in em.native_records:
            return [line for name,ft in em.records[t].items() for line in self.copy_value(em,ft,v+'.m_'+name,dest,q,symbol)]
        raise self.Error('invalid box copy field '+t)
    def emit(self,em,TYPES,symbol):
        # Only compiler-created typed box pointers may enter this runtime.
        c=[RUNTIME]
        for t,n in self.names.items():
            c.append('struct '+n+' { LTBoxHead head; '+TYPES[t]+' value; };')
        for t,n in self.names.items():
            c.append(f'static {n} *{self.func(t,"ref")}(Region *dest,{n} *p,LTBoxQueue *q);')
            c.append(f'static void {self.func(t,"visit")}(LTBoxHead *h,Region *dest,LTBoxQueue *q);')
        for t,n in self.names.items():
            v=self.func(t,'visit');r=self.func(t,'ref');p=self.func(t,'promote');ctor=self.func(t,'new');get=self.func(t,'value')
            body=''.join(self.copy_value(em,t,'b->value','dest','q',symbol))
            c.append(f'static void {v}(LTBoxHead *h,Region *dest,LTBoxQueue *q){{{n} *b=({n}*)h;{body}}}')
            c.append(f'''static {n} *{r}(Region *dest,{n} *p,LTBoxQueue *q){{
 if(!p||!lt_box_active(dest))lt_panic("invalid box promotion");
 for(;;){{
  lt_box_verify(&p->head);
  if(lt_box_ancestor(p->head.owner,dest))return p;
  if(!lt_box_ancestor(dest,p->head.owner))lt_panic("unrelated box owner");
  if(!p->head.forward)break;
  LTBoxHead *next=p->head.forward;lt_box_verify(next);
  if(next->owner==p->head.owner||!lt_box_ancestor(next->owner,p->head.owner))lt_panic("invalid box forwarding");
  p=({n}*)next;
 }}
 {n} *b=lt_alloc_in(dest,sizeof(*b));
 b->head=(LTBoxHead){{.owner=dest,.visit={v}}};b->value=p->value;
 p->head.forward=&b->head;lt_box_enqueue(q,&b->head);return b;
}}''')
            c.append(f'''static {n} *{p}(Region *dest,{n} *value){{
 LTBoxQueue q={{0}};{n} *b={r}(dest,value,&q);lt_box_drain(&q,dest);return b;
}}
static {n} *{ctor}({TYPES[t]} value){{
 {n} *b=lt_alloc(sizeof(*b));b->head=(LTBoxHead){{.owner=lt_region,.visit={v}}};b->value=value;
 LTBoxQueue q={{0}};lt_box_enqueue(&q,&b->head);lt_box_drain(&q,lt_region);return b;
}}
static {TYPES[t]} {get}({n} *b){{
 if(!b)lt_panic("null box");lt_box_verify(&b->head);return b->value;
}}''')
        return c

RUNTIME=r'''
typedef struct LTBoxHead LTBoxHead;
typedef struct {LTBoxHead *first,*last;} LTBoxQueue;
struct LTBoxHead {
 Region *owner;
 LTBoxHead *forward,*pending;
 void (*visit)(LTBoxHead*,Region*,LTBoxQueue*);
 bool queued;
};
static bool lt_box_ancestor(Region *maybe,Region *child){
 for(;child;child=child->parent)if(child==maybe)return true;return false;
}
static bool lt_box_active(Region *r){return r&&lt_box_ancestor(r,lt_region);}
static void lt_box_verify(LTBoxHead *h){
 // BoxHead is the first member of a dedicated typed allocation from lt_alloc.
 // There is no language path to forge this pointer or cast another allocation.
 if(!h||!lt_box_active(h->owner)||!h->visit||((Block*)h-1)->h.owner!=h->owner)
  lt_panic("invalid box owner");
}
static void lt_box_enqueue(LTBoxQueue *q,LTBoxHead *h){
 if(h->queued||h->pending)lt_panic("duplicate box promotion task");
 h->queued=true;
 if(q->last)q->last->pending=h;else q->first=h;
 q->last=h;
}
static void lt_box_drain(LTBoxQueue *q,Region *dest){
 while(q->first){
  LTBoxHead *h=q->first;q->first=h->pending;if(!q->first)q->last=NULL;
  h->pending=NULL;h->queued=false;lt_box_verify(h);
  if(h->owner!=dest)lt_panic("box copy task owner");
  h->visit(h,dest,q);
 }
}
'''
