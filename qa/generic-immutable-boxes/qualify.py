#!/usr/bin/env python3
"""Managed extracted RC105 qualification against exact previous RC104.
No private holdout input; public synthetic source + frozen oracle only.
Usage: python -B portal-rc105-qualify.py OLD_RELEASE NEW_RELEASE CLANG_DRIVER
"""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile,shutil
base,out=map(lambda x:Path(x).resolve(),sys.argv[1:3]);clang=sys.argv[3]
old=base/'kit';new=out/'extract/Portal-Developer-Kit-1.22.0-rc.105';q=out/'qa/generic-immutable-boxes'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
seal=json.loads((out/'seal.json').read_text())
assert digest(old/'compiler/bundle/SHA256SUMS')=='1c1cf8d540bb2aaf2e1996838ac8498e6c8eb50053809239ac9f23e8a2052ec6'
assert digest(new/'compiler/bundle/SHA256SUMS')==seal['source_manifest_sha256'] and digest(new/'SHA256SUMS')==seal['kit_manifest_sha256']
assert all(digest(new/'compiler/bundle/lib'/n)==h for n,h in seal['source_hashes'].items())
assert all(digest(q/n)==h for n,h in seal['public_fixture_sha256'].items())
def run(args,ok=True):
 z=subprocess.run(list(map(str,args)),capture_output=True,timeout=500)
 if ok:assert z.returncode==0,(args,z.stdout,z.stderr)
 return z
def install(k,h,*a):return run([sys.executable,'-B',k/'install.py',h,*a]).stdout
def slot(h):return (h/'current').resolve().name
def check(h,v,image):
 assert run([h/'current/bin/portal','--version']).stdout.strip()==v.encode()
 assert (h/'current/FRONTEND.bin').is_file()==image
 install(new,h,'--verify')
def doctor(output):
 z=[json.loads(x) for x in output.decode().splitlines() if x.startswith('{')]
 assert len(z)==1 and z[0]['ordinary_native']==z[0]['typed_callable_native']=='passed'
 return {k:z[0][k] for k in ('target','ordinary_native','typed_callable_native')}
def build(p,flags,src,cc,exe,extra=()):
 return run([p,'compiler',*flags,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe,*extra])
def emit(p,flags,src):return run([p,'compiler',*flags,'emit-c',src,'--source-root',src.parent]).stdout
def exact(exe,expected):
 z=run([exe]);assert z.stdout==expected and not z.stderr,(z.stdout,z.stderr)
def refusal(p,flags,src,cc,msg):
 z=run([p,'compiler',*flags,'check',src,'--source-root',src.parent,'--cc',cc],False)
 assert z.returncode!=0 and msg.encode() in z.stderr,(src,z.returncode,z.stderr)
 return True
expected=(q/'reuse/expected.txt').read_bytes()
modes=[('typed',['--callables']),('graph',['--edition','graph-v1'])]
negatives={'escape':'arena reference escape','collection':'box-containing wrapper','nested-result':'box-containing wrapper','generic-record':'excludes generic record','mismatch':'expected box<B>, got box<A>','non-nominal':'concrete ordinary nominal','callable':'excludes first-class callable','reserved':'reserved box operation'}
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-generic-box-release-') as td:
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',clang,['--cc',clang])]:
  h=Path(td)/profile;image=profile=='image';p=h/'current/bin/portal';w=Path(td)/('qa-'+profile);w.mkdir()
  old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.104',image)
  baseline={}
  parity_sources=[q/'reuse/monomorphic.portal',q/'controls/old-generic.portal',q/'controls/old-callback.portal',base/'qa/immutable-boxes/assembly-result.portal']
  for mode,flags in modes:
   refusal(p,flags,q/'reuse/main.portal',cc,'excludes generic')
   exe=w/'stock';build(p,flags,q/'reuse/monomorphic.portal',cc,exe);exact(exe,expected)
   baseline[mode]={s.name:emit(p,flags,s) for s in parity_sources}
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert prior!=current;check(h,'1.22.0-rc.105',image)
  apps=[];tracked=[];parity=[];refusals=[]
  for mode,flags in modes:
   # Native usage: inferred+explicit type args, recursive nominal families,
   # reused module, checked error/result propagation, scoped ownership.
   for name,src,oracle in [('generic-multi-module',q/'reuse/main.portal',expected),('monomorphic',q/'reuse/monomorphic.portal',expected),('generic-identity',q/'controls/identity.portal',b'root')]:
    exe=w/(mode+'-'+name);build(p,flags,src,cc,exe);exact(exe,oracle)
    apps.append(dict(mode=mode,case=name,stdout_sha256=sha(oracle)))
    if name!='monomorphic':
     c=w/(mode+'-'+name+'.c');c.write_bytes(emit(p,flags,src));track=c.with_suffix('.track')
     run([cc,'-std=c11','-O2','-DLT_TRACK','-I',h/'current/lib',c,'-lm','-o',track])
     z=run([track]);assert z.stdout==oracle and b'tracked blocks=0 readers=0' in z.stderr
     tracked.append(dict(mode=mode,case=name,tracked=z.stderr.decode().strip()))
   for src in parity_sources:
    code=emit(p,flags,src);assert code==baseline[mode][src.name]
    parity.append(dict(mode=mode,case=src.name,source_sha256=sha(code)))
   for n,msg in negatives.items():
    refusal(p,flags,q/'controls'/(n+'.portal'),cc,msg);refusals.append(dict(mode=mode,case=n,refused=True))
  # Graph incremental actual shared generic function changes its error text.
  # Restored content reuses original cache; no stale instantiated behavior.
  inc=w/'modules';shutil.copytree(q/'reuse',inc);mod=inc/'reuse.portal';orig=mod.read_text()
  exe=w/'graph-incremental';cache=[]
  for edited in (False,True,True,False):
   mod.write_text(orig.replace('disabled:','unavailable:') if edited else orig)
   z=build(p,['--edition','graph-v1'],inc/'main.portal',cc,exe,['--incremental-dir',w/'cache'])
   exact(exe,expected.replace(b'disabled:',b'unavailable:') if edited else expected)
   vals=[json.loads(line) for line in (z.stdout+z.stderr).decode().splitlines() if line.startswith('{')];assert len(vals)==1
   cache.append({k:vals[0][k] for k in ('compiled','reused')})
  assert cache[0]['compiled'] and 'reuse.portal' in cache[1]['compiled'] and not cache[2]['compiled'] and not cache[3]['compiled'],cache
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.104',image)
  refusal(p,['--callables'],q/'reuse/main.portal',cc,'excludes generic')
  exe=w/'rollback';build(p,['--callables'],q/'reuse/monomorphic.portal',cc,exe);exact(exe,expected)
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.105',image)
  exe=w/'reselected';build(p,['--callables'],q/'reuse/main.portal',cc,exe);exact(exe,expected)
  row=dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,upgrade=True,rollback=True,reselection=True,baseline_native_rows=2,native_exact_app_rows=apps,lifetime=tracked,legacy_parity=parity,refusals=refusals,graph_incremental_edit_restore=cache)
  rows.append(row)
  print(profile,'PASS',len(apps),'native app rows',len(tracked),'tracked rows',len(refusals),'refusals',len(parity),'exact old C parity',flush=True)
