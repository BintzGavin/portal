#!/usr/bin/env python3
"""Generate bounded scalar C ABI bridges using a real Clang JSON AST; Linux x86_64 GNU only."""
import argparse,hashlib,json,os,pathlib,re,subprocess,sys,tempfile,shutil
P=pathlib.Path; NAME=re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z'); HEADER=re.compile(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.h\Z'); PKG=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]*\Z'); POLICIES={'raw','errno_nonzero','negative_is_error','zero_is_error'}
# Canonical Clang scalar spellings, matched by real AST. Host-specific width contract
# is checked again by generated _Static_assert; all integer conversions are bounded.
INT={'signed char':(8,True),'unsigned char':(8,False),'short':(16,True),'unsigned short':(16,False),'int':(32,True),'unsigned int':(32,False),'long':(64,True),'unsigned long':(64,False),'long long':(64,True),'unsigned long long':(64,False)}
def sha(b):return hashlib.sha256(b).hexdigest()
def fail(m):raise ValueError(m)
def unique(pairs):
 d={}
 for k,v in pairs:
  if k in d:fail('duplicate JSON key '+k)
  d[k]=v
 return d
def run(argv,env,cwd):
 r=subprocess.run([str(a) for a in argv],env=env,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
 if r.returncode:fail('clang parse failed: '+r.stderr.decode(errors='replace')[:3000])
 return r.stdout

def canonical(t,aliases):
 q=t.strip();seen=set()
 while q in aliases:
  if q in seen:fail('typedef cycle')
  seen.add(q);q=aliases[q].strip()
 if q=='char':fail('ambiguous plain char ABI unsupported')
 if q not in INT and q not in ('double','_Bool'):fail('unsupported scalar ABI type: '+q)
 return q

def pt(t):return 'i64' if t in INT else 'f64' if t=='double' else 'bool'
def ct(t):return 'int64_t' if t in INT else 'double' if t=='double' else 'bool'
def input_checks(t,n):
 if t=='double':return [f'if(!isfinite({n}))return 2;']
 if t not in INT:return []
 bits,signed=INT[t]
 if signed:return [] if bits==64 else [f'if({n}<INT{bits}_MIN||{n}>INT{bits}_MAX)return 2;']
 return [f'if({n}<0'+(f'||(uint64_t){n}>UINT{bits}_MAX' if bits<64 else '')+')return 2;']
def generate(spec,ast):
 aliases={};decl={}
 for n in ast.get('inner',[]):
  if n.get('kind')=='TypedefDecl':
   t=n.get('type',{});aliases[n.get('name')]=t.get('desugaredQualType',t.get('qualType',''))
  if n.get('kind')=='FunctionDecl' and n.get('name') in {x['name'] for x in spec['symbols']}:decl.setdefault(n['name'],[]).append(n)
 sigs=[];header=['#include <stdint.h>','#include <stdbool.h>'];source=['#include "bridge.h"','#include <'+spec['header']+'>','#include <limits.h>','#include <math.h>','#include <errno.h>','_Static_assert(CHAR_BIT==8,"requires 8-bit bytes");'];portal=[];exports=[];manifest={};checked=set()
 for selection in spec['symbols']:
  name=selection['name'];policy=selection['error_policy'];ns=decl.get(name,[])
  if not ns:fail('selected C symbol missing: '+name)
  candidates=[]
  for node in ns:
   if node.get('variadic') or node.get('storageClass')=='static' or node.get('inline'):fail('unsupported variadic/static/inline C declaration: '+name)
   qt=node.get('type',{}).get('qualType','');m=re.fullmatch(r'([^()]+) \(([^()]*)\)',qt)
   if not m or '...' in qt:fail('unsupported C function type: '+qt)
   args=[canonical(n.get('type',{}).get('desugaredQualType',n.get('type',{}).get('qualType','')),aliases) for n in node.get('inner',[]) if n.get('kind')=='ParmVarDecl'];ret=canonical(m[1],aliases)
   if not args and m[2]!='void':fail('unprototyped or unsupported zero argument function')
   candidates.append((ret,tuple(args)))
  if len(set(candidates))!=1:fail('ambiguous selected declaration '+name)
  ret,args=candidates[0]
  if len(args)>16:fail('too many C scalar arguments')
  if policy=='negative_is_error' and not (ret=='double' or (ret in INT and INT[ret][1])):fail('negative error policy requires signed or double result')
  raw='portal_bind_'+name;names=[f'a{i}' for i in range(len(args))];types=[ct(t) for t in args]
  params=','.join([f'{t} {a}' for t,a in zip(types,names)]+[ct(ret)+' *out'])
  header.append(f'int {raw}({params});')
  source.append(f'_Static_assert(_Generic(&{name},{ret} (*)({",".join(args) or "void"}):1,default:0),"native signature mismatch: {name}");')
  for t in [*args,ret]:
   if t in INT and t not in checked:
    bits,signed=INT[t];checked.add(t);source.append(f'_Static_assert(sizeof({t})*CHAR_BIT=={bits} && (({t})-1<({t})0)=={int(signed)},"native integer ABI drift: {t}");')
   elif t=='double' and t not in checked:checked.add(t);source.append('_Static_assert(sizeof(double)*CHAR_BIT==64,"native double ABI drift");')
   elif t=='_Bool' and t not in checked:checked.add(t);source.append('_Static_assert(sizeof(_Bool)==1,"native bool ABI drift");')
  body=[]
  for t,n in zip(args,names):body+=input_checks(t,n)
  if policy=='errno_nonzero':body.append('errno=0;')
  body.append(f'{ret} v={name}('+','.join(f'({t}){n}' for t,n in zip(args,names))+');')
  if policy=='errno_nonzero':body.append('if(errno)return 1;')
  if policy=='negative_is_error':body.append('if(v<0)return 1;')
  if policy=='zero_is_error':body.append('if(v==0)return 1;')
  if ret in INT and not INT[ret][1] and INT[ret][0]==64:body.append('if((uint64_t)v>INT64_MAX)return 2;')
  if ret=='double':body.append('if(!isfinite(v))return 2;')
  body.append(f'*out=({ct(ret)})v;return 0;');source.append(f'int {raw}({params}){{'+''.join(body)+'}')
  args_portal=','.join(f'{n}:{pt(t)}' for n,t in zip(names,args));result='result<'+pt(ret)+'>';portal.append(f'extern "local" fn {raw}({args_portal})->{result};');exports.append(f'pub fn {name}({args_portal})->{result}{{return {raw}({",".join(names)});}}')
  manifest[raw]={'parameters':[pt(t) for t in args],'result':result};sigs.append({'symbol':name,'native_parameters':list(args),'native_result':ret,'error_policy':policy,'portal_parameters':[pt(t) for t in args],'portal_result':result})
 # Stable across output path, project relocation, and selected function order.
 # Generated bindings currently begin project-scoped; package pinning happens later.
 identity={'scope':'project','header':spec['header'],'functions':sorted(sigs,key=lambda s:s['symbol']),'pkg_config':sorted(spec['pkg_config'],key=lambda p:(p['name'],p['version']))}
 guard='PORTAL_GENERATED_SCALARS_'+sha(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).upper()[:32]+'_H'
 header[:0]=['#ifndef '+guard,'#define '+guard]
 header.append('#endif')
 return {'bridge.h':'\n'.join(header)+'\n','bridge.c':'\n'.join(source)+'\n','api.portal':'\n'.join(portal+exports)+'\n'},manifest,sigs

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--clang',required=True);ap.add_argument('--clang-libdir');ap.add_argument('--project',required=True);ap.add_argument('--spec',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
 try:
  root=P(a.project).resolve();specpath=root/a.spec;out=root/a.out
  if not root.is_dir() or not re.fullmatch(r'[A-Za-z0-9_.-]+\.json',a.spec) or not re.fullmatch(r'[A-Za-z0-9_-]+',a.out) or specpath.is_symlink() or out.exists() or out.is_symlink():fail('unsafe path or existing output')
  if shutil.disk_usage(root).free<3*1024**3:fail('disk floor')
  spec=json.loads(specpath.read_bytes(),object_pairs_hook=unique)
  if not isinstance(spec,dict) or set(spec)!={'header','symbols','pkg_config'} or not isinstance(spec['header'],str) or not HEADER.fullmatch(spec['header']) or not isinstance(spec['symbols'],list) or not 1<=len(spec['symbols'])<=32:fail('invalid generator spec')
  h=P('/usr/include')/spec['header']
  if not h.resolve().is_relative_to(P('/usr/include')):fail('installed header resolved outside approved include root')
  if not h.is_file():fail('installed header missing')
  names=set()
  for x in spec['symbols']:
   if not isinstance(x,dict) or set(x)!={'name','error_policy'} or not isinstance(x['name'],str) or not NAME.fullmatch(x['name']) or x['name'] in names or x['error_policy'] not in POLICIES:fail('invalid selected symbol or error policy')
   names.add(x['name'])
  if not isinstance(spec['pkg_config'],list) or len(spec['pkg_config'])>16 or any(not isinstance(x,dict) or set(x)!={'name','version'} or any(not isinstance(v,str) or not PKG.fullmatch(v) or v.startswith('-') for v in x.values()) for x in spec['pkg_config']):fail('invalid package metadata')
  if not P(a.clang).is_absolute():fail('explicit absolute trusted clang parser path required')
  clang=P(a.clang).resolve()
  if not clang.is_file() or not clang.is_absolute():fail('missing explicit clang parser')
  env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'}
  if a.clang_libdir:
   if not P(a.clang_libdir).is_absolute():fail('explicit absolute parser library directory required')
   ld=P(a.clang_libdir).resolve();
   if not ld.is_dir() or ':' in str(ld):fail('invalid parser library directory')
   env['LD_LIBRARY_PATH']=str(ld)
  with tempfile.TemporaryDirectory(prefix='portal-bindgen-') as td:
   probe=P(td)/'probe.c';probe.write_text('#include <'+spec['header']+'>\n');args=[clang,'-target','x86_64-linux-gnu','-std=c11','-Xclang','-ast-dump=json','-fsyntax-only',probe];astdata=run(args,env,root)
   if len(astdata)>32*1024*1024:fail('Clang AST exceeds bounded inspection budget')
   ast=json.loads(astdata)
   files,manifest,sigs=generate(spec,ast)
   native={'format':1,'bindings':[{'scope':'project','package_sha256':None,'source':a.out+'/bridge.c','header':a.out+'/bridge.h','pkg_config':spec['pkg_config'],'objects':[],'defines':[],'symbols':manifest}]}
   receipt={'clang_version':run([clang,'--version'],env,root).decode().splitlines()[0],'clang_sha256':sha(clang.read_bytes()),'header_path':str(h.resolve()),'header_sha256':sha(h.read_bytes()),'spec_sha256':sha(specpath.read_bytes()),'functions':sigs,'generated_file_sha256':{n:sha(v.encode()) for n,v in files.items()}}
   out.mkdir()
   for n,v in files.items():(out/n).write_text(v)
   (out/'native-spec.json').write_text(json.dumps(native,indent=2,sort_keys=True)+'\n');(out/'binding-receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
  print(json.dumps({'out':a.out,'functions':len(sigs),'declarations':receipt['functions']},sort_keys=True));return 0
 except (ValueError,OSError,TypeError,KeyError,AssertionError,subprocess.SubprocessError) as e:print('portal bindgen:',e,file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
