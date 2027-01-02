"""Checked native library exports for trusted scalar/text, plain record and bounded record-array modules (Linux GNU)."""
from pathlib import Path
import sys,re,json,hashlib
PRIMS={'i64':'int64_t','u64':'uint64_t','i32':'int32_t','u32':'uint32_t','i16':'int16_t','u16':'uint16_t','i8':'int8_t','u8':'uint8_t','bool':'uint8_t'}
ABI4_FLAT=False
ABI4_FLOATS={'f32':'float','f64':'double'}
ABI4_SAFE={f'try_{f}_{op}' for f in ABI4_FLOATS for op in ('add','sub','mul','div')}|{'f32_to_f64','f64_to_f32','round_f64_to_f32','try_f64_from_f32','try_f32_from_f64','f32_signbit','f64_signbit'}
ABI4_MAX_LEAVES=128
SAFE_VEC={'vec_new','push','length','get','try_get'}
ARRAY_MAX=8192
SAFE={'ok','err','is_ok','value','error','try_i64_add','try_i64_sub','try_i64_mul','try_i64_div','try_i64_mod','try_i64_neg','i64_text','parse_i64','concat','len','byte','slice','eq','cmp','valid_utf8','try_u8_from_i64'}
NAMES=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}\Z')
def need(ok,msg):
 if not ok:raise ValueError(msg)