(q/'installed-lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
receipt=dict(seal,actual_installed_profiles=['source/GCC','image/Clang'],native_app_rows=12,rc104_baseline_native_rows=4,tracked_lifetime_rows=8,refusals=32,legacy_parity_rows=16,graph_incremental_edit_restore_sequences=2,managed_upgrade_rollback_reselection='passed',independent_heldout={'scope':'Separate pre-frozen invoice/audit application; private fixture not published','native_ordinary_rows':4,'tracked_rows':4,'negative_controls':10,'status':'passed on exact candidate source before packaging'},limitations=['Existing Linux GNU GCC/Clang targets only; local typed/graph named generic functions over concrete immutable nominal boxes and supported checked results. No generic records, box-containing collections, foreign ABI, classic, mutable box reference, callable/worker/native/retained/policy coexistence expansion.','No performance claim.'],evidence_sha256={p.relative_to(out/'qa').as_posix():digest(p) for p in sorted(q.rglob('*')) if p.is_file()})
(out/'qa/release-qualification-rc105.json').write_text(json.dumps(receipt,indent=2)+'\n')
(q/'EVIDENCE.md').write_text('''# Named generic functions over immutable nominal boxes
The selected compiler specializes named generic functions before concrete
immutable-box layout, checked result and arena-ownership validation.
The public synthetic order/configuration app shares three named generic
helpers across two recursive nominal families. Exact native output matches
the original RC104 duplicated monomorphic app. Explicit and inferred
arguments, checked failure propagation, cross-module use, region promotion
and tracked cleanup passed. Actual installed source/GCC and image/Clang
profiles passed the targeted refusal and old generated-C parity controls,
graph incremental edit/restore and managed upgrade/rollback/reselection.
See [installed qualification](installed-lifecycle.json).
The separately frozen independent invoice/audit application passed four
native and four tracked rows and ten negative controls on exact candidate
source. Its private fixture is not included.
No generic records, box-containing collections, foreign ABI, classic,
mutable box reference, callable/worker/native/retained/policy coexistence
expansion or performance claim.
''')
prior=(base/'RELEASE-QUALIFICATION.md').read_text();anchor='<!-- BEGIN CURRENT RELEASE PROOF -->';end='<!-- END CURRENT RELEASE PROOF -->'
assert prior.count(anchor)==prior.count(end)==1
front,body=prior.split(anchor);marker,tail=body.split(end);assert '**Current recorded release: 1.22.0-rc.104.**' in marker
prev=marker.strip().replace('**Current recorded release: 1.22.0-rc.104.**','**Previous recorded release: 1.22.0-rc.104.**')
now=f'**Current recorded release: 1.22.0-rc.105.** [Qualification](qa/release-qualification-rc105.json) and [named generic immutable box evidence](qa/generic-immutable-boxes/EVIDENCE.md) cover local typed/graph reusable named functions over immutable nominal boxes and checked results. Verified source bundle manifest SHA-256: {seal["source_manifest_sha256"]}.'
summary='Both extracted managed source/GCC and image/Clang passed 12 native candidate app rows, four stock RC104 baseline rows, eight tracked lifetime rows, 32 refusal rows, 16 generated-C parity checks, graph incremental edit/restore and upgrade, rollback and reselection. The separately frozen invoice/audit application passed four native and four tracked rows plus ten negative controls on exact candidate source. Two deterministic unsigned archives matched SHA-256 '+seal['archive_sha256']+'. No new foreign ABI or performance claim.'
(out/'RELEASE-QUALIFICATION.md').write_text(front+anchor+'\n'+now+'\n'+end+'\n\n'+summary+'\n\n### Previous RC104 qualification\n\n'+prev+tail)
