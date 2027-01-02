"""Lexical, region-owned opaque native ABI. No pointer-valued user operations."""
import re
from ffi_local import SCALARS

def ctype(name):return 'PO_'+name+' *'
def mention(t,resources):
 return isinstance(t,str) and any(re.search(r'(?<![A-Za-z0-9_])'+re.escape(r)+r'(?![A-Za-z0-9_])',t) for r in resources)
def declarations(resources, *, types_only=False, drops_only=False):
 out=[]
 if any('close' in x for x in resources.values()):
  from portal_retained import RUNTIME
  out.append(RUNTIME)
 for name,spec in sorted(resources.items()):
  if 'close' in spec:
   from portal_retained import declarations as rd
   out.append(rd(name,spec));continue
  tag,drop=spec['tag'],spec['drop']
  if not drops_only:out.append(f'typedef struct {{struct {tag} *ptr;}} PO_{name};')
  if not types_only:out.extend([f'_Static_assert(_Generic(&{drop},void (*)(struct {tag} *):1,default:0),"opaque drop signature mismatch: {name}");',
    f'static void po_drop_{name}(void *p){{PO_{name} *h=p;if(h->ptr){{{drop}(h->ptr);h->ptr=NULL;}}}}'])
 return '\n'.join(out)
def wrapper(key,name,resources,types,Error):
 _,sym,args,r=key[:4];out=r[7:-1]
 if len(args)==1 and args[0] in resources and resources[args[0]].get('close')==sym:
  from portal_retained import close_wrapper
  return close_wrapper(key,name,resources,types,Error)
 native=[];params=[];call=[];body=[]
 for i,t in enumerate(args):
  params.append(f'{types[t]} a{i}')
  if t in resources:
   tag=resources[t]['tag'];native.append('struct '+tag+' *')
   body.append(f'if(!a{i}||!a{i}->ptr){{*err=lt_s("invalid opaque resource",23);return false;}}')
   if 'close' in resources[t]:body.append(f'if(!a{i}->ctx||a{i}->ctx->busy||!pthread_equal(a{i}->ctx->owner,pthread_self())){{*err=lt_s("registration closed or busy",27);return false;}}')
   call.append(f'a{i}->ptr')
  elif t=='str':native+=['const unsigned char *','size_t'];call +=[f'a{i}.p',f'a{i}.n']
  elif t in SCALARS:native.append(SCALARS[t]);call.append(f'a{i}')
  else:raise Error('unsupported opaque native parameter '+t)
 params += [types[out]+' *out','S *err']
 if out in resources:
  tag,drop=resources[out]['tag'],resources[out]['drop']
  native.append('struct '+tag+' **')
  body += [f'struct {tag} *raw=NULL;',
     f'int status={sym}('+','.join(call+['&raw'])+');',
     f'if(status||!raw){{if(raw){drop}(raw);*err=lt_s("native open failed",18);return false;}}',
     f'PO_{out} *h=lt_alloc(sizeof(*h));h->ptr=raw;((Block*)h-1)->h.drop=po_drop_{out};*out=h;return true;']
 elif out=='str':
  native+=['unsigned char *','size_t','size_t *']
  body+=['size_t cap=65536,written=SIZE_MAX;unsigned char *buf=calloc(cap,1);',
         'if(!buf){*err=lt_s("local C allocation failed",25);return false;}',
         f'int status={sym}('+','.join(call+['buf','cap','&written'])+');',
         'if(status){free(buf);*err=lt_s("local C call failed",19);return false;}',
         'if(written>cap){free(buf);*err=lt_s("local C result exceeds capacity",31);return false;}',
         '*out=lt_copy_in(lt_region,(S){buf,written});free(buf);return true;']
 elif out in SCALARS:
  native.append(SCALARS[out]+' *')
  body +=[SCALARS[out]+' v={0};',f'if({sym}('+','.join(call+['&v'])+')){*err=lt_s("local C call failed",19);return false;}',
          'return lt_f64_checked(v,out,err);' if out=='f64' else '*out=v;return true;']
 else:raise Error('unsupported opaque native result '+out)
 check=f'_Static_assert(_Generic(&{sym},int (*)('+','.join(native)+'):1,default:0),"opaque native signature mismatch: '+sym+'");'
 return check+'\n'+f'static bool lt_ffi_local_{name}('+','.join(params)+'){'+''.join(body)+'}'
