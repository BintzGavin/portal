"""Focused RC96 source/image managed selection, native JSON and prior hex parity."""
import argparse,hashlib,json,pathlib,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('--prior-kit',type=pathlib.Path,required=True);p.add_argument('--kit',type=pathlib.Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',default='clang');p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
prior=a.prior_kit.resolve();kit=a.kit.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);src=pathlib.Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,want=0,timeout=120):
 z=subprocess.run([str(x)for x in cmd],capture_output=True,timeout=timeout);assert z.returncode==want,(cmd,z.returncode,z.stdout[-1000:],z.stderr[-2000:]);return z
def install(k,home,*flags):run([sys.executable,'-B',k/'install.py',home,*flags])
def slot(home):return (home/'current').resolve().name
def verify(k,home):install(k,home,'--verify')
def build(portal,source,cc,exe):run([portal,'compiler','--edition','graph-v1','build',source,'--source-root',source.parent,'--cc',cc,'-o',exe])
def exact(exe,args,expected,want=0,err=b''):
 z=run([exe,*args],want);assert (z.stdout,z.stderr)==(expected,err);return sha(z.stdout)
def emit(portal,source):return run([portal,'compiler','--edition','graph-v1','emit-c',source,'--source-root',source.parent]).stdout
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-json-lifecycle-')as td:
 root=pathlib.Path(td)
 data=root/'report.json';sample={'entry':'line\n'+('a'*520)+'\x00é🙂','nested':{'ready':True,'path':'a\\b/"c"'}}
 data.write_bytes(json.dumps(sample,ensure_ascii=True,indent=2).encode());expected=json.dumps(sample,ensure_ascii=False,separators=(',',':')).encode()
 invalid=root/'invalid.json';invalid.write_bytes(b'"'+b'a'*510+b'\\n'+b'b'*27+b'\\uD800\\u0000"')
 single=root/'typed.portal';single.write_text('fn main()->i64{let s:result<str>=json_decode<str>(read_file(arg(1)));if !is_ok(s){eprint(error(s));return 2;}print(value(json_encode<str>(value(s))));return 0;}')
 hexsrc=root/'hex.portal';hexsrc.write_text('fn main()->i64{let x:result<str>=hex_decode("0001FFabcd");if !is_ok(x){return 2;}print(value(x));return 0;}')
 for profile,flag,cc in [('source','--source-only',a.gcc),('image','--precompile',a.clang)]:
  home=root/profile;exe=root/(profile+'-dom');typed=root/(profile+'-typed');hexexe=root/(profile+'-hex')
  install(prior,home,flag);verify(prior,home);old=slot(home);portal=home/'current/bin/portal'
  assert run([portal,'--version']).stdout.strip()==b'1.22.0-rc.95'
  old_c=emit(portal,src/'roundtrip-dom.portal');hex_c=emit(portal,hexsrc)
  build(portal,src/'roundtrip-dom.portal',cc,exe);old_binary=sha(exe.read_bytes());wire=exact(exe,[data],expected)
  build(portal,single,cc,typed);old_error=run([typed,invalid],2);assert b'JSON byte 'in old_error.stderr
  build(portal,hexsrc,cc,hexexe);hex_binary=sha(hexexe.read_bytes());exact(hexexe,[],bytes.fromhex('0001FFabcd'))
  install(kit,home,'--upgrade',flag);verify(kit,home);new=slot(home)
  assert new!=old and run([portal,'--version']).stdout.strip()==b'1.22.0-rc.96'
  assert ((home/'current/FRONTEND.bin').is_file())==(profile=='image')
  new_c=emit(portal,src/'roundtrip-dom.portal');assert new_c!=old_c and b'jd_special_avx' in new_c
  assert emit(portal,hexsrc)==hex_c
  build(portal,hexsrc,cc,hexexe);assert sha(hexexe.read_bytes())==hex_binary;exact(hexexe,[],bytes.fromhex('0001FFabcd'))
  build(portal,src/'roundtrip-dom.portal',cc,exe);new_binary=sha(exe.read_bytes());assert new_binary!=old_binary
  assert exact(exe,[data],expected)==wire
  build(portal,single,cc,typed);new_error=run([typed,invalid],2);assert (new_error.stdout,new_error.stderr)==(old_error.stdout,old_error.stderr)
  receipt=out/(profile+'-installed-apps.json')
  run([sys.executable,'-B',src/'native-workloads.py','--stock',home/'versions'/old/'bin/portal','--portal',portal,'--cc',cc,'--out',receipt],timeout=180)
  result=json.loads(receipt.read_text());assert len(result['cases'])==9
  sdk=(home/'current').resolve();guard=root/(profile+'-guard')
  run([cc,'-O2','-std=gnu11','-DLT_TRACK','-DTEST_SCANNER','-I',sdk/'lib','-DJSON_HEADER="'+str(sdk/'lib/json_dom_runtime.h')+'"',src/'guard.c','-o',guard])
  controls=run([guard]);assert controls.stdout.strip()==b'1771896 b658a6799dd75903 1971969' and b'tracked blocks=0 readers=0' in controls.stderr
  install(kit,home,'--rollback',old);verify(kit,home);assert slot(home)==old and emit(portal,src/'roundtrip-dom.portal')==old_c
  build(portal,src/'roundtrip-dom.portal',cc,exe);assert sha(exe.read_bytes())==old_binary and exact(exe,[data],expected)==wire
  install(kit,home,'--use',new);verify(kit,home);assert slot(home)==new and emit(portal,src/'roundtrip-dom.portal')==new_c
  build(portal,src/'roundtrip-dom.portal',cc,exe);assert sha(exe.read_bytes())==new_binary and exact(exe,[data],expected)==wire;verify(kit,home)
  rows.append({'profile':profile,'compiler':result['compiler'],'baseline_slot':old,'candidate_slot':new,'upgrade':True,'rollback_rebuilt_old_executable':True,'reselection_rebuilt_candidate_executable':True,'old_generated_c_sha256':sha(old_c),'new_generated_c_sha256':sha(new_c),'old_executable_sha256':old_binary,'candidate_executable_sha256':new_binary,'native_wire_sha256':wire,'prior_hex_executable_sha256':hex_binary,'prior_hex_c_parity':True,'exact_typed_error_sha256':sha(new_error.stderr),'guard_parse_quote_cases':1771896,'guard_scanner_cases':1971969,'guard_rolling_digest':'b658a6799dd75903','tracked_live_blocks':0,'tracked_live_readers':0,'verified_inventory_after_use':True,'app_receipt':receipt.name,'app_receipt_sha256':sha(receipt.read_bytes())})
print('Two managed profiles: native JSON apps and exact error, prior hex C/binary parity, tracked guard, upgrade rollback reselection PASS.')
(out/'lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
