#!/usr/bin/env python3
"""Local extracted RC106 source/image qualification; no network or publication.
Usage: python -B qualify.py OLD_RELEASE NEW_RELEASE CLANG_DRIVER [HELDOUT_DIR]
The optional separately frozen synthetic heldout is not part of public source.
"""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile,shutil
base,out=map(lambda x:Path(x).resolve(),sys.argv[1:3]);clang=sys.argv[3]
held=Path(sys.argv[4]).resolve() if len(sys.argv)==5 else None
old=base/'kit';new=out/'extract/Portal-Developer-Kit-1.22.0-rc.106';q=out/'qa/owning-box-vectors'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
seal=json.loads((out/'seal.json').read_text())
assert digest(old/'compiler/bundle/SHA256SUMS')=='c993440231a3b3bfd4819d96b8fc1a6a82a9bece2aba31973da724bcb64b8939'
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
cases={'dispatch':(q/'fixtures/expected.txt').read_bytes(),'edits':b'1,b!,2,c!,a!,a!,vector index\none:a!,empty vector\n','defer-alias':b'2,deferred!\n','deep':b'20000,20000','enums':b'old!new!'}
neg={'nested':'box-containing wrapper','field':'mutable box vectors cannot be nominal fields','map':'box-containing wrapper','reuse':'vec_reuse requires','filled':'vec_filled<T> requires','escape':'arena reference escape','nested-result':'box-containing wrapper','callable':'excludes first-class callable','sort':'expected ordered numeric or string vector','worker':'excludes named worker','generic-record':'excludes generic record','codec':'JSON requires'}
held_pins={'main.portal':'ed4f9f84df5254897a72c800e5accfac4f8984e55eb1ee7c106bb76641f4f8de','oracle.py':'034870b070e5e50ca648ed47d3744adf54a844e4bd46d2d177f0a45ded8a45fc','swap-optional.portal':'d5f65e2696ba3741c8528e28330374a242aa9911fc397ac0d1d21033a6acec8b','expected.txt':'757ced33aeaad35aef0dc49c3869d320949259df42f25174c88db7b4303c971b','expected-swap.txt':'6db7ad09f7362e16e64c66fc2375a1d7be85021f8086b2422a19d877c72d4ba8'}
if held:
 assert all(digest(held/n)==h for n,h in held_pins.items())
 assert run([sys.executable,'-B',held/'oracle.py']).stdout==(held/'expected.txt').read_bytes()
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-owning-box-vector-release-') as td:
 for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',clang,['--cc',clang])]:
  h=Path(td)/profile;image=profile=='image';p=h/'current/bin/portal';w=Path(td)/('qa-'+profile);w.mkdir()
  old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.105',image)
  ordinary=w/'ordinary-vector.portal'
  ordinary.write_text('''fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);push(v,3);let i:i64=value(try_insert(v,1,2));let x:i64=value(try_remove(v,0));let n:i64=value(try_extend(v,v));vec_swap(v,1,2);let t:i64=value(try_pop(v));print_i64(i);print(",");print_i64(x);print(",");print_i64(n);print(",");print_i64(t);print(",");print_i64(length(v));return 0;}\n''')
  ordinary_out=b'1,1,2,3,3'
  oldqa=base/'qa/generic-immutable-boxes'
  parity_sources=[oldqa/'reuse/main.portal',oldqa/'reuse/monomorphic.portal',oldqa/'controls/old-generic.portal',oldqa/'controls/old-callback.portal',ordinary]
  baseline={}
  for mode,flags in modes:
   refusal(p,flags,q/'fixtures/dispatch.portal',cc,'unsupported concrete type argument')
   baseline[mode]={s.name:emit(p,flags,s) for s in parity_sources}
   exe=w/('stock-'+mode);build(p,flags,ordinary,cc,exe);exact(exe,ordinary_out)
  baseline['classic']={ordinary.name:emit(p,[],ordinary)}
  exe=w/'stock-classic';build(p,[],ordinary,cc,exe);exact(exe,ordinary_out)
  new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert prior!=current;check(h,'1.22.0-rc.106',image)
  apps=[];tracked=[];parity=[];refusals=[];held_rows=[]
  for mode,flags in modes:
   for name,oracle in cases.items():
    src=q/'fixtures'/(name+'.portal');exe=w/(mode+'-'+name)
    build(p,flags,src,cc,exe);exact(exe,oracle)
    apps.append(dict(mode=mode,case=name,stdout_sha256=sha(oracle)))
    tracked.append(dict(mode=mode,case=name,tracked=tracking(p,flags,src,oracle,cc,h,w,mode+'-'+name)))
   for src in parity_sources:
    code=emit(p,flags,src);assert code==baseline[mode][src.name]
    parity.append(dict(mode=mode,case=src.name,source_sha256=sha(code)))
   exe=w/('ordinary-'+mode);build(p,flags,ordinary,cc,exe);exact(exe,ordinary_out)
   for n,msg in neg.items():
    refusal(p,flags,q/'controls'/(n+'.portal'),cc,msg);refusals.append(dict(mode=mode,case=n,refused=True))
   if held:
    for n,oracle in [('main',(held/'expected.txt').read_bytes()),('swap-optional',(held/'expected-swap.txt').read_bytes())]:
     src=held/(n+'.portal');exe=w/('independent-'+mode+'-'+n);build(p,flags,src,cc,exe);exact(exe,oracle)
     held_rows.append(dict(mode=mode,case=n,stdout_sha256=sha(oracle),tracked=tracking(p,flags,src,oracle,cc,h,w,'independent-'+mode+'-'+n)))
  code=emit(p,[],ordinary);assert code==baseline['classic'][ordinary.name];parity.append(dict(mode='classic',case=ordinary.name,source_sha256=sha(code)))
  exe=w/'ordinary-classic';build(p,[],ordinary,cc,exe);exact(exe,ordinary_out)
  # Cross-module checked owning vector return and edit/restore actual graph cache.
  inc=w/'modules';shutil.copytree(q/'graph-fixture',inc);mod=inc/'nodes.portal';orig=mod.read_text()
  exe=w/'graph-incremental';cache=[]
  for n in (42,43,43,42):
   mod.write_text(orig.replace('End(42)',f'End({n})'))
   z=build(p,['--edition','graph-v1'],inc/'main.portal',cc,exe,['--incremental-dir',w/'cache'])
   exact(exe,str(n).encode())
   vals=[json.loads(line) for line in (z.stdout+z.stderr).decode().splitlines() if line.startswith('{')];assert len(vals)==1
   cache.append({k:vals[0][k] for k in ('compiled','reused')})
  assert cache[0]['compiled'] and 'nodes.portal' in cache[1]['compiled'] and 'main.portal' in cache[1]['reused'] and not cache[2]['compiled'] and not cache[3]['compiled'],cache
  install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.105',image)
  refusal(p,['--callables'],q/'fixtures/dispatch.portal',cc,'unsupported concrete type argument')
  exe=w/'rollback';build(p,[],ordinary,cc,exe);exact(exe,ordinary_out)
  install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.106',image)
  exe=w/'reselected';build(p,['--callables'],q/'fixtures/dispatch.portal',cc,exe);exact(exe,cases['dispatch'])
  row=dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,upgrade=True,rollback=True,reselection=True,ordinary_stock_and_current_native_rows=6,native_exact_app_rows=apps,lifetime=tracked,legacy_parity=parity,refusals=refusals,graph_incremental_edit_restore=cache,independent_installed=held_rows)
  rows.append(row)
  print(profile,'PASS',len(apps),'native app rows',len(tracked),'tracked rows',len(refusals),'refusals',len(parity),'exact old C parity',len(held_rows),'independent installed rows',flush=True)
