#!/usr/bin/env python3
"""Verify the extracted selected ABI4 kit using managed source and image installs."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,tempfile,re
parser=argparse.ArgumentParser()
for k in ('prior-kit','kit','out'):parser.add_argument('--'+k,type=Path,required=True)
parser.add_argument('--clang',required=True);parser.add_argument('--clangxx',required=True);a=parser.parse_args()
f=Path(__file__).resolve().parent;old=a.prior_kit.resolve();new=a.kit.resolve()
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
assert digest(old/'compiler/bundle/SHA256SUMS')=='404bf622acd154c604f166f9ed70f694d9324c4fe08a30319955d241280db0d1'
assert digest(new/'compiler/bundle/SHA256SUMS')=='c5bc079f36b2b8d0bba8aeea425258449e446e8159fa994adcd759bc40fb8bd5'
manifest=json.loads((f/'frozen-files.json').read_text())
for row in manifest['files']:
 b=(f/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256']
def run(cmd,success=True):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120)
 if success:assert z.returncode==0,(cmd,z.stdout,z.stderr)
 return z
def install(k,h,*flags):return run([sys.executable,'-B',k/'install.py',h,*flags]).stdout
def slot(h):return (h/'current').resolve().name
def check(h,version,image):
 P=h/'current/bin/portal';assert run([P,'--version']).stdout.strip()==version.encode()
 assert (h/'current/FRONTEND.bin').is_file()==image
 install(new,h,'--verify')
def doctor(data):
 z=[json.loads(x)for x in data.decode().splitlines()if x.startswith('{')]
 assert len(z)==1 and z[0]['ordinary_native']==z[0]['typed_callable_native']=='passed'
 return {k:z[0][k]for k in ('target','ordinary_native','typed_callable_native')}
def export(P,cc,name,out,fmt='shared'):
 z=run([P,'native','export',f/(name+'.portal'),'--manifest',f/(name+'.json' if name!='observations' else 'manifest.json'),'--out',out,'--cc',cc,'--format',fmt])
 r=json.loads(z.stdout)
 assert all(digest(out/k)==v for k,v in r['artifacts'].items())
 assert r['target'].startswith('x86_64-') and r['target'].endswith('-linux-gnu')
 return r
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-abi4-install-') as td:
 d=Path(td)
 for profile,flag,cc,cxx,opt in [('source','--source-only','gcc','g++',[]),('image','--precompile',a.clang,a.clangxx,['--cc',a.clang])]:
  h=d/profile;image=profile=='image';old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.101',image)
  P=h/'current/bin/portal';parity={}
  for abi in (1,2,3):
   loc=d/f'{profile}-old-{abi}';r=export(P,cc,'abi'+str(abi),loc);assert r['abi']==abi
   assert run([sys.executable,f/'legacy_client.py',abi,loc]).stdout==f'PASS ABI {abi}\n'.encode()
   parity[abi]={'c':r['artifacts']['library.c'],'h':r['artifacts']['library.h'],'symbols':r['symbols']}
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert current!=prior;check(h,'1.22.0-rc.102',image)
  for abi in (1,2,3):
   loc=d/f'{profile}-new-{abi}';r=export(P,cc,'abi'+str(abi),loc);assert r['abi']==abi
   assert parity[abi]=={'c':r['artifacts']['library.c'],'h':r['artifacts']['library.h'],'symbols':r['symbols']}
   assert run([sys.executable,f/'legacy_client.py',abi,loc]).stdout==f'PASS ABI {abi}\n'.encode()
  native=[]
  for fmt,ext in [('shared','so'),('static','a')]:
   loc=d/f'{profile}-abi4-{fmt}';r=export(P,cc,'observations',loc,fmt)
   assert r['abi']==4 and r['record_layout']=='nested-pod' and r['record_leaf_max']==128 and r['record_array_max']==8192
   expected={'observed_'+x for x in ['abi','last_error','error_size',*json.loads((f/'manifest.json').read_text())['exports']]}
   assert set(r['symbols'])==expected
   lib=loc/f'libobserved.{ext}'
   for language,driver,languageflag in [('C11',cc,'c'),('C++11',cxx,'c++')]:
    exe=loc/f'client-{languageflag}'
    run([driver,'-std='+('c11' if languageflag=='c' else 'c++11'),'-x',languageflag,'-O2','-I',loc,f/'native_client.c','-x','none',lib,'-Wl,-rpath,'+str(loc),'-pthread','-o',exe])
    z=run([exe]);assert z.stderr==b'' and z.stdout==b'PASS 16475 assertions size=48 align=8\n'
    native.append({'format':fmt,'language':language,'assertions':16475,'header_sha256':r['artifacts']['library.h'],'library_sha256':r['artifacts'][lib.name]})
   if fmt=='shared':
    z=run([sys.executable,f/'python_client.py',lib]);assert b'ctypes 16483 assertions 48 bytes align 8\n' in z.stdout and not z.stderr
    native.append({'format':fmt,'language':'Python ctypes','assertions':16483,'header_sha256':r['artifacts']['library.h'],'library_sha256':r['artifacts'][lib.name]})
  refusals=[]
  for n,message in [('unsupported','ABI record fields'),('effect','excludes side effects'),('oversized','exceeds scalar leaf limit')]:
   loc=d/f'{profile}-refuse-{n}';z=run([P,'native','export',f/(n+'.portal'),'--manifest',f/(n+'.json'),'--out',loc,'--cc',cc],False)
   assert z.returncode!=0 and message.encode() in z.stderr and not loc.exists()
   refusals.append(n)
  positive=[]
  for n in ('deep','single','collision'):
   loc=d/f'{profile}-{n}';r=export(P,cc,n,loc);assert r['abi']==4;positive.append(n)
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.101',image)
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.102',image)
  rows.append(dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,legacy_parity=parity,native_consumers=native,refusals=refusals,positive_exports=positive,upgrade=True,rollback=True,reselection=True))
  print('PASS installed',profile,Path(cc).name,len(native),'actual native consumer builds/runs',flush=True)
a.out.write_text(json.dumps(rows,indent=2)+'\n')