def validate(program,foreign,resources,signatures,Error):
 """Validate concrete typed AST before callable lowering. Resource owners may
 only bind a fallible constructor in a lexical arena; all uses are direct
 typed borrow arguments. No ordinary parameters, return, copy or capture.
 This is an affine-ish surface: one immutable owner, shared sequential borrows,
 no explicit close and no general ownership transfer."""
 if not resources:return
 def bad(t):
  if mention(t,resources):raise Error('opaque resource cannot escape, store or transfer: '+t)
 for args,r in signatures.values():
  for t in (*args,r):bad(t)
 records,functions=program
 for _,fields in records:
  for _,t in fields:bad(t)
 def is_open(n):
  x=foreign.get(n)
  return x and x[0]=='local' and x[3].startswith('result<') and x[3][7:-1] in resources
 def expression(e,bound,depth,allow_open=False):
  if e is None:return
  k=e[0]
  if k=='name':
   if e[1] in bound and bound[e[1]]:raise Error('opaque resource only allowed as direct native borrow argument')
   return
  if k=='call':
   n,a=e[1:];key=foreign.get(n)
   if is_open(n) and not allow_open:raise Error('opaque open requires immutable let with ? inside arena')
   if key and key[0]=='local':
    args=key[2]
    if len(a)!=len(args):raise Error('native arity mismatch')
    for t,x in zip(args,a):
     if t in resources:
      if x[0]!='name' or bound.get(x[1])!=t:raise Error('opaque borrow requires matching live lexical owner')
     else:expression(x,bound,depth)
   else:
    for x in a:expression(x,bound,depth)
   return
  if k in ('gcall','tcall'):
   ts=e[2] if k=='tcall' else [e[2]]
   for t in ts:bad(t)
   for x in e[3]:expression(x,bound,depth)
   return
  if k=='pc_lambda':
   _,captures,params,r,sig,body=e
   if any(bound.get(n) for n in captures):raise Error('opaque resource cannot be captured')
   for _,t in params:bad(t)
   bad(r)
   local={n:None for n in captures}
   local.update({n:None for n,_ in params})
   block(body,local,0);return
  if k=='field':expression(e[1],bound,depth);return
  if k=='try':expression(e[1],bound,depth);return
  if k=='un':expression(e[2],bound,depth);return
  if k=='bin':
   expression(e[2],bound,depth);expression(e[3],bound,depth);return
  if k in ('num','float','str','bool'):return
  raise Error('unsupported opaque validation expression '+str(k))
 def block(ss,bound,depth):
  bound=dict(bound)
  for s in ss:
   k=s[0]
   if k=='def':
    _,m,n,t,e=s
    if t in resources:
     if m!='let' or depth<1 or e[0]!='try' or e[1][0]!='call' or not is_open(e[1][1]) or foreign[e[1][1]][3]!='result<'+t+'>':
      raise Error('opaque owner requires immutable let with matching open? inside arena')
     expression(e[1],bound,depth,allow_open=True);bound[n]=t
    else:
     bad(t);expression(e,bound,depth);bound[n]=None
   elif k=='arena':block(s[1],bound,depth+1)
   elif k=='if':
    expression(s[1],bound,depth);block(s[2],bound,depth);block(s[3],bound,depth)
   elif k=='while':expression(s[1],bound,depth);block(s[2],bound,depth)
   elif k=='match':
    expression(s[1],bound,depth)
    for _,v,ss2 in s[2]:block(ss2,{**bound,**({v[1]:None} if isinstance(v,list) else {})},depth)
   elif k in ('set','set_field'):
    if bound.get(s[1]):raise Error('opaque owner cannot be assigned')
    expression(s[-1],bound,depth)
   elif k=='defer':raise Error('defer unavailable with prepared opaque resources')
   elif k in ('return','expr'):expression(s[1],bound,depth)
   elif k in ('break','continue'):pass
   else:raise Error('unsupported opaque validation statement '+str(k))
 for _,params,r,b in functions:
  for _,t in params:bad(t)
  bad(r);block(b,{n:None for n,_ in params},0)