(q/'installed-lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
independent=dict(scope='Separately frozen museum accession/provenance application; private fixture not published',native_ordinary_rows=4,tracked_rows=4,negative_controls=12,status='passed on exact candidate before packaging',installed_native_and_tracked_rows=sum(len(r['independent_installed']) for r in rows))
receipt=dict(seal,actual_installed_profiles=['source/GCC','image/Clang'],native_app_rows=20,ordinary_stock_and_current_native_rows=12,tracked_lifetime_rows=20,refusals=48,legacy_parity_rows=22,graph_incremental_edit_restore_sequences=2,managed_upgrade_rollback_reselection='passed',independent_heldout=independent,limitations=['Existing Linux GNU GCC/Clang targets only; local typed/graph owning mutable vectors of immutable concrete boxes or box-containing ordinary nominal values, normal reads and edits and direct or one-layer checked results. No nested or nominal-field vectors, maps, sorting, fill/reuse, serialization, generic records, foreign ABI, classic, mutable box reference, callable/worker/native/retained/policy coexistence expansion.','No performance claim.'],evidence_sha256={p.relative_to(out/'qa').as_posix():digest(p) for p in sorted(q.rglob('*')) if p.is_file()})
(out/'qa/release-qualification-rc106.json').write_text(json.dumps(receipt,indent=2)+'\n')
extra=' Both installed profiles also reran the independently frozen native and tracked application plus optional swap.' if held else ''
(q/'EVIDENCE.md').write_text('''# Owning vectors of immutable boxed values
The selected compiler adds owning mutable vectors of immutable concrete boxes
or ordinary box-containing nominal values, with direct and single checked
result return, generic helpers, ordinary indexed reads and checked edits.
Values inserted into an ancestor vector promote the reachable immutable graph.
Promotion of a vector preserves its identity, including aliases used by
deferred calls. Previously retrieved snapshots survive slot replacement and
removal. A shared chain of 20,000 nodes remained shared with zero tracked leaks.
Both extracted managed source/GCC and image/Clang installations passed exact
native output, tracked lifetime, ordinary-vector and prior box generated-C
parity, targeted refusals, graph incremental edit/restore and upgrade,
rollback and reselection. See [installed qualification](installed-lifecycle.json).
The independently frozen museum accession/provenance application passed four
native and four tracked rows and twelve negative controls on exact candidate
source before packaging. Its private fixture is not included.'''+extra+'''
No nested or nominal-field vectors, maps, sort, fill/reuse, serialization,
generic records, foreign ABI, classic box-vector feature, mutable box
references, callable/worker/native/retained/policy coexistence expansion,
or performance claim.
''')
prior=(base/'RELEASE-QUALIFICATION.md').read_text();anchor='<!-- BEGIN CURRENT RELEASE PROOF -->';end='<!-- END CURRENT RELEASE PROOF -->'
assert prior.count(anchor)==prior.count(end)==1
front,body=prior.split(anchor);marker,tail=body.split(end);assert '**Current recorded release: 1.22.0-rc.105.**' in marker
prev=marker.strip().replace('**Current recorded release: 1.22.0-rc.105.**','**Previous recorded release: 1.22.0-rc.105.**')
now=f'**Current recorded release: 1.22.0-rc.106.** [Qualification](qa/release-qualification-rc106.json) and [owning immutable box-vector evidence](qa/owning-box-vectors/EVIDENCE.md) cover local typed/graph owning vectors, ordinary edits and checked results. Verified source bundle manifest SHA-256: {seal["source_manifest_sha256"]}.'
summary='Both extracted managed source/GCC and image/Clang passed 20 native candidate app rows, 20 tracked rows, twelve stock/current ordinary vector native rows, 48 refusal rows, 22 generated-C parity checks, graph incremental edit/restore and upgrade, rollback and reselection. The separately frozen museum accession application passed four native and four tracked rows plus twelve negative controls on exact candidate source.'+extra+' Two deterministic unsigned archives matched SHA-256 '+seal['archive_sha256']+'. No new foreign ABI or performance claim.'
(out/'RELEASE-QUALIFICATION.md').write_text(front+anchor+'\n'+now+'\n'+end+'\n\n'+summary+'\n\n### Previous RC105 qualification\n\n'+prev+tail)
