"""Conservative source-definition impact for opt-in semantic named-test selection.

Only a closed, statically resolved, pure callable subset may prune tests.
The full project still builds, and each affected named module keeps at least
one compiled test runner. Unknown or dynamic behavior preserves prior coverage.
"""
import pathlib
from portal_frontend import CallableParser
# These operations inspect or construct values; no external service, callback,
# mutable collection operation or user-defined record constructor is assumed.
PURE=frozenset('eq cmp parse_i64 i64_text concat parse_f64 i64_to_f64 f64_to_i64 try_i64_add try_i64_sub try_i64_mul try_i64_div try_i64_mod try_i64_neg try_f64_add try_f64_sub try_f64_mul try_f64_div f64_text f64_signbit len find_byte valid_utf8 __g_uc151_nfc __g_uc151_nfd __g_uc151_nfkc __g_uc151_nfkd __g_uc151_fold __g_uc151_key __g_uc151_cluster read_u8 read_u16_le read_u16_be read_u32_le read_u32_be read_i64_le read_i64_be read_u64_le read_u64_be byte slice is_ok value error ok err'.split())

class Uncertain(Exception): pass
class Index:
 def __init__(self,root,files,g):
  self.bodies={};self.tables={};self.aliases={};self.foreign={};self.edges={};self.opaque={}
  for rel in g['module_imports']:
   p=CallableParser(files[rel].decode('utf-8'),root/rel)
   uses,_,fs=p.program()
   self.aliases[rel]={alias:((root/rel).parent/spec).resolve().relative_to(root).as_posix() for spec,alias in uses}
   self.tables[rel]={}
   self.foreign[rel]=dict(p.foreign)
   for f in fs:
    n,args,r,body=f; base=n.split('<',1)[0];key=rel+'::'+n
    self.tables[rel].setdefault(base,[]).append(key)
    self.bodies[key]=(rel,n,args,r,body,set(p.signatures))
  if set(self.bodies)!=set(g['symbols']):raise Uncertain('definition inventory differs')
  for key,(rel,n,args,r,body,sigs) in self.bodies.items():
   deps=set()
   try:
    if '<' in n or any(t in sigs for _,t in args) or r in sigs:raise Uncertain('generic or callable signature')
    self.block(rel,body,set(a for a,_ in args),deps)
   except Uncertain as exc:self.opaque[key]=str(exc)
   self.edges[key]=deps
 def resolve(self,rel,n,locals,dep):
  if n in locals:raise Uncertain('local/dynamic callable')
  if '::' in n:
   alias,base=n.split('::',1)
   if alias not in self.aliases[rel]:raise Uncertain('unknown qualified symbol')
   target=self.aliases[rel][alias]
  else:target,base=rel,n
  candidates=self.tables.get(target,{}).get(base,[])
  if len(candidates)==1:
   d=candidates[0]
   if '<' in d.rsplit('::',1)[1]:raise Uncertain('generic call')
   dep.add(d);return
  if not candidates and n==base and n in PURE and n not in self.foreign[rel]:return
  raise Uncertain('unresolved or effectful call: '+n)
 def expression(self,rel,e,loc,dep):
  if e is None:return
  k=e[0]
  if k in ('num','float','str','bool'):return
  if k=='name':
   if e[1] not in loc:raise Uncertain('nonlocal name/callable reference')
   return
  if k=='call':
   self.resolve(rel,e[1],loc,dep)
   for a in e[2]:self.expression(rel,a,loc,dep)
   return
  if k=='bin':
   self.expression(rel,e[2],loc,dep);self.expression(rel,e[3],loc,dep);return
  if k=='un':self.expression(rel,e[2],loc,dep);return
  if k in ('field','try'):self.expression(rel,e[1],loc,dep);return
  raise Uncertain('unsupported expression: '+str(k))
 def block(self,rel,body,loc,dep):
  loc=set(loc)
  for s in body:
   k=s[0]
   if k=='def':
    self.expression(rel,s[4],loc,dep);loc.add(s[2])
   elif k in ('return','expr','defer'):self.expression(rel,s[1],loc,dep)
   elif k in ('set','set_field'):
    if s[1] not in loc:raise Uncertain('unknown assignment')
    self.expression(rel,s[-1],loc,dep)
   elif k=='if':
    self.expression(rel,s[1],loc,dep);self.block(rel,s[2],loc,dep);self.block(rel,s[3],loc,dep)
   elif k=='while':
    self.expression(rel,s[1],loc,dep);self.block(rel,s[2],loc,dep)
   elif k=='match':
    self.expression(rel,s[1],loc,dep)
    for _,v,b in s[2]:self.block(rel,b,loc|({v[1]} if isinstance(v,list) else set()),dep)
   elif k=='arena':self.block(rel,s[1],loc,dep)
   elif k in ('break','continue'):pass
   else:raise Uncertain('unsupported statement: '+str(k))
 def closure(self,key):
  seen=set();todo=[key]
  while todo:
   n=todo.pop()
   if n in seen:continue
   if n not in self.edges:raise Uncertain('unresolved dependency '+n)
   if n in self.opaque:raise Uncertain(n+': '+self.opaque[n])
   seen.add(n);todo.extend(self.edges[n]-seen)
  return seen

def select(root,files,revised,g,new,modules,target,*,legacy=False,all_tests=False):
 original={m:list(g['named_tests'][m]) for m in modules}
 if all_tests:return original,'explicit full selection'
 if legacy:return original,'legacy or entry cases may share external state'
 if not original:return original,'no affected named tests'
 try:
  before=Index(root,files,g);after=Index(root,revised,new)
  # No source-level effect summary guarantees statelessness across tests.
  # Restrict pruning to runs whose changed definition and all baseline-
  # selected test roots are within the supported closed/pure subset.
  before.closure(target);after.closure(target)
  chosen={}
  for module,names in original.items():
   relevant=[]
   for n in names:
    k=module+'::'+n
    if target in before.closure(k)|after.closure(k):relevant.append(n)
   # Never erase an affected test module's runner compile entirely.
   # This also keeps old behavior when no test known to execute the edit.
   chosen[module]=relevant or names
  return chosen,'static pure definition closure; per-module compile retained'
 except (Uncertain,ValueError,KeyError,TypeError,IndexError) as exc:
  return original,'conservative fallback: '+str(exc)
