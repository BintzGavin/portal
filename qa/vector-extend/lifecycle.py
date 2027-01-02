"""Focused installed RC97 source/image vector extension and prior JSON parity."""
import argparse,hashlib,json,pathlib,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('--prior-kit',type=pathlib.Path,required=True);p.add_argument('--kit',type=pathlib.Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',default='clang');p.add_argument('--pin-cpu',type=int);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
prior=a.prior_kit.resolve();kit=a.kit.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);src=pathlib.Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,want=0,timeout=120):
 z=subprocess.run([str(x)for x in cmd],capture_output=True,timeout=timeout);assert z.returncode==want,(cmd,z.returncode,z.stdout[-1000:],z.stderr[-2000:]);return z
def install(k,home,*flags):run([sys.executable,'-B',k/'install.py',home,*flags])
def slot(home):return(home/'current').resolve().name
def verify(k,home):install(k,home,'--verify')
def build(portal,source,cc,exe,want=0):return run([portal,'compiler','--edition','graph-v1','build',source,'--source-root',source.parent,'--cc',cc,'-o',exe],want)
def exact(exe,expected):z=run([exe]);assert(z.stdout,z.stderr)==(expected,b'');return sha(z.stdout)
def emit(portal,source):return run([portal,'compiler','--edition','graph-v1','emit-c',source,'--source-root',source.parent]).stdout
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-extend-lifecycle-')as td:
 root=pathlib.Path(td);legacy=root/'legacy.portal'
 legacy.write_text('fn main()->i64{let r:result<str>=json_decode<str>("\\\"a\\\\n\\\\u00e9\\\"");if !is_ok(r){return 2;}print(value(json_encode<str>(value(r))));return 0;}')
 for profile,flag,cc in [('source','--source-only',a.gcc),('image','--precompile',a.clang)]:
  home=root/profile;exe=root/(profile+'-candidate');legacy_exe=root/(profile+'-legacy')
  install(prior,home,flag);verify(prior,home);old=slot(home);portal=home/'current/bin/portal'
  assert run([portal,'--version']).stdout.strip()==b'1.22.0-rc.96'
  legacy_c=emit(portal,legacy);build(portal,legacy,cc,legacy_exe);legacy_sha=sha(legacy_exe.read_bytes());exact(legacy_exe,'"a\\né"'.encode())
  # An old compiler must reject the new call before leaving an executable behind.
  refusal=build(portal,src/'kernel-candidate.portal',cc,exe,1);assert not exe.exists() and b'try_extend'in refusal.stderr
  install(kit,home,'--upgrade',flag);verify(kit,home);new=slot(home)
  assert new!=old and run([portal,'--version']).stdout.strip()==b'1.22.0-rc.97'
  assert ((home/'current/FRONTEND.bin').is_file())==(profile=='image')
  assert emit(portal,legacy)==legacy_c;build(portal,legacy,cc,legacy_exe);assert sha(legacy_exe.read_bytes())==legacy_sha;exact(legacy_exe,'"a\\né"'.encode())
  build(portal,src/'controls.portal',cc,exe);candidate_sha=sha(exe.read_bytes());wire=exact(exe,b'OK')
  proof=out/(profile+'-installed-qualification.json')
  run([sys.executable,'-B',src/'qualification.py','--stock',home/'versions'/old/'bin/portal','--portal',portal,'--cc',cc,'--out',proof],timeout=180)
  # Normal installed SDK executables in all three frontend modes.
  app_receipt=out/(profile+'-installed-apps.json')
  args=[sys.executable,'-B',src/'native-apps.py','--stock',home/'versions'/old/'bin/portal','--candidate',portal,'--cc',cc,'--out',app_receipt]
  if a.pin_cpu is not None:args+=['--pin-cpu',a.pin_cpu]
  run(args,timeout=180)
  result=json.loads(app_receipt.read_text());assert len(result['cases'])==6
  install(kit,home,'--rollback',old);verify(kit,home);assert slot(home)==old
  refusal=build(portal,src/'controls.portal',cc,exe,1);assert b'try_extend'in refusal.stderr and sha(exe.read_bytes())==candidate_sha
  build(portal,legacy,cc,legacy_exe);assert sha(legacy_exe.read_bytes())==legacy_sha;exact(legacy_exe,'"a\\né"'.encode())
  install(kit,home,'--use',new);verify(kit,home);assert slot(home)==new
  build(portal,src/'controls.portal',cc,exe);assert sha(exe.read_bytes())==candidate_sha and exact(exe,b'OK')==wire;verify(kit,home)
  rows.append({'profile':profile,'compiler':result['compiler'],'baseline_slot':old,'candidate_slot':new,'upgrade':True,'rollback_old_intrinsic_refusal':True,'rollback_preserves_candidate_executable':True,'reselection_rebuilt_candidate_executable':True,'prior_json_generated_c_parity':True,'prior_json_executable_sha256':legacy_sha,'candidate_executable_sha256':candidate_sha,'verified_inventory_after_use':True,'native_qualification_receipt':proof.name,'native_qualification_sha256':sha(proof.read_bytes()),'app_receipt':app_receipt.name,'app_receipt_sha256':sha(app_receipt.read_bytes())})
print('Two managed profiles: native application, vector ownership and prior JSON parity, upgrade/rollback/reselection PASS.')
(out/'lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
