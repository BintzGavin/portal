#!/usr/bin/env python3
"""Managed extracted RC107 qualification; public synthetic inputs only.
Usage: python -B qualify.py OLD_RELEASE NEW_RELEASE CLANG_DRIVER
Private independent applications can rerun against each installed slot
before rollback using the same compiler build/emit-c and LT_TRACK protocol.
"""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile,shutil
base,out=map(lambda x:Path(x).resolve(),sys.argv[1:3]);clang=sys.argv[3]
old=base/'kit';new=out/'extract/Portal-Developer-Kit-1.22.0-rc.107';q=out/'qa/owning-box-maps'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
seal=json.loads((out/'seal.json').read_text())
assert digest(old/'compiler/bundle/SHA256SUMS')=='07cae8ca6cf8797c304999f491f9e67c757105e13ab0517abe0e9e8eddda370a'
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
def tracking(p,flags,src,oracle,cc,h,w,name):
 c=w/(name+'.c');c.write_bytes(emit(p,flags,src));track=c.with_suffix('.track')
 run([cc,'-std=c11','-O2','-DLT_TRACK','-I',h/'current/lib',c,'-lm','-o',track])
 z=run([track]);assert z.stdout==oracle and b'tracked blocks=0 readers=0' in z.stderr,(name,z.stdout,z.stderr)
 return z.stderr.decode().strip()
