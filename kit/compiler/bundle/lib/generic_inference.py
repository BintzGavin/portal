"""Conservative argument-only generic inference before normal checked lowering.

This only selects the existing explicit specialization. It never rewrites an
argument, coerces values, consults a return context or replaces the real checker.
"""
from portal_types import split_type_app
import payload_enums
import source_locations as hints

_NUMERIC={'i8','i16','i32','i64','u8','u16','u32','u64','f32','f64'}
_LITERAL={'num':'i64','float':'f64','str':'str','bool':'bool'}
_WRAPPERS=('__g_array_','__g_presence_')

class ArgumentInference:
    def __init__(self,records,ordinary,builtins,templates,returns,subst,Error,*,signatures=None,record_templates=None,box_profile=False):
        self.box_profile=box_profile
        self.records={n:dict(m) for n,m in records}
        self.functions={n:r for n,_,r,_ in ordinary}
        self.builtins=builtins
        self.templates=templates
        self.returns=returns
        self.subst=subst
        self.Error=Error
        self.signatures=signatures if signatures is not None else {}
        self.record_templates=record_templates if record_templates is not None else {}

    def parts(self,t):
        for prefix in _WRAPPERS:
            if t.startswith(prefix):return prefix,(t[len(prefix):],)
        if t in self.signatures:
            args,r=self.signatures[t]
            return '__pc_signature',(*args,r)
        return split_type_app(t)

    def has_parameter(self,t,params):
        if t in params:return True
        _,parts=self.parts(t)
        return any(self.has_parameter(p,params) for p in parts)

    def evidence(self,name,context,reason,detail):
        # Bounded, source-type-only evidence. Never probe additional arguments
        # after a failure and never present an unprobed expression as unknown.
        limit=16;truncated=False
        def text(t):
            nonlocal truncated
            if t is not None and len(t)>512:
                truncated=True;return t[:512]+'…'
            return t
        def bounded(items):
            nonlocal truncated
            if len(items)>limit:truncated=True
            return items[:limit]
        display_budget=256
        def readable(t,depth=0):
            nonlocal truncated,display_budget
            if t is None:return None
            if depth>32 or display_budget<=0:
                truncated=True;return text(t)
            display_budget-=1
            if t in self.signatures:
                args,r=self.signatures[t]
                return text('fn('+','.join(readable(x,depth+1) for x in bounded(args))+(',…' if len(args)>limit else '')+')->'+readable(r,depth+1))
            if t.startswith('__g_array_'):return text(readable(t[len('__g_array_'):],depth+1)+'[]')
            if t.startswith('__g_presence_'):return text(readable(t[len('__g_presence_'):],depth+1)+'?')
            if t.startswith('__g_imap<') and t.endswith('>'):return text('map<i64,'+readable(t[len('__g_imap<'):-1],depth+1)+'>')
            if '<' in t:
                n,args=split_type_app(t)
                return text(n+'<'+','.join(readable(x,depth+1) for x in bounded(args))+(',…' if len(args)>limit else '')+'>')
            return text(t)
        def typed(t,key='type'):
            result={key:text(t)}
            human=readable(t)
            if human!=result[key]:result['displayType' if key=='type' else key+'Display']=human
            return result
        parameters,function,count,observed,origins,bindings,enclosing=context
        formal=function[1]
        packet={'schema':'portal.generic-inference/1','reason':reason,
                'callee':text(hints.call_signature(name,[],None)['name']),
                'resolvedCallee':text(str(name)),
                'typeParameterCount':len(parameters),'typeParameters':[text(p) for p in bounded(parameters)],
                'parameterCount':len(formal),
                'parameters':[{'name':text(n),**typed(t)} for n,t in bounded(formal)],
                **typed(function[2],'returnType'),'actualArgumentCount':count,
                'arguments':[],'bindings':[],
                'enclosingTypeArguments':[{'parameter':text(p),**typed(t)} for p,t in bounded(list(enclosing.items()))]}
        for i in range(1,min(count,limit)+1):
            status,t=observed.get(i,('unchecked',None))
            packet['arguments'].append({'index':i,'status':status,**typed(t)})
        if count>limit:truncated=True
        bound=[p for p in parameters if p in bindings]
        packet['bindings']=[{'parameter':text(p),**typed(bindings[p]),'argument':origins[p]} for p in bounded(bound)]
        for key,value in detail.items():
            if key in ('formalType','priorType','actualType'):packet.update(typed(value,key))
            elif isinstance(value,str):packet[key]=text(value)
            elif isinstance(value,list):packet[key]=[text(x) for x in bounded(value)]
            else:packet[key]=value
        path=getattr(function,'source',None);line=getattr(function,'line',None);column=getattr(function,'column',None)
        if path is not None and line is not None:
            if len(str(path))<=1024:
                packet['declaration']={'path':str(path),'line':line}
                if column is not None:packet['declaration']['column']=column
            else:truncated=True
        if truncated:packet['truncated']=True
        return packet

    def failure(self,name,detail,context=None,reason=None,**fields):
        if isinstance(name,hints.Name):
            text=hints.call_signature(name,[],None)['name']
            message='generic '+text+': '+detail
            error=self.Error(message)
            if context is not None:
                packet=self.evidence(name,context,reason,fields)
                return hints.positioned(error,'generic.inference',name.path,name.last,message,generic=packet)
            return hints.note(error,'generic.inference',name.path,name.last)
        return self.Error('generic '+str(name)+': '+detail)

    def bind(self,pattern,actual,params,bindings,name,context,index):
        if pattern in params:
            if pattern in bindings and bindings[pattern]!=actual:
                prior=context[4][pattern] if context is not None else None
                raise self.failure(name,f'conflicting argument types for {pattern}; use explicit ::<Type> arguments',
                                   context,'conflict',typeParameter=pattern,argument=index,
                                   priorArgument=prior,priorType=bindings[pattern],actualType=actual)
            if context is not None and pattern not in bindings:context[4][pattern]=index
            bindings[pattern]=actual
            return
        if pattern==actual:return
        p,ps=self.parts(pattern);a,aa=self.parts(actual)
        if not ps or p!=a or len(ps)!=len(aa):
            raise self.failure(name,f'incompatible argument type {actual} for {pattern}; use explicit ::<Type> arguments',
                               context,'shape',argument=index,formalType=pattern,actualType=actual)
        for x,y in zip(ps,aa):self.bind(x,y,params,bindings,name,context,index)

    def fields(self,t):
        if t in self.records:return self.records[t]
        if '<' in t:
            n,args=split_type_app(t)
            if n in self.record_templates:
                params,fields=self.record_templates[n]
                if len(params)==len(args):
                    env=dict(zip(params,args))
                    return {f:self.subst(ft,env) for f,ft in fields}
        return {}

    @staticmethod
    def wrapped(t,prefix):
        return t[len(prefix)+1:-1] if t and t.startswith(prefix+'<') and t.endswith('>') else None

    def type_of(self,e,scope,env=None):
        if e is None:return None
        env=env or {}
        k=e[0]
        if k in _LITERAL:return _LITERAL[k]
        if k=='name':
            n=e[1]
            if n in scope:return scope[n]
            if '::' in n:
                owner,variant=n.rsplit('::',1)
                if self.records.get(owner,{}).get(variant)=='__m_enum_variant':return owner
            return None
        if k=='field':
            owner=self.type_of(e[1],scope,env)
            return self.fields(owner).get(e[2]) if owner else None
        if k=='try':return self.wrapped(self.type_of(e[1],scope,env),'result')
        if k=='pc_lambda':return self.subst(e[4],env)
        if k=='un':
            t=self.type_of(e[2],scope,env)
            return t if (e[1]=='!' and t=='bool') or (e[1] in ('-','~') and t in _NUMERIC) else None
        if k=='bin':
            t=self.type_of(e[2],scope,env);u=self.type_of(e[3],scope,env)
            if t is None or t!=u:return None
            if e[1] in ('==','!=','<','<=','>','>=','&&','||'):return 'bool'
            if t in _NUMERIC:return t
            return None
        if k=='gcall':
            n,t,_=e[1:];t=self.subst(t,env)
            if n in ('ok','err'):return 'result<'+t+'>'
            if self.box_profile and n=='box_new':return 'box<'+t+'>'
            if self.box_profile and n=='box_value':return t
            if n in ('vec_new','vec_reuse'):return 'vec<'+t+'>'
            if n=='read_vector':return 'result<vec<'+t+'>>'
            if n=='buffer_write_vector':return 'result<i64>'
            if n=='map_new':return 'map<'+t+'>'
            if n=='__g_imap_new':return '__g_imap<'+t+'>'
            if n=='item_at':return 'result<'+t+'>'
            if n=='count_of':return 'i64'
            if n=='freeze':return 'result<__g_array_'+t+'>'
            if n=='field_value':return 'result<'+t+'>'
            return None
        if k=='tcall':
            n,types,_=e[1:];types=[self.subst(t,env) for t in types]
            if n in self.record_templates:
                return n+'<'+','.join(types)+'>' if len(types)==len(self.record_templates[n][0]) else None
            if n in self.templates:
                params,function=self.templates[n]
                return self.subst(function[2],dict(zip(params,types))) if len(params)==len(types) else None
            return None
        if k!='call':return None
        n,args=e[1:]
        if n in scope:
            t=scope[n]
            return self.signatures[t][1] if t in self.signatures else None
        if n in self.templates:
            params,function=self.templates[n]
            types=self.infer(n,args,scope,env)
            return self.subst(function[2],dict(zip(params,types)))
        if n in self.returns:return self.returns[n]
        if n in self.functions:return self.functions[n]
        if n in self.builtins:return self.builtins[n][1]
        if n in self.records:return n
        if self.box_profile and '::' in n:
            owner,var=n.rsplit('::',1)
            field=self.records.get(owner,{}).get(var,'')
            if payload_enums.is_payload(field) and len(args)==1:return owner
        if '<' in n and split_type_app(n)[0] in self.record_templates:return n
        if n=='__g_f32_literal':return 'f32'
        if n.startswith('__g_width_literal_') and n[len('__g_width_literal_'):] in _NUMERIC:return n[len('__g_width_literal_'):]
        if n in ('get','try_get','value','map_find') and args:
            t=self.type_of(args[0],scope,env)
            if n=='value':return self.wrapped(t,'result')
            if n=='map_find':
                item=self.wrapped(t,'map') or self.wrapped(t,'__g_imap')
            else:item=self.wrapped(t,'vec')
            if item:return item if n=='get' else 'result<'+item+'>'
        if n=='length':return 'i64'
        if n=='is_ok':return 'bool'
        if n=='error':return 'str'
        return None

    def infer(self,name,args,scope,env=None):
        parameters,function=self.templates[name]
        formal=function[1]
        bindings={}
        context=(parameters,function,len(args),{},{},bindings,env or {}) if hints.enabled and isinstance(name,hints.Name) else None
        if len(args)!=len(formal):
            raise self.failure(name,f'expected {len(formal)} arguments, got {len(args)}',context,'arity',
                               expectedArgumentCount=len(formal))
        for index,((_,pattern),value) in enumerate(zip(formal,args),1):
            if not self.has_parameter(pattern,parameters):
                if context is not None and index<=16:context[3][index]=('notNeeded',None)
                continue
            actual=self.type_of(value,scope,env)
            if context is not None and index<=16:context[3][index]=('known' if actual is not None else 'unknown',actual)
            if actual is not None:self.bind(pattern,actual,parameters,bindings,name,context,index)
        missing=[p for p in parameters if p not in bindings]
        if missing:
            raise self.failure(name,f'cannot infer {", ".join(missing)} from argument types; use explicit ::<Type> arguments',
                               context,'missing',missingTypeParameters=missing,missingTypeParameterCount=len(missing))
        return [bindings[p] for p in parameters]

    def arm_scope(self,scope,en,v):
        if not isinstance(v,list):return scope
        t=self.records.get(en,{}).get(v[0],'')
        return {**scope,v[1]:payload_enums.unmark(t)} if payload_enums.is_payload(t) else scope
