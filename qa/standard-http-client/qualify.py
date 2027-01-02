#!/usr/bin/env python3
"""Managed extracted RC108 native HTTP package qualification, localhost only.
Usage: python -B qualify.py OLD_RELEASE NEW_RELEASE CLANG_DRIVER
All TLS keys are freshly generated in a temporary directory; none is published.
"""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
base,out=map(lambda x:Path(x).resolve(),sys.argv[1:3]);clang=sys.argv[3]
old=base/'kit';new=out/'extract/Portal-Developer-Kit-1.22.0-rc.108';q=out/'qa/standard-http-client'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sha=lambda b:hashlib.sha256(b).hexdigest();digest=lambda p:sha(p.read_bytes())
seal=json.loads((out/'seal.json').read_text())
assert digest(old/'compiler/bundle/SHA256SUMS')=='5402158705f0b84393401a060baf50c36a8e52ae1e1b7abf0f0797328e56b102'
assert digest(new/'compiler/bundle/SHA256SUMS')==seal['source_manifest_sha256'] and digest(new/'SHA256SUMS')==seal['kit_manifest_sha256']
assert all(digest(new/'compiler/bundle'/n)==h for n,h in seal['source_hashes'].items())
assert all(digest(q/n)==h for n,h in seal['public_fixture_sha256'].items())
def run(args,ok=True,env=None,timeout=500):
 z=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout,env=env)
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
def emit(p,flags,src,root):return run([p,'compiler',*flags,'emit-c',src,'--source-root',root]).stdout
def exact(args,expected,env=None):
 z=run(args,env=env,timeout=15);assert z.stdout==expected and not z.stderr,(args,z.stdout,z.stderr)
 return z
def refuses(args,msg):
 z=run(args,False);assert z.returncode!=0 and msg.encode() in z.stderr,(args,z.returncode,z.stderr)
