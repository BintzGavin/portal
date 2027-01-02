#!/usr/bin/env python3
"""Re-qualify recovered RC103 source with actual extracted source/image installs."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,tempfile,struct
p=argparse.ArgumentParser()
p.add_argument('--base',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--clang',required=True)
a=p.parse_args();base=a.base.resolve();candidate=a.candidate.resolve();old=base/'kit';new=candidate/'extract/Portal-Developer-Kit-1.22.0-rc.103';q=candidate/'qa/native-width-callables'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
seal=json.loads((candidate/'seal.json').read_text());sdk=seal['source_manifest_sha256'];ks=seal['kit_manifest_sha256'];archive=seal['archive_sha256']
assert digest(old/'compiler/bundle/SHA256SUMS')=='c5bc079f36b2b8d0bba8aeea425258449e446e8159fa994adcd759bc40fb8bd5'
assert digest(new/'compiler/bundle/SHA256SUMS')==sdk and digest(new/'SHA256SUMS')==ks
assert all(digest(new/'compiler/bundle/lib'/n)==h for n,h in seal['source_hashes'].items())
m=json.loads((q/'frozen.json').read_text());assert digest(q/'frozen.json')=='dbf4951122c85794c73e8afaa3c37ef66da7a8bf72936f4c3a044bf26e8537eb'
for row in m['files']:
 b=(q/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256']
modes=[('typed',['--callables']),('graph',['--edition','graph-v1'])]
def run(cmd,success=True,cwd=None):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,cwd=cwd,timeout=120)
 if success:assert z.returncode==0,(cmd,z.stdout,z.stderr)
 return z
def install(k,h,*flags):return run([sys.executable,'-B',k/'install.py',h,*flags]).stdout
def slot(h):return (h/'current').resolve().name
def check(h,version,image):
 P=h/'current/bin/portal';assert run([P,'--version']).stdout.strip()==version.encode()
 assert (h/'current/FRONTEND.bin').is_file()==image;install(new,h,'--verify')
def doctor(data):
 z=[json.loads(x)for x in data.decode().splitlines()if x.startswith('{')]
 assert len(z)==1 and z[0]['ordinary_native']==z[0]['typed_callable_native']=='passed'
 return {k:z[0][k]for k in ('target','ordinary_native','typed_callable_native')}
def emit(P,flags,src,root=q):return run([P,'compiler',*flags,'emit-c',src,'--source-root',root]).stdout
def build(P,cc,flags,src,root,exe,extra=()):
 return run([P,'compiler',*flags,'build',src,'--source-root',root,'--cc',cc,'--opt','O2','-o',exe,*extra])
def export_abi4(P,cc,dst):
 z=run([P,'native','export',q/'observations.portal','--manifest',q/'manifest.json','--out',dst,'--cc',cc]);r=json.loads(z.stdout);assert r['abi']==4
 return {k:r['artifacts'][k]for k in ('library.c','library.h')}|{'symbols':r['symbols']}
def snapshot_package(proj):
 files={str(p.relative_to(proj)):digest(p)for p in proj.rglob('*')if p.is_file()and(any(x in p.parts for x in('.portal-vendor','.livetick-vendor'))or p.name in('portal.lock.json','livetick.lock.json'))}
 assert files,list(proj.iterdir());return files
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-width-callables-install-') as td:
 d=Path(td);edge=d/'edges.bin';edge.write_bytes(struct.pack('<8I8Q',0,0x80000000,1,0x80000001,0x007fffff,0x00800000,0x7f7fffff,0xff7fffff,0,0x8000000000000000,1,0x8000000000000001,0x000fffffffffffff,0x0010000000000000,0x7fefffffffffffff,0xffefffffffffffff))
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',a.clang,['--cc',a.clang])]:
  h=d/profile;image=profile=='image'
  old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.102',image)
  P=h/'current/bin/portal';old_c={mode:sha(emit(P,flags,q/'legacy.portal'))for mode,flags in modes}
  prior_abi=export_abi4(P,cc,d/f'{profile}-prior-abi4')
  proj=d/f'{profile}-catalog';run([P,'--edition','graph-v1','new',proj]);run([P,'--project',proj,'add-stdlib','collections'])
  main=proj/'src/main.portal';assert main.is_file();main.write_bytes((q/'package-legacy.portal').read_bytes());pins=snapshot_package(proj)
  pkgexe=d/f'{profile}-legacy-pkg';build(P,cc,['--edition','graph-v1'],main,proj,pkgexe);assert run([pkgexe]).stdout==b'123'
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert current!=prior;check(h,'1.22.0-rc.103',image)
  P=h/'current/bin/portal';parity={mode:sha(emit(P,flags,q/'legacy.portal'))for mode,flags in modes};assert parity==old_c
  assert export_abi4(P,cc,d/f'{profile}-new-abi4')==prior_abi
  build(P,cc,['--edition','graph-v1'],main,proj,pkgexe);assert run([pkgexe]).stdout==b'123' and snapshot_package(proj)==pins
  main.write_text((q/'telemetry.portal').read_text().replace('use "collections.portal"','use "pkg:collections"'))
  build(P,cc,['--edition','graph-v1'],main,proj,pkgexe);assert run([pkgexe]).stdout==(q/'telemetry.stdout').read_bytes() and snapshot_package(proj)==pins
  passed=[];negatives=[]
  for mode,flags in modes:
   for case in m['contracts']:
    exe=d/f'{profile}-{mode}-{case["source"]}';build(P,cc,flags,q/case['source'],q,exe);z=run([exe]);want=(q/case['stdout']).read_bytes();assert z.stdout==want and not z.stderr
    passed.append({'mode':mode,'case':case['source'],'stdout_sha256':sha(z.stdout)})
   for key,want,args in [('edges',edge.read_bytes(),[edge]),('higher-order',b'',[])]:
    exe=d/f'{profile}-{mode}-{key}';build(P,cc,flags,q/(key+'.portal'),q,exe);z=run([exe,*args]);assert z.stdout==want and not z.stderr;passed.append({'mode':mode,'case':key,'stdout_sha256':sha(z.stdout)})
   for key,message in [('capture-mutable','mutable capture forbidden'),('capture-vector','owned/reference capture forbidden'),('return-vector','fixed-width callable vector results'),('worker','forbidden effect __pc_new'),('native-capture','fixed-width callable captures'),('native-signature','fixed-width callable signatures')]:
    z=run([P,'compiler',*flags,'check',q/(key+'.portal'),'--source-root',q,'--cc',cc],False);assert z.returncode!=0 and message.encode()in z.stderr
    negatives.append({'mode':mode,'case':key,'refused':True})
  code=emit(P,['--callables'],q/'calibration.portal');cfile=d/f'{profile}-tracked.c';cfile.write_bytes(code);exe=d/f'{profile}-tracked'
  run([cc,'-std=c11','-O2','-DLT_TRACK','-I',h/'current/lib',cfile,'-lm','-o',exe]);z=run([exe]);assert z.stdout==(q/'calibration.stdout').read_bytes() and b'tracked blocks=0 readers=0'in z.stderr
  tracked=z.stderr.decode().strip()
  work=d/f'{profile}-toggle';work.mkdir();main2=work/'main.portal';inc=work/'inc';out=work/'app';cache=[]
  for variant in ('old','new','new','old'):
   main2.write_bytes((q/(variant+'.portal')).read_bytes())
   z=build(P,cc,['--edition','graph-v1'],main2,work,out,['--incremental-dir',inc]);assert run([out]).stdout==b'42'
   receipts=[json.loads(line)for line in(z.stdout+z.stderr).decode().splitlines()if line.startswith('{')];assert len(receipts)==1,(z.stdout,z.stderr)
   receipt=receipts[0];cache.append({'compiled':receipt['compiled'],'reused':receipt['reused']})
  assert [bool(r['compiled'])for r in cache]==[True,True,False,False]
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.102',image)
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.103',image)
  rows.append(dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,native_cases=passed,refusals=negatives,old_emitted_c_parity=parity,prior_abi4_parity=prior_abi,package_pin_sha256=sha(json.dumps(pins,sort_keys=True).encode()),package_legacy_and_width_consumer=True,tracked_lifetime=tracked,incremental=cache,upgrade=True,rollback=True,reselection=True))
  print('PASS recovered installed',profile,Path(cc).name,len(passed),'native exact applications and controls',flush=True)
assert len(rows)==2 and rows[0]['package_pin_sha256']==rows[1]['package_pin_sha256']
(q/'installed-lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
# Publishable receipt only after actual recovered version checks above.
(q/'EVIDENCE.md').write_text('''# Local native-width callable values

The exact selected implementation adds native fixed-width numeric local callable signatures, checked scalar/plain-record results, and immutable plain scalar/record captures to the typed and graph-v1 compiler. New tagged internal DAG slots retain native values and the existing region promotion logic. Earlier programs without new slots retain their emitted C. This is a language capability, not a performance claim.

The [original frozen applications](frozen.json) and [telemetry](telemetry.portal), [calibration](calibration.portal) and [legacy callable](legacy.portal) sources are public synthetic fixtures. Their oracle manifest is identical to the frozen original before candidate implementation. Finite binary32/binary64 edge bits are regenerated by the [managed install runner](installed-lifecycle.py), which also checks actual existing package consumers, native ABI4 C/header/symbol parity, graph incremental edit/restore and zero tracked region allocations remaining. Six focused refusal cases preserve native-bound and retained callback, worker, mutable/reference and width-bearing vector result limits.

After recovering the exact four selected source files from the public RC102 baseline, a new versioned release archive was built and installed. Both extracted source/GCC and image/Clang profiles passed 20 native exact applications and controls, 24 refusals, previous callable generated-C parity, old ABI4 C/header/symbol parity, pinned collections package identity and old/new consumers, tracked lifetime cleanup, incremental edit/restore, and managed RC102 upgrade, rollback and reselection. See [actual installed receipt](installed-lifecycle.json). This receipt measures the reconstructed release, not the previously lost archive.

No new foreign ABI, native-bound or retained callback, worker callable effect, mutable/reference capture, width-bearing vector result callback, generic-record materialization or target support is introduced. Existing Linux GNU GCC/Clang target only.
''')
receipt={'release':'1.22.0-rc.103','baseline':'d79ec4b6e6f4b98cbc544cab2a62c940caab00a1','source_manifest_sha256':sdk,'kit_manifest_sha256':ks,'unsigned_source_archive_sha256':archive,'reconstructed_release_after_attachment_loss':True,'exact_recovered_source_sha256':seal['source_hashes'],'scope':'Local typed/graph native numeric callable signatures, checked scalar/plain-record results, immutable numeric/plain-record captures, exact tagged internal slots. Existing ABI/package/worker/native retained/reference boundaries.','actual_recovered_qualification':{'independently_rebuilt_and_verified_unsigned_archives':2,'installed_profiles':['source/GCC','image/Clang19'],'native_app_and_control_rows':sum(len(r['native_cases'])for r in rows),'negative_boundary_rows':sum(len(r['refusals'])for r in rows),'legacy_C_parity_rows':4,'prior_ABI4_parity_profiles':2,'pinned_package_old_new_consumers_profiles':2,'tracked_cleanup_profiles':2,'incremental_edit_restore_sequences':2,'managed_upgrade_rollback_reselection':'pass'},'historical_separate_pre_loss_observation':{'independent_heldout_native_rows':4,'reexecuted_on_exact_recovered_source':True,'reexecuted_native_rows':4,'reexecuted_base_refusal_rows':4,'private_fixtures_not_distributed':True,'source_exact_match_to_previous_qualification':True},'limitations':['Linux x86-64 GNU GCC/Clang only. No foreign ABI, native-bound/retained callback, worker callable effect, mutable/reference capture, width-bearing vector-result callback or generic-record materialization expansion.','No throughput claim.','Original lost release archive bytes are not claimed.'],'evidence_sha256':{x.relative_to(candidate/'qa').as_posix():digest(x)for x in sorted(q.iterdir())if x.is_file()}}
qual=candidate/'qa/release-qualification-rc103.json';qual.write_text(json.dumps(receipt,indent=2)+'\n')
prior=(base/'RELEASE-QUALIFICATION.md').read_text();anchor='<!-- BEGIN CURRENT RELEASE PROOF -->';end='<!-- END CURRENT RELEASE PROOF -->'
assert prior.count(anchor)==prior.count(end)==1
front,body=prior.split(anchor);marker,tail=body.split(end);assert '**Current recorded release: 1.22.0-rc.102.**'in marker
prev=marker.strip().replace('**Current recorded release: 1.22.0-rc.102.**','**Previous recorded release: 1.22.0-rc.102.**')
now=f'**Current recorded release: 1.22.0-rc.103.** [Qualification](qa/release-qualification-rc103.json) and [native-width callable evidence](qa/native-width-callables/EVIDENCE.md) cover local exact numeric callable signatures and immutable captures. Reconstructed and verified source bundle manifest SHA-256: {sdk}.'
paragraph=f'Recovered exact selected four-file source passed fresh extracted managed source/GCC and image/Clang native applications, finite bits, negative boundaries, prior generated-C/ABI4 parity, actual pinned package identity and old/new consumers, native cleanup, graph edit/reuse, and upgrade/rollback/reselection. Both freshly built unsigned archives matched SHA-256 {archive}. No new target, native-bound or retained callback, worker callable or foreign ABI expansion and no throughput claim.'
history=candidate/'RELEASE-QUALIFICATION.md';history.write_text(front+anchor+'\n'+now+'\n'+end+'\n\n'+paragraph+'\n\n### Previous RC102 qualification\n\n'+prev+tail)
kit=candidate/'kit'
files=[x for x in sorted(kit.rglob('*'))if x.is_file()and(not(base/x.relative_to(candidate)).is_file()or x.read_bytes()!=(base/x.relative_to(candidate)).read_bytes())]+[history,qual,*sorted(x for x in q.iterdir()if x.is_file())]
changes=[]
for x in files:
 b=x.read_bytes();assert not any(t in b for t in(b'/workspace/'+b'scratch/',b'/home/'+b'agent/',b'/agent_'+b'notes/',b'sandbox'+b':/',b'recovery-'+b'1917',b'portal-rc102-width-callables-'+b'heldout-two')),x
 changes.append(dict(path=x.relative_to(candidate).as_posix(),sha256=sha(b),git_blob=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest(),bytes=len(b),mode='100755'if x.stat().st_mode&0o111 else '100644'))
(candidate/'changes.json').write_text(json.dumps({'baseline':'d79ec4b6e6f4b98cbc544cab2a62c940caab00a1','paths':changes},indent=2)+'\n')
print(json.dumps({'source_manifest_sha256':sdk,'kit_manifest_sha256':ks,'archive_sha256':archive,'changes_sha256':digest(candidate/'changes.json'),'qualification_sha256':digest(qual),'changed_paths':len(changes)},indent=2))