modes=[('typed',['--callables']),('graph',['--edition','graph-v1'])]
cases={'catalog':(q/'fixtures/expected.txt').read_bytes(),'key-cache':b'3,a-key,value:empty,0\n3\n2,b-key,value:empty,0\n2\n','deep':b'10000,10000,1','churn':b'450,100,157350'}
neg={'accumulate':'map_accumulate unavailable','callable':'excludes first-class callable','codec':'JSON requires','escape':'arena reference escape','field':'mutable box maps cannot be nominal fields','generic-record':'excludes generic record','key-type':'map key type must be concrete str or i64','nested-result':'box-containing wrapper','nested-vector':'box-containing wrapper','nested':'box-containing wrapper','worker':'excludes named worker','wrong-value':'expected box<Node>, got box<Other>'}
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-owning-box-map-release-') as td:
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',clang,['--cc',clang])]:
  h=Path(td)/profile;image=profile=='image';p=h/'current/bin/portal';w=Path(td)/('qa-'+profile);w.mkdir()
  old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.106',image)
  ordinary=w/'ordinary-map.portal'
  ordinary.write_text('''fn add(x:i64,d:i64)->i64{return x+d;}
fn main()->i64{
 let m:map<i64>=map_new<i64>();map_store(m,"c",3);let a:bool=map_add(m,"a",1);let b:bool=map_add(m,"a",99);map_accumulate(m,"a",0,4,add);map_store(m,"b",2);let erased:bool=map_erase(m,"c");
 if !a||b||!erased{return 1;}
 let keys:vec<str>=map_keys(m);print(get(keys,0));print(",");print(get(keys,1));print(",");print_i64(value(map_find(m,"a")));print(",");
 let r:vec<str>=map_range_keys(m,"a","z");print_i64(length(r));print(",");
 let n:map<i64,i64>=map_new<i64,i64>();map_store(n,-4,8);map_store(n,9,7);
 let ids:vec<i64>=map_range_keys(n,-10,10);print_i64(get(ids,0));print(",");print_i64(get(ids,1));print(",");
 let ok:bool=map_erase(n,-4);if !ok{return 1;}print_i64(length(map_keys_unordered(n)));return 0;
}\n''')
  ordinary_out=b'a,b,5,2,-4,9,1'
  oldqa=base/'qa/owning-box-vectors'
  old_cases=[(q/'fixtures/indexed-baseline.portal',cases['catalog']),(oldqa/'fixtures/dispatch.portal',(oldqa/'fixtures/expected.txt').read_bytes()),(oldqa/'fixtures/edits.portal',b'1,b!,2,c!,a!,a!,vector index\none:a!,empty vector\n'),(ordinary,ordinary_out)]
  baseline={}
  for mode,flags in modes:
   refusal(p,flags,q/'fixtures/catalog.portal',cc,'unsupported concrete type argument')
   baseline[mode]={s.name:emit(p,flags,s) for s,_ in old_cases}
   for src,oracle in old_cases:
    exe=w/('stock-'+mode+'-'+src.stem);build(p,flags,src,cc,exe);exact(exe,oracle)
  baseline['classic']={ordinary.name:emit(p,[],ordinary)}
  exe=w/'stock-classic';build(p,[],ordinary,cc,exe);exact(exe,ordinary_out)
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert prior!=current;check(h,'1.22.0-rc.107',image)
  apps=[];tracked=[];parity=[];refusals=[]
  for mode,flags in modes:
   for name,oracle in cases.items():
    src=q/'fixtures'/(name+'.portal');exe=w/(mode+'-'+name)
    build(p,flags,src,cc,exe);exact(exe,oracle)
    apps.append(dict(mode=mode,case=name,stdout_sha256=sha(oracle)))
    tracked.append(dict(mode=mode,case=name,tracked=tracking(p,flags,src,oracle,cc,h,w,mode+'-'+name)))
   for src,oracle in old_cases:
    code=emit(p,flags,src);assert code==baseline[mode][src.name]
    parity.append(dict(mode=mode,case=src.name,source_sha256=sha(code)))
    exe=w/('old-'+mode+'-'+src.stem);build(p,flags,src,cc,exe);exact(exe,oracle)
   for n,msg in neg.items():
    refusal(p,flags,q/'controls'/(n+'.portal'),cc,msg);refusals.append(dict(mode=mode,case=n,refused=True))
  code=emit(p,[],ordinary);assert code==baseline['classic'][ordinary.name];parity.append(dict(mode='classic',case=ordinary.name,source_sha256=sha(code)))
  exe=w/'ordinary-classic';build(p,[],ordinary,cc,exe);exact(exe,ordinary_out)
  # Cross-module checked map return and actual graph cache edit/restore.
  inc=w/'modules';shutil.copytree(q/'graph-fixture',inc);mod=inc/'nodes.portal';orig=mod.read_text()
  exe=w/'graph-incremental';cache=[]
  for n in (42,43,43,42):
   mod.write_text(orig.replace('End(42)',f'End({n})'))
   z=build(p,['--edition','graph-v1'],inc/'main.portal',cc,exe,['--incremental-dir',w/'cache'])
   exact(exe,str(n).encode())
   vals=[json.loads(line) for line in (z.stdout+z.stderr).decode().splitlines() if line.startswith('{')];assert len(vals)==1
   cache.append({k:vals[0][k] for k in ('compiled','reused')})
  assert cache[0]['compiled'] and 'nodes.portal' in cache[1]['compiled'] and 'main.portal' in cache[1]['reused'] and not cache[2]['compiled'] and not cache[3]['compiled'],cache
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.106',image)
  refusal(p,['--callables'],q/'fixtures/catalog.portal',cc,'unsupported concrete type argument')
  exe=w/'rollback';build(p,['--callables'],q/'fixtures/indexed-baseline.portal',cc,exe);exact(exe,cases['catalog'])
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.107',image)
  exe=w/'reselected';build(p,['--callables'],q/'fixtures/catalog.portal',cc,exe);exact(exe,cases['catalog'])
  row=dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,upgrade=True,rollback=True,reselection=True,old_and_current_unchanged_native_rows=18,native_exact_app_rows=apps,lifetime=tracked,legacy_parity=parity,refusals=refusals,graph_incremental_edit_restore=cache)
  rows.append(row)
  print(profile,'PASS',len(apps),'native app rows',len(tracked),'tracked rows',len(refusals),'refusals',len(parity),'exact old C parity',flush=True)
