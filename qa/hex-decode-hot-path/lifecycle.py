"""Focused RC95 managed source/image proof with native apps and prior worker guards."""
import argparse,hashlib,json,pathlib,subprocess,sys,tempfile
p=argparse.ArgumentParser()
p.add_argument('--prior-kit',type=pathlib.Path,required=True);p.add_argument('--kit',type=pathlib.Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',default='clang')
p.add_argument('--worker-control',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'width-workers/controls.portal')
p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
prior=a.prior_kit.resolve();kit=a.kit.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);src=pathlib.Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,want=0,timeout=120):
    z=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=timeout)
    assert z.returncode==want,(cmd,z.returncode,z.stdout[-1000:],z.stderr[-2000:]);return z
def install(k,home,*flags):run([sys.executable,'-B',k/'install.py',home,*flags])
def slot(home):return (home/'current').resolve().name
def verify(k,home):install(k,home,'--verify')
def build(portal,source,cc,exe):
    run([portal,'compiler','--edition','graph-v1','build',source,'--source-root',source.parent,'--cc',cc,'-o',exe])
def exact(exe,args,expected,want=0,err=b''):
    z=run([exe,*args],want);assert (z.stdout,z.stderr)==(expected,err);return sha(z.stdout)
def emit(portal,source):return run([portal,'compiler','--edition','graph-v1','emit-c',source,'--source-root',source.parent]).stdout
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-hex-lifecycle-') as td:
    root=pathlib.Path(td)
    data=root/'asset.hex';data.write_bytes(b'0001FFabcd0123456789ABCDEF'*64)
    expected=bytes.fromhex(data.read_text())
    invalid=root/'invalid.hex';invalid.write_bytes(data.read_bytes()[:-1]+b'G')
    legacy=root/'legacy.portal'
    legacy.write_text('fn main()->i64{print(base64_encode("native"));print(hex_encode("OK"));return 0;}')
    worker=root/'worker.portal'
    worker.write_text('fn work(s:str)->i64{let d:result<str>=hex_decode(s);if !is_ok(d){return -1;}return len(value(d));} fn main()->i64{let v:vec<str>=vec_new<str>();push(v,"0001FF");push(v,"0G");let out:vec<i64>=parallel_map(v,work,2);if get(out,0)!=3 || get(out,1)!=-1{return 1;}print("OK");return 0;}')
    for profile,flag,cc in [('source','--source-only',a.gcc),('image','--precompile',a.clang)]:
        home=root/profile;exe=root/(profile+'-archive');legacy_exe=root/(profile+'-legacy');worker_exe=root/(profile+'-worker')
        install(prior,home,flag);verify(prior,home);old=slot(home);portal=home/'current/bin/portal'
        assert run([portal,'--version']).stdout.strip()==b'1.22.0-rc.94'
        old_c=emit(portal,src/'archive.portal');legacy_c=emit(portal,legacy)
        build(portal,src/'archive.portal',cc,exe);old_binary=sha(exe.read_bytes());wire=exact(exe,[data],expected)
        exact(exe,[invalid],b'',2,b'invalid hex')
        build(portal,legacy,cc,legacy_exe);old_legacy=sha(legacy_exe.read_bytes());exact(legacy_exe,[],b'bmF0aXZl4f4b')
        install(kit,home,'--upgrade',flag);verify(kit,home);new=slot(home)
        assert new!=old and run([portal,'--version']).stdout.strip()==b'1.22.0-rc.95'
        assert ((home/'current/FRONTEND.bin').is_file())==(profile=='image')
        new_c=emit(portal,src/'archive.portal');assert new_c!=old_c and b'lt_hex_avx_decode' in new_c
        assert emit(portal,legacy)==legacy_c
        build(portal,legacy,cc,legacy_exe);assert sha(legacy_exe.read_bytes())==old_legacy;exact(legacy_exe,[],b'bmF0aXZl4f4b')
        build(portal,src/'archive.portal',cc,exe);new_binary=sha(exe.read_bytes());assert new_binary!=old_binary
        assert exact(exe,[data],expected)==wire;exact(exe,[invalid],b'',2,b'invalid hex')
        # Actual upgraded installation exercises both unrelated native applications,
        # all three modes, paired same-input exact bytes and alternating process timing.
        receipt=out/(profile+'-installed-apps.json')
        run([sys.executable,'-B',src/'native-workloads.py','--stock',home/'versions'/old/'bin/portal','--portal',portal,'--cc',cc,'--out',receipt],timeout=180)
        result=json.loads(receipt.read_text());assert len(result['cases'])==6
        # Focused prior worker guards plus worker-local codec path.
        build(portal,a.worker_control.resolve(),cc,worker_exe);exact(worker_exe,[],b'OK')
        build(portal,worker,cc,worker_exe);exact(worker_exe,[],b'OK')
        sdk=(home/'current').resolve();header=root/(profile+'-runtime.h');guard=root/(profile+'-guard')
        emitted=run([sys.executable,'-B','-c','import sys;sys.path.insert(0,sys.argv[1]);import byte_codec_codegen;sys.stdout.write(byte_codec_codegen.runtime(True))',sdk/'lib']).stdout
        header.write_bytes(emitted)
        run([cc,'-O2','-std=gnu11','-I',sdk/'lib','-DCODEC_HEADER="'+str(header)+'"',src/'guard.c','-o',guard])
        controls=run([guard]).stdout.decode().strip();assert controls.startswith('1710081 ')
        # Rollback selects the independently verified prior implementation, not just a symlink.
        install(kit,home,'--rollback',old);verify(kit,home);assert slot(home)==old
        assert emit(portal,src/'archive.portal')==old_c
        build(portal,src/'archive.portal',cc,exe);assert sha(exe.read_bytes())==old_binary and exact(exe,[data],expected)==wire
        install(kit,home,'--use',new);verify(kit,home);assert slot(home)==new
        assert emit(portal,src/'archive.portal')==new_c
        build(portal,src/'archive.portal',cc,exe);assert sha(exe.read_bytes())==new_binary and exact(exe,[data],expected)==wire
        verify(kit,home)
        rows.append({'profile':profile,'compiler':result['compiler'],'baseline_slot':old,'candidate_slot':new,'upgrade':True,'rollback_rebuilt_old_executable':True,'reselection_rebuilt_candidate_executable':True,'old_generated_c_sha256':sha(old_c),'new_generated_c_sha256':sha(new_c),'old_executable_sha256':old_binary,'candidate_executable_sha256':new_binary,'legacy_executable_sha256':old_legacy,'native_wire_sha256':wire,'legacy_codec_c_parity':True,'invalid_late_input_refused':True,'prior_width_worker_guards':True,'worker_local_hex_codec':True,'guard_controls':1710081,'verified_inventory_after_use':True,'app_receipt':receipt.name,'app_receipt_sha256':sha(receipt.read_bytes())})
print('Two managed profiles: native apps, previous width workers, codec guard, upgrade, rollback, reselection PASS.')
(out/'lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