def deps(exe):return run(['readelf','-d',exe]).stdout
modes=[('ordinary',[]),('typed',['--callables'])]
expected=(q/'fixtures/expected.txt').read_bytes();rows=[]
with tempfile.TemporaryDirectory(prefix='portal-http-package-release-') as td:
 t=Path(td);t.chmod(0o700);tls=t/'tls';tls.mkdir(mode=0o700)
 # Fresh synthetic local CA and leaf for DNS localhost only.
 run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Portal Synthetic Test CA','-keyout',tls/'ca.key','-out',tls/'ca.pem'])
 run(['openssl','req','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout',tls/'server.key','-out',tls/'server.csr'])
 (tls/'extensions').write_text('subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n')
 run(['openssl','x509','-req','-in',tls/'server.csr','-CA',tls/'ca.pem','-CAkey',tls/'ca.key','-CAcreateserial','-days','1','-extfile',tls/'extensions','-out',tls/'server.pem'])
 server=subprocess.Popen([sys.executable,'-B',str(q/'fixtures/server.py'),str(tls/'server.pem'),str(tls/'server.key')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  line=server.stdout.readline();assert line,line
  a,b=line.split();assert a.isdigit() and b.isdigit()
  args=['http://127.0.0.1:'+a,'https://localhost:'+b,'https://127.0.0.1:'+b,str(tls/'ca.pem')]
  # All destinations are loopback. Deliberately unusable loopback proxy values
  # verify that environment proxy discovery is not used.
  env=dict(os.environ,http_proxy='http://127.0.0.1:1',https_proxy='http://127.0.0.1:1',HTTP_PROXY='http://127.0.0.1:1',HTTPS_PROXY='http://127.0.0.1:1',ALL_PROXY='http://127.0.0.1:1',NO_PROXY='')
  for profile,flag,cc,opt in [('source','--source-only','gcc',[]),('image','--precompile',clang,['--cc',clang])]:
   h=t/profile;image=profile=='image';p=h/'current/bin/portal';w=t/('qa-'+profile);w.mkdir()
   old_doc=doctor(install(old,h,flag,'--doctor',*opt));prior=slot(h);check(h,'1.22.0-rc.107',image)
   old_catalog=run([p,'stdlib']).stdout;assert not any(line.startswith(b'http ') for line in old_catalog.splitlines())
   old_cases=[q/'fixtures/old-loopback.portal',q/'fixtures/old-native.portal']
   live=w/'old-loopback-live.portal';live.write_text('''fn main()->i64{let port:i64=value(parse_i64(arg(1)));let r:result<http_response>=http_call(port,"GET","/health","");if !is_ok(r){return 1;}let response:http_response=value(r);print_i64(http_response_status(response));print(":");print(http_response_body(response));return 0;}\n''')
   prior_codes={}
   for mode,flags in modes:
    prior_codes[mode]={s.name:emit(p,flags,s,s.parent) for s in old_cases+[live]}
    exe=w/('old-live-'+mode);run([p,'compiler',*flags,'build',live,'--source-root',w,'--cc',cc,'--opt','O2','-o',exe]);exact([exe,a],b'200:ready',env)
    assert b'libcurl' not in deps(exe)
    exe=w/('old-crypto-'+mode);src=old_cases[1];run([p,'compiler',*flags,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe]);exact([exe],b'32',env)
   oldproj=w/'project';run([p,'new',oldproj])
   z=run([p,'--project',oldproj,'add-stdlib','http@0.1.0'],False);assert z.returncode!=0
   new_doc=doctor(install(new,h,'--upgrade',flag,'--doctor',*opt));current=slot(h);assert prior!=current;check(h,'1.22.0-rc.108',image)
   catalog=run([p,'stdlib']).stdout;assert any(line.startswith(b'http 0.1.0 ') for line in catalog.splitlines())
   run([p,'--project',oldproj,'add-stdlib','http@0.1.0','--alias','http']);run([p,'--project',oldproj,'package-check'])
   lock=json.loads((oldproj/'portal.lock.json').read_text())['packages']['http']
   assert lock['sha256']=='6e9c956fcad263341b566070485a67a86ec746f807d029407a7055603b63498f'
   assert lock['files_sha256']['lib/api.portal']==seal['source_hashes']['stdlib/http/lib/api.portal']
   vendored=oldproj/'.portal-vendor/http/lib/api.portal';original=vendored.read_bytes()
   try:
    vendored.write_bytes(original+b'\n// synthetic lock mutation\n')
    z=run([p,'--project',oldproj,'package-check'],False);assert z.returncode!=0
   finally:vendored.write_bytes(original)
   run([p,'--project',oldproj,'package-check'])
   src=oldproj/'src/main.portal';fixture=(q/'fixtures/client-app.portal').read_text()
   assert fixture.count('"client.portal"')==1
   src.write_text(fixture.replace('"client.portal"','"pkg:http"'))
   app=[];tracked=[];parity=[];effects=[]
   for mode,flags in modes:
    run([p,*flags,'--project',oldproj,'build','--cc',cc,'--opt','O2'])
    exe=oldproj/'.portal/bin/project';assert exe.is_file()
    exact([exe,*args],expected,env);assert b'libcurl.so' in deps(exe)
    app.append(dict(mode=mode,stdout_sha256=sha(expected),link='optional libcurl present'))
    c=w/(mode+'-http.c');c.write_bytes(emit(p,flags,src,oldproj));track=c.with_suffix('.track')
    run([cc,'-std=c11','-O2','-DLT_TRACK','-I',h/'current/lib',c,'-lcurl','-lm','-o',track])
    z=run([track,*args],env=env,timeout=15);assert z.stdout==expected and b'tracked blocks=0 readers=0' in z.stderr
    tracked.append(dict(mode=mode,tracked=z.stderr.decode().strip()))
    for s in old_cases+[live]:
     code=emit(p,flags,s,s.parent);assert code==prior_codes[mode][s.name]
     parity.append(dict(mode=mode,case=s.name,source_sha256=sha(code)))
    exe=w/('current-live-'+mode);run([p,'compiler',*flags,'build',live,'--source-root',w,'--cc',cc,'--opt','O2','-o',exe]);exact([exe,a],b'200:ready',env)
    assert b'libcurl' not in deps(exe)
    exe=w/('current-crypto-'+mode);s=old_cases[1];run([p,'compiler',*flags,'build',s,'--source-root',s.parent,'--cc',cc,'--opt','O2','-o',exe]);exact([exe],b'32',env)
    effect=json.loads(run([p,'compiler',*flags,'effects',src,'--source-root',oldproj]).stdout)
    assert 'network_http' in effect['effects'] and 'curated_native' in effect['effects']
    denied=','.join(sorted(set(effect['effects'])-{'network_http'}))
    refuses([p,'compiler',*flags,'check',src,'--source-root',oldproj,'--cc',cc,'--allow-effects',denied],'network_http')
    run([p,'compiler',*flags,'check',src,'--source-root',oldproj,'--cc',cc,'--allow-effects',','.join(effect['effects'])])
    effects.append(dict(mode=mode,effects=effect['effects'],network_only_omission_refused=True))
   refuses([p,'compiler','--edition','graph-v1','check',src,'--source-root',oldproj,'--cc',cc],'graph native calls require an explicit static preparation receipt')
   refuses([p,'compiler','--edition','graph-v1','build',src,'--source-root',oldproj,'--cc',cc,'--incremental-dir',w/'graph-inc','-o',w/'no-graph'],'graph native calls require an explicit static preparation receipt')
   # Existing B subprocess escape hatch, local nonsecret GET only. Stock RC107
   # source already supported this; no claim that this comparator covers TLS API.
   baseline=q/'fixtures/subprocess-baseline.portal';exe=w/'subprocess-baseline'
   run([p,'compiler','build',baseline,'--source-root',baseline.parent,'--cc',cc,'--opt','O2','-o',exe]);exact([exe,args[0]+'/health'],b'200:ready\n',env)
   install(new,h,'--rollback',prior);assert slot(h)==prior;check(h,'1.22.0-rc.107',image)
   assert not any(line.startswith(b'http ') for line in run([p,'stdlib']).stdout.splitlines())
   refuses([p,'compiler','check',src,'--source-root',oldproj,'--cc',cc],'unsupported native binding curl::request_bytes')
   install(new,h,'--use',current);assert slot(h)==current;check(h,'1.22.0-rc.108',image)
   run([p,'--project',oldproj,'package-check']);run([p,'--project',oldproj,'build','--cc',cc,'--opt','O2'])
   exact([oldproj/'.portal/bin/project',*args],expected,env)
   row=dict(profile=profile,driver=Path(cc).name,old_slot=prior,new_slot=current,old_doctor=old_doc,new_doctor=new_doc,upgrade=True,rollback=True,reselection=True,package={'name':'http','version':'0.1.0','sha256':lock['sha256'],'lock_mutation_refused':True,'installed_source_sha256':lock['files_sha256']['lib/api.portal']},native_exact_app_rows=app,lifetime=tracked,old_native_rows=8,legacy_parity=parity,effects=effects,graph_refusals=2,subprocess_local_baseline=True)
   rows.append(row)
   print(profile,'PASS',len(app),'native HTTP app rows',len(tracked),'tracked rows',len(parity),'exact old C parity; package/effects/graph refusal/rollback verified',flush=True)
 finally:server.terminate();server.wait(timeout=10)
(q/'installed-lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
independent=dict(scope='Two separately frozen independent ordinary applications; private fixtures not published',native_rows=8,tracked_rows=8,expected_request_counts='passed',graph_refusals=2,status='passed on exact selected source before packaging',installed_rerun='not executed in this public-only qualification')
receipt=dict(seal,actual_installed_profiles=['source/GCC','image/Clang'],native_app_rows=4,tracked_lifetime_rows=4,old_native_rows=16,legacy_parity_rows=12,effect_controls=4,graph_refusals=4,package_lock_install_and_mutation_controls=2,subprocess_local_baselines=2,managed_upgrade_rollback_reselection='passed',independent_heldout=independent,limitations=['Existing Linux GNU ordinary and explicitly typed monolithic targets with optional host libcurl 8.14.1 tested. No graph direct curated native, worker, policy, local/retained native binding mix or incremental expansion. TLS peer and hostname verification retained, explicit CA does not bypass verification. HTTP/S only, no automatic redirects/proxy, no network isolation or streaming/throughput claim.','Tests used local synthetic loopback HTTP and local CA/leaf; no external requests.'],evidence_sha256={p.relative_to(out/'qa').as_posix():digest(p) for p in sorted(q.rglob('*')) if p.is_file()})
(out/'qa/release-qualification-rc108.json').write_text(json.dumps(receipt,indent=2)+'\n')
(q/'EVIDENCE.md').write_text('''# Optional standard HTTP client
The local http@0.1.0 package uses an opt-in curated libcurl adapter for native
ordinary and explicitly typed monolithic programs. Existing loopback HTTP,
curated crypto and direct graph native policy remain unchanged. Actual
installed source/GCC and image/Clang pinned the package, verified its lock
and refused a synthetic lock mutation. Native and tracked applications
matched exact loopback oracle for binary request/response, custom header,
HTTP non-2xx and redirect status, chunked framing, HEAD, response size cap,
timeout/truncated response, invalid protocol/header, default CA rejection,
explicit local CA verification and hostname mismatch. Unusable loopback
proxy environment did not redirect the client. No external requests.
Old loopback HTTP and curated crypto native outputs and emitted C matched;
HTTP effect classification and denial, graph direct/incremental refusal,
managed upgrade/rollback/reselection and optional linking passed.
See [installed qualification](installed-lifecycle.json).
Two separately frozen independent applications passed eight native and eight
tracked rows with exact request counts and boundary results on selected
source; two expected graph refusals passed. Their input is not included
and was not rerun in this public-only installed qualification.
No generalized performance claim, graph-native expansion, TLS bypass,
worker/policy/local or retained binding coexistence, or bundled host libcurl.
''')
prior=(base/'RELEASE-QUALIFICATION.md').read_text();anchor='<!-- BEGIN CURRENT RELEASE PROOF -->';end='<!-- END CURRENT RELEASE PROOF -->'
assert prior.count(anchor)==prior.count(end)==1
front,body=prior.split(anchor);marker,tail=body.split(end);assert '**Current recorded release: 1.22.0-rc.107.**' in marker
prev=marker.strip().replace('**Current recorded release: 1.22.0-rc.107.**','**Previous recorded release: 1.22.0-rc.107.**')
now=f'**Current recorded release: 1.22.0-rc.108.** [Qualification](qa/release-qualification-rc108.json) and [optional standard HTTP client evidence](qa/standard-http-client/EVIDENCE.md) cover checked outbound HTTP(S) in ordinary/typed monolithic programs. Verified source bundle manifest SHA-256: {seal["source_manifest_sha256"]}.'
summary='Both extracted managed source/GCC and image/Clang passed four native HTTP application rows, four tracked rows, 16 old loopback/crypto native rows, 12 generated-C parity checks, package lock controls, effects and direct graph refusals, and upgrade, rollback and reselection. Two separately frozen independent applications passed eight native and eight tracked rows on exact selected source, matching expected request counts, plus two graph refusals. Two deterministic unsigned archives matched SHA-256 '+seal['archive_sha256']+'. Local HTTP/TLS tests only; no broadened graph-native policy or generalized performance claim.'
(out/'RELEASE-QUALIFICATION.md').write_text(front+anchor+'\n'+now+'\n'+end+'\n\n'+summary+'\n\n### Previous RC107 qualification\n\n'+prev+tail)