def generate(lib,path,source,manifest,read_source=None):
 # Explicit trusted source, no implicit package/export discovery.
 need(type(manifest) is dict and type(manifest.get('abi')) is int and ((manifest['abi']==1 and set(manifest)=={'abi','prefix','exports'}) or (manifest['abi'] in (2,3,4) and set(manifest)=={'abi','prefix','exports','records'})),'invalid export manifest')
 abi=manifest['abi']; record_names=manifest.get('records',[])
 prims={**PRIMS,**ABI4_FLOATS} if abi==4 else PRIMS
 need(type(record_names) is list and (abi==1 or (0 if abi==4 else 1)<=len(record_names)<=16) and all(type(x) is str and NAMES.fullmatch(x) for x in record_names) and len(set(record_names))==len(record_names),'invalid or repeated ABI record names')
 prefix=manifest['prefix'];exports=manifest['exports']
 need(type(prefix) is str and NAMES.fullmatch(prefix) and type(exports) is list and 1<=len(exports)<=16,'invalid export names')
 need(all(type(x) is str and NAMES.fullmatch(x) and x not in ('main','abi','last_error','error_size') for x in exports) and len(set(exports))==len(exports),'invalid or repeated export')
 sys.path.insert(0,str(lib))
 import portal_core as core
 path=path.resolve();root=path.parent
 original=core.Parser(source,str(path));uses,decls,functions=original.program()
 need(not any(f[0]=='main' for f in functions),'export module must not declare main')
 need(all(x in original.exports for x in exports),'export must be pub in root source')
 stub=source+'\nfn main()->i64{return 0;}\n'
 def read(p):
  p=Path(p).resolve()
  if p==path:return stub
  return read_source(p) if read_source else p.read_text()
 foreign={}
 program=core.load_project(path,root,foreign,read)
 if abi==1:need(not foreign and not program[0],'first export profile excludes records, native bindings and enum declarations')
 else:need(not foreign,'export profile excludes native bindings')
 # Only explicitly selected, flat public root records; no imported/generic/enum/opaque declarations.
 records={};leaf_counts={}
 if abi in (2,3,4):
  need({n for n,_ in program[0]}==set(record_names) and len(program[0])==len(record_names),'ABI2 requires explicit public root flat record declarations' if abi==2 else 'ABI record profile requires explicit public root flat record declarations')
  root_records=dict(decls)
  for n,members in program[0]:
   need(n in original.exports and n in root_records and members==root_records[n],'ABI2 records must be public declarations in root module' if abi==2 else 'ABI records must be public declarations in root module')
   need(1<=len(members)<=16 and all(NAMES.fullmatch(f) and (t in prims or (abi==4 and t in records)) for f,t in members) and len({f for f,_ in members})==len(members),'ABI2 record fields must be unique fixed-width integers or Boolean' if abi==2 else 'ABI record fields must be unique fixed-width integers or Boolean')
   need('record_'+n not in exports,'ABI2 record name conflicts with export symbol' if abi==2 else 'ABI record name conflicts with export symbol')
   records[n]=members
   if abi==4:
    leaf_counts[n]=sum(1 if ft in prims else leaf_counts[ft] for _,ft in members)
    need(leaf_counts[n]<=ABI4_MAX_LEAVES,'ABI4 record exceeds scalar leaf limit')
 em=core.Emit(program,foreign)
 c=em.compile()
 report=core.effect_report.report(em,root)
 allowed_effects={'mutable_collection'} if abi in (3,4) else set()
 need(all(not (set(f['transitive'])-allowed_effects) for f in report['functions']),'export profile excludes side effects, native code and unclassified calls')
 def vector_item(t):
  return t[4:-1] if abi in (3,4) and t.startswith('vec<') and t.endswith('>') and t[4:-1] in records else None
 def abi_value(t):
  return t in prims or t in records or t=='str' or vector_item(t) is not None
 def admissible(t):
  return abi_value(t) or t=='void' or (t.startswith('result<') and abi_value(t[7:-1]))
 def walk(x):
  if not isinstance(x,(tuple,list)):return
  if isinstance(x,tuple) and x:
   if x[0] in ('call','gcall'):
    n=x[1]
    need(n in em.function_bodies or n in SAFE or n in records or (abi in (3,4) and n in SAFE_VEC) or (abi==4 and n in ABI4_SAFE),'export profile forbids call '+str(n))
    if abi in (3,4) and x[0]=='gcall' and n=='vec_new':need(x[2] in records,'ABI3 vectors require explicit flat record elements')
    if abi in (3,4) and x[0]=='gcall' and n in ('ok','err'):need(abi_value(x[2]),'ABI3 result requires supported payload')
   if x[0]=='defer':raise ValueError('export profile excludes defer')
   if x[0]=='def':need(admissible(x[3]),'export profile forbids local type '+str(x[3]))
  for y in x:walk(y)
 for n,params,rt,body in em.fs:
  need(all(admissible(t) for _,t in params) and admissible(rt),'export profile forbids signature '+n)
  walk(body)
 # Main is a compiler-only stub not a visible ELF symbol.
 entry='int main(int argc,char **argv){lt_thread_init();lt_argc_=argc;lt_argv_=argv; I r=f_main(); if(fflush(stdout))lt_panic("flush failed"); if(r<0||r>255)lt_panic("invalid exit status"); lt_arena_end(&lt_root); lt_memory_audit(); return (int)r;}\n'
 need(c.endswith(entry),'unexpected generated entry')
 c='#define PORTAL_EMBEDDED_EXPORT 1\n'+c[:-len(entry)]
 attr='__attribute__((visibility("default"))) '
 h=['#ifndef '+prefix.upper()+'_H','#define '+prefix.upper()+'_H','#include <stdint.h>','#include <stddef.h>','#ifdef __cplusplus','extern "C" {','#endif']
 codes={'OK':0,'APP_ERROR':1,'BAD_ARGUMENT':2,'TRAP':3,'MORE_SPACE':4,'REENTRY':5,'QUARANTINED':6}
 h.extend('#define '+prefix.upper()+'_'+k+' '+str(v) for k,v in codes.items())
 wrappers=[];c_records=[]
 def record_type(n):return prefix+'_record_'+n
 def leaves(n,path=()):
  for f,t in records[n]:
   child=path+(f,)
   if t in records:yield from leaves(t,child)
   else:yield child,t
 def native_field(path):
  if abi==4 and ABI4_FLAT:
   return 'm_'+'__'.join(path)
  return '.'.join('m_'+f for f in path)
 def internal_field(path):return '.'.join('m_'+f for f in path)
 def leaf_rows(n):return list(leaves(n)) if abi==4 else [((f,),t) for f,t in records[n]]
 def guard_fields(n,expr):
  checks=[]
  for path,t in leaf_rows(n):
   x=expr+native_field(path)
   if t=='bool':checks.append(x+'>1')
   elif abi==4 and t in ABI4_FLOATS:checks.append('!isfinite('+x+')')
  return checks
 def input_fields(n,expr):
  return ','.join('.'+internal_field(path)+'='+('('+expr+native_field(path)+'!=0)' if t=='bool' else expr+native_field(path)) for path,t in leaf_rows(n))
 def output_fields(n,dest,src,host_src=False):
  return ''.join(dest+native_field(path)+'='+src+(native_field(path) if host_src else internal_field(path))+';' for path,_ in leaf_rows(n))
 def result_finite(n,expr):
  return ['!isfinite('+expr+internal_field(path)+')' for path,t in leaf_rows(n) if t in ABI4_FLOATS] if abi==4 else []
 if abi==4:
  # Explicit versioned host profile. No C runtime representation or aggregate
  # ABI appears at the function boundary; host aggregates travel by pointer.
  h.extend(['#include <float.h>','#include <math.h>'])
  c_records=['#include <stdint.h>','#include <stddef.h>','#include <float.h>','#include <math.h>']
  float_cond='sizeof(float)==4&&sizeof(double)==8&&FLT_RADIX==2&&FLT_MANT_DIG==24&&DBL_MANT_DIG==53&&FLT_MAX_EXP==128&&DBL_MAX_EXP==1024&&FLT_MIN_EXP==-125&&DBL_MIN_EXP==-1021'
  c_records.extend(['#ifdef __cplusplus','static_assert('+float_cond+',"incompatible Portal ABI4 floating representation");','#else','_Static_assert('+float_cond+',"incompatible Portal ABI4 floating representation");','#endif'])
  sizes={}
  for n in records: # compiler declaration order (already dependency-first)
   ct=record_type(n);fields=leaf_rows(n) if ABI4_FLAT else [((f,),t) for f,t in records[n]]
   names=[native_field(path) for path,_ in fields]
   need(len(set(names))==len(names),'ABI4 flattened record leaf name collision')
   c_records.append('typedef struct {'+''.join((record_type(t) if t in records else prims[t])+' '+name+';' for name,(_,t) in zip(names,fields))+'} '+ct+';')
   offset=0;alignment=1;assertions=[]
   for name,(_,t) in zip(names,fields):
    if t in records:width,align=sizes[t]
    else:width=1 if t=='bool' else int(t[1:])//8;align=width
    offset=(offset+align-1)//align*align;alignment=max(alignment,align)
    assertions.append('(offsetof('+ct+','+name+')=='+str(offset)+')');offset+=width
   size=(offset+alignment-1)//alignment*alignment;sizes[n]=(size,alignment)
   assertions.append('(sizeof('+ct+')=='+str(size)+')')
   cond='&&'.join(assertions)
   c_records.extend(['#ifdef __cplusplus','static_assert('+cond+'&&alignof('+ct+')=='+str(alignment)+',"incompatible Portal ABI record layout");','#else','_Static_assert('+cond+'&&_Alignof('+ct+')=='+str(alignment)+',"incompatible Portal ABI record layout");','#endif'])
  c_records.append('#define '+prefix.upper()+'_RECORD_ARRAY_MAX '+str(ARRAY_MAX)+'u')
  h.extend(c_records)
 elif records:
  c_records=['#include <stdint.h>','#include <stddef.h>']
  for n in record_names:
   fields=records[n];ct=record_type(n)
   c_records.append('typedef struct {'+''.join(PRIMS[t]+' m_'+f+';' for f,t in fields)+'} '+ct+';')
   # Linux x86-64 GNU natural fixed-width member alignment. Fail compile for incompatible host packing.
   offset=0;alignment=1;assertions=[]
   for f,t in fields:
    width=1 if t=='bool' else int(t[1:])//8
    offset=(offset+width-1)//width*width;alignment=max(alignment,width)
    assertions.append('(offsetof('+ct+',m_'+f+')=='+str(offset)+')');offset+=width
   size=(offset+alignment-1)//alignment*alignment
   assertions.append('(sizeof('+ct+')=='+str(size)+')')
   cond='&&'.join(assertions)
   c_records.extend(['#ifdef __cplusplus','static_assert('+cond+'&&alignof('+ct+')=='+str(alignment)+',"incompatible Portal ABI record layout");','#else','_Static_assert('+cond+'&&_Alignof('+ct+')=='+str(alignment)+',"incompatible Portal ABI record layout");','#endif'])
  if abi==3:c_records.append('#define '+prefix.upper()+'_RECORD_ARRAY_MAX '+str(ARRAY_MAX)+'u')
  h.extend(c_records)
 def declare(s,body):
  h.append(s+';');wrappers.append(attr+s+'{'+body+'}')
 declare('uint32_t '+prefix+'_abi(void)','return UINT32_C('+str(abi)+');')
 declare('const uint8_t *'+prefix+'_last_error(void)','return lt_embed_error;')
 declare('size_t '+prefix+'_error_size(void)','return lt_embed_error_n;')
 for name in exports:
  need(name in em.function_bodies,'missing concrete function '+name)
  args,rt=em.sig[name]
  need(rt.startswith('result<') and abi_value(rt[7:-1]) and len(args)<=8,'export must return checked primitive/text result' if abi==1 else 'export must return checked primitive/text or explicit ABI record result')
  payload=rt[7:-1];result_item=vector_item(payload);cargs=[];call=[];guards=[];checks=[];setup=[]
  limit=prefix.upper()+'_RECORD_ARRAY_MAX'
  for i,t in enumerate(args):
   a='a'+str(i)
   need(abi_value(t),'unsupported export argument')
   item=vector_item(t)
   if item:
    count=a+'_n';owned=a+'_owned';host=a+'[i]'
    cargs.extend(['const '+record_type(item)+' *'+a,'size_t '+count])
    guards.append('('+count+'>'+limit+'||('+count+'&&!'+a+')||'+count+'>SIZE_MAX/sizeof(*'+a+'))')
    boolchecks=guard_fields(item,host+'.')
    if boolchecks:checks.append('for(size_t i=0;i<'+count+';i++){if('+ '||'.join(boolchecks)+'){lt_embed_record(lt_s("invalid host numeric field",26));return 2;}}' if abi==4 else 'for(size_t i=0;i<'+count+';i++){if('+ '||'.join(boolchecks)+'){lt_embed_record(lt_s("invalid host Boolean field",26));return 2;}}')
    setup.append(core.TYPES[t]+' '+owned+'=lt_vec_new_'+item+'();')
    fields=input_fields(item,host+'.')
    setup.append('for(size_t i=0;i<'+count+';i++)lt_vec_push_'+item+'('+owned+',('+core.TYPES[item]+'){'+fields+'});')
    call.append(owned)
   elif t in records:
    cargs.append('const '+record_type(t)+' *'+a);guards.append('(!'+a+')')
    guards.extend('('+x+')' for x in guard_fields(t,a+'->'))
    call.append('('+core.TYPES[t]+'){'+input_fields(t,a+'->')+'}')
   elif t=='str':
    cargs.extend(['const uint8_t *'+a,'size_t '+a+'_n'])
    guards.append('('+a+'_n>1048576u||('+a+'_n&&!'+a+'))')
    call.append('(S){'+a+'_n?'+a+':(const unsigned char *)"",'+a+'_n}')
   else:
    cargs.append(prims[t]+' '+a)
    if t=='bool':guards.append('('+a+'>1)');call.append('('+a+'!=0)')
    else:
     if abi==4 and t in ABI4_FLOATS:guards.append('(!isfinite('+a+'))')
     call.append(a)
  if payload=='str':
   cargs.extend(['uint8_t *out','size_t capacity','size_t *written'])
   guards.extend(['(!written)','(capacity&&!out)'])
  elif result_item:
   cargs.extend([record_type(result_item)+' *out','size_t capacity','size_t *written'])
   guards.extend(['(!written)','(capacity&&!out)','(capacity>'+limit+')','(capacity>SIZE_MAX/sizeof(*out))'])
  elif payload in records:
   cargs.append(record_type(payload)+' *out');guards.append('(!out)')
  else:
   cargs.append(prims[payload]+' *out');guards.append('(!out)')
  body='if(lt_embed_active==3)return 6;if(lt_embed_active)return 5;lt_embed_error_n=0;'
  body+='if('+('||'.join(guards))+'){lt_embed_record(lt_s("invalid host argument",21));return 2;}'
  body+=''.join(checks)
  if result_item:
   # Staging allocation is bounded by caller capacity and initialized before setjmp; its pointer is never modified after setjmp.
   # Output members are published only after arena cleanup succeeds. A longjmp always frees host staging.
   body+=record_type(result_item)+' *staging=capacity?malloc(capacity*sizeof(*staging)):NULL;'
   body+='if(capacity&&!staging){lt_embed_record(lt_s("record array staging allocation failed",38));return 3;}'
  release='free(staging);' if result_item else ''
  body+='lt_thread_init();lt_embed_active=1;if(setjmp(lt_embed_target)){'+release+'if(lt_embed_active==3)return 6;lt_embed_active=0;return 3;}'
  body+=''.join(setup)
  body+=core.TYPES[rt]+' r=f_'+name+'('+','.join(call)+');'
  body+='if(!r.ok){lt_embed_record(r.error);lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;'+release+'return 1;}'
  if payload=='str':
   body+='size_t n=r.value.n;if(n>capacity){lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;*written=n;return 4;}'
   body+='if(n)memmove(out,r.value.p,n);lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;*written=n;return 0;'
  elif result_item:
   body+='if(!r.value)lt_panic("null record array result");size_t n=r.value->n;'
   body+='if(n>'+limit+'){lt_embed_record(lt_s("record array limit exceeded",27));lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;'+release+'return 1;}'
   finite=result_finite(result_item,'r.value->p[i].')
   if finite:body+='for(size_t i=0;i<n;i++)if('+'||'.join(finite)+')lt_panic("nonfinite ABI4 result");'
   body+='if(n>capacity){lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;'+release+'*written=n;return 4;}'
   body+='for(size_t i=0;i<n;i++){'+output_fields(result_item,'staging[i].','r.value->p[i].')+'}'
   body+='lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;'
   body+='for(size_t i=0;i<n;i++){'+output_fields(result_item,'out[i].','staging[i].',True)+'}'+release+'*written=n;return 0;'
  elif payload in records:
   # Evaluate all record members into a plain local before cleanup; publish fields only after success.
   body+=record_type(payload)+' value={0};'
   finite=result_finite(payload,'r.value.')
   if finite:body+='if('+'||'.join(finite)+')lt_panic("nonfinite ABI4 result");'
   body+=output_fields(payload,'value.','r.value.')
   body+='lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;'
   body+=output_fields(payload,'out->','value.',True)+'return 0;'
  else:
   if abi==4 and payload in ABI4_FLOATS:body+='if(!isfinite(r.value))lt_panic("nonfinite ABI4 result");'
   body+=prims[payload]+' value=r.value;lt_embed_active=2;lt_arena_end(&lt_root);lt_embed_active=0;*out=value;return 0;'
  declare('int '+prefix+'_'+name+'('+', '.join(cargs)+')',body)
 h.extend(['#ifdef __cplusplus','}','#endif','#endif'])
 return c+'\n'+('\n'.join(c_records)+'\n' if c_records else '')+'\n'.join(wrappers)+'\n','\n'.join(h)+'\n'