(q/'installed-lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
independent=dict(scope='Two separately frozen independent ordinary applications; private fixtures not published',native_ordinary_rows=8,tracked_rows=8,prior_baseline_refusals=4,status='passed on exact candidate before packaging',installed_rerun='not executed in this public-only qualification')
receipt=dict(seal,actual_installed_profiles=['source/GCC','image/Clang'],native_app_rows=16,old_and_current_unchanged_native_rows=36,tracked_lifetime_rows=16,refusals=48,legacy_parity_rows=18,graph_incremental_edit_restore_sequences=2,managed_upgrade_rollback_reselection='passed',independent_heldout=independent,limitations=['Existing Linux GNU GCC/Clang targets only; local typed/graph owning mutable string-key and signed-i64-key maps of immutable concrete boxes or box-containing ordinary nominals, ordinary keyed operations and direct or one-layer checked results. No arbitrary key type, accumulator, nested or nominal-field collections, serialization, generic records, foreign ABI, classic box-map feature, mutable box reference, callable/worker/native/retained/policy coexistence expansion.','No performance claim.'],evidence_sha256={p.relative_to(out/'qa').as_posix():digest(p) for p in sorted(q.rglob('*')) if p.is_file()})
(out/'qa/release-qualification-rc107.json').write_text(json.dumps(receipt,indent=2)+'\n')
(q/'EVIDENCE.md').write_text('''# Owning maps of immutable boxed values
The selected compiler adds owning mutable string-keyed and signed-i64-keyed
maps of immutable concrete boxes or ordinary box-containing nominal values.
The public synthetic catalog uses ordinary generic lookup and storage,
checked/direct returns, child region promotion, deferred alias mutation,
and independent key snapshots/ranges. Its exact output matches the previous
RC106 indexed-vector workaround; the direct map avoids parallel collections
and manual slot management. In the measured example, direct map source is
2,683 bytes versus 3,435 bytes for the workaround; no speed claim.
The public key-cache, shared 10,000-node graph, and growth/churn fixtures
qualify key removal, stable snapshots, alias-preserving promotion and tracked
cleanup. Extracted managed source/GCC and image/Clang installations passed
native and tracked fixtures, unchanged ordinary map and box-vector native
outputs and emitted C, targeted refusals, real graph incremental edit/restore
and upgrade, rollback and reselection. See
[installed qualification](installed-lifecycle.json).
Two separately frozen independent applications passed eight native and eight
tracked rows on exact candidate source; stock RC106 refused the new feature
in four corresponding controls. Their private fixtures are not included and
were not rerun through the extracted installer in this public qualification.
No arbitrary key type, accumulator, nested or nominal-field collections,
serialization, generic records, foreign ABI, classic, mutable box references,
callable/worker/native/retained/policy coexistence expansion or performance claim.
''')
prior=(base/'RELEASE-QUALIFICATION.md').read_text();anchor='<!-- BEGIN CURRENT RELEASE PROOF -->';end='<!-- END CURRENT RELEASE PROOF -->'
assert prior.count(anchor)==prior.count(end)==1
front,body=prior.split(anchor);marker,tail=body.split(end);assert '**Current recorded release: 1.22.0-rc.106.**' in marker
prev=marker.strip().replace('**Current recorded release: 1.22.0-rc.106.**','**Previous recorded release: 1.22.0-rc.106.**')
now=f'**Current recorded release: 1.22.0-rc.107.** [Qualification](qa/release-qualification-rc107.json) and [owning immutable box-map evidence](qa/owning-box-maps/EVIDENCE.md) cover local typed/graph owning maps, normal keyed operations and checked results. Verified source bundle manifest SHA-256: {seal["source_manifest_sha256"]}.'
summary='Both extracted managed source/GCC and image/Clang passed 16 native candidate apps, 16 tracked rows, 36 stock/current unchanged map/vector native rows, 48 refusal rows, 18 generated-C parity checks, graph incremental edit/restore and upgrade, rollback and reselection. Two separately frozen independent applications passed eight native and eight tracked rows on exact candidate source, with four stock feature refusals. Two deterministic unsigned archives matched SHA-256 '+seal['archive_sha256']+'. No new foreign ABI or performance claim.'
(out/'RELEASE-QUALIFICATION.md').write_text(front+anchor+'\n'+now+'\n'+end+'\n\n'+summary+'\n\n### Previous RC106 qualification\n\n'+prev+tail)