def unique(pairs):
 d={}
 for k,v in pairs:
  need(k not in d,'duplicate manifest field');d[k]=v
 return d
def main(argv=None):
 import argparse, os, shutil, subprocess, tempfile
 from target_profile import detect,TargetError
 from portal_native_prepare import publish_absent
 from portal_core import Error as CompilerError
 p=argparse.ArgumentParser(prog='portal native export',description='Build checked C ABI exports from a trusted Portal module (scalar/text, plain records or bounded record arrays).')
 p.add_argument('source',type=Path);p.add_argument('--manifest',type=Path,required=True)
 p.add_argument('--out',type=Path,required=True);p.add_argument('--cc',default='gcc')
 p.add_argument('--format',choices=('shared','static'),default='shared',help='shared ELF library (default) or PIC static archive')
 a=p.parse_args(argv)
 try:
  # Explicit native target and fresh output identity. No shell invocation.
  source=a.source.resolve(strict=True);root=source.parent
  manifest_bytes=a.manifest.read_bytes()
  manifest=json.loads(manifest_bytes.decode('utf-8'),object_pairs_hook=unique)
  out=a.out.absolute();need(out.name not in ('','.','..'),'use a new output directory');parent=out.parent.resolve(strict=True)
  out=parent/out.name
  need(not out.exists() and not out.is_symlink(),'use a new output directory')
  cc=shutil.which(a.cc);need(cc is not None,'C driver not found')
  target=detect(cc);need((target.os,target.libc)==('linux','gnu') and target.triple.startswith('x86_64-'),'native exports currently require Linux x86-64 GNU')
  source_bytes=source.read_bytes();src=source_bytes.decode('utf-8');files={source.name:hashlib.sha256(source_bytes).hexdigest()};captured={source:source_bytes}
  def read_source(path):
   path=Path(path).resolve(strict=True)
   need(path.is_relative_to(root),'export modules must stay within source directory')
   if path not in captured:captured[path]=path.read_bytes()
   b=captured[path];files[path.relative_to(root).as_posix()]=hashlib.sha256(b).hexdigest()
   return b.decode('utf-8')
  lib=Path(__file__).resolve().parent
  c,h=generate(lib,source,src,manifest,read_source)
  prefix=manifest['prefix'];soname='lib'+prefix+('.a' if a.format=='static' else '.so')
  with tempfile.TemporaryDirectory(prefix='.portal-native-export-',dir=parent) as temp:
   stage=Path(temp)/'result';stage.mkdir()
   (stage/'library.c').write_text(c);(stage/'library.h').write_text(h)
   nm=None;static_proof=None
   if a.format=='shared':
    cmd=[cc,'-std=c11','-Werror=return-type','-Werror=implicit-function-declaration','-O2','-fPIC','-fvisibility=hidden','-shared','-Wl,-z,defs','-pthread',*target.link_flags,'-I',str(lib),str(stage/'library.c'),'-o',str(stage/soname)]
    subprocess.run(cmd,capture_output=True,check=True,timeout=120)
    nm=shutil.which('nm');need(nm is not None,'nm is required to check exported native symbols')
    sym=subprocess.run([nm,'-D','--defined-only',str(stage/soname)],capture_output=True,text=True,check=True,timeout=15)
    exports={line.split()[-1] for line in sym.stdout.splitlines() if line.strip()}
   else:
    ar=shutil.which('ar');need(ar is not None,'ar is required for static native exports')
    nm=shutil.which('nm');need(nm is not None,'nm is required to check exported native symbols')
    obj=Path(temp)/'library.o'
    cmd=[cc,'-std=c11','-Werror=return-type','-Werror=implicit-function-declaration','-O2','-fPIC','-fvisibility=hidden','-fno-ident','-ffunction-sections','-fdata-sections','-pthread','-I',str(lib),'-c',str(stage/'library.c'),'-o',str(obj)]
    subprocess.run(cmd,capture_output=True,check=True,timeout=120)
    sym=subprocess.run([nm,'-g','--defined-only','--format=posix',str(obj)],capture_output=True,text=True,check=True,timeout=15)
    exports={line.split()[0] for line in sym.stdout.splitlines() if line.strip()}
    subprocess.run([ar,'rcsD',str(stage/soname),str(obj)],capture_output=True,check=True,timeout=120)
    members=subprocess.run([ar,'t',str(stage/soname)],capture_output=True,text=True,check=True,timeout=15).stdout.splitlines()
    need(members==['library.o'],'unexpected static archive members')
    archived=subprocess.run([ar,'p',str(stage/soname),'library.o'],capture_output=True,check=True,timeout=15).stdout
    need(archived==obj.read_bytes(),'static archive member differs from compiled object')
    # Link every member in isolation, without stripping or section collection, to catch unresolved runtime dependencies.
    probe=Path(temp)/'link-proof.so'
    subprocess.run([cc,'-shared','-Wl,-z,defs','-pthread','-Wl,--whole-archive',str(stage/soname),'-Wl,--no-whole-archive','-o',str(probe)],capture_output=True,check=True,timeout=120)
    psym=subprocess.run([nm,'-D','--defined-only',str(probe)],capture_output=True,text=True,check=True,timeout=15)
    need({line.split()[-1] for line in psym.stdout.splitlines() if line.strip()}==exports,'static archive link exports differ from object')
    static_proof={'format':'static','archive_member':'library.o','archive_member_sha256':hashlib.sha256(archived).hexdigest(),'link_flags':['-pthread']}
   expected={prefix+'_'+x for x in ['abi','last_error','error_size',*manifest['exports']]}
   need(exports==expected,'unexpected exported native symbol set')
   artifacts={name:hashlib.sha256((stage/name).read_bytes()).hexdigest() for name in ('library.c','library.h',soname)}
   receipt={'abi':manifest['abi'],'prefix':prefix,'exports':manifest['exports'],'target':target.triple,'manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest(),'source_files':files,'artifacts':artifacts,'symbols':sorted(exports)}
   if manifest['abi'] in (2,3,4):receipt['records']=manifest['records']
   if manifest['abi'] in (3,4):receipt['record_array_max']=ARRAY_MAX
   if manifest['abi']==4:receipt['record_layout']='flat-leaves' if ABI4_FLAT else 'nested-pod';receipt['record_leaf_max']=ABI4_MAX_LEAVES
   if static_proof is not None:receipt.update(static_proof)
   (stage/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
   publish_absent(stage,out)
  print(json.dumps(receipt,sort_keys=True));return 0
 except (ValueError,OSError,TargetError,CompilerError,subprocess.SubprocessError) as exc:
  print('portal native export: '+str(exc),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
