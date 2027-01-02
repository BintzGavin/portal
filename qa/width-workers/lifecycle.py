"""Targeted managed source/image selection and native worker regression proof."""
import argparse, hashlib, json, pathlib, struct, subprocess, sys, tempfile
p=argparse.ArgumentParser()
p.add_argument('--prior-kit',type=pathlib.Path,required=True)
p.add_argument('--kit',type=pathlib.Path,required=True)
p.add_argument('--gcc',default='gcc')
p.add_argument('--clang',default='clang')
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
prior=a.prior_kit.resolve();kit=a.kit.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);src=pathlib.Path(__file__).resolve().parent
def run(cmd,want=0,timeout=90):
    r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=timeout)
    assert r.returncode==want,(cmd,r.returncode,r.stdout[-1000:],r.stderr[-2000:])
    return r
def sha(b):return hashlib.sha256(b).hexdigest()
def install(k,home,*flags):run([sys.executable,'-B',k/'install.py',home,*flags])
def slot(home):return (home/'current').resolve().name
def verify(k,home):install(k,home,'--verify')
def build(portal,source,cc,exe,want=0):
    return run([portal,'compiler','--edition','graph-v1','build',source,'--source-root',source.parent,'--cc',cc,'-o',exe],want)
def exact(exe,args,expected):z=run([exe,*args]);assert z.stdout==expected and z.stderr==b'';return sha(z.stdout)
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-width-lifecycle-') as td:
    root=pathlib.Path(td);legacy=root/'legacy.portal';legacy.write_text('fn twice(n:i64)->i64{return n*2;} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,21);print_i64(get(parallel_map(v,twice,2),0));return 0;}')
    image_input=root/'raster.bin';image_input.write_bytes(struct.pack('<5H',0,65535,0xf800,0x07e0,0x001f));expected=bytes.fromhex('000000ffffffff000000ff000000ff')
    for profile,flag,cc in [('source','--source-only',a.gcc),('image','--precompile',a.clang)]:
        home=root/profile;exe=root/(profile+'-raster');legacy_exe=root/(profile+'-legacy')
        install(prior,home,flag);verify(prior,home);old=slot(home);portal=home/'current/bin/portal'
        assert run([portal,'--version']).stdout.strip()==b'1.22.0-rc.93'
        build(portal,legacy,cc,legacy_exe);legacy_sha=sha(legacy_exe.read_bytes());exact(legacy_exe,[],b'42')
        refusal=build(portal,src/'raster.portal',cc,exe,1);assert not exe.exists() and b'prototype excludes fixed-width named-worker' in refusal.stderr
        install(kit,home,'--upgrade',flag);verify(kit,home);new=slot(home)
        assert new!=old and run([portal,'--version']).stdout.strip()==b'1.22.0-rc.94'
        assert ((home/'current/FRONTEND.bin').is_file())==(profile=='image')
        build(portal,legacy,cc,legacy_exe);assert sha(legacy_exe.read_bytes())==legacy_sha;exact(legacy_exe,[],b'42')
        build(portal,src/'raster.portal',cc,exe);candidate_sha=sha(exe.read_bytes())
        wire=exact(exe,[image_input,'8'],expected)
        # Execute the complete focused native oracle on the upgraded installed slot.
        oracle=out/(profile+'-native.json')
        r=run([sys.executable,'-B',src/'run.py','--portal',portal,'--stock',prior/'compiler/bundle/bin/portal','--cc',cc,'--receipt',oracle],timeout=120)
        result=json.loads(oracle.read_text());assert len(result['native'])==33 and len(result['refused'])==15 and len(result['stock_emit_parity'])==3
        # Retain exact RC93 behavior on rollback and RC94 functionality on reselection.
        install(kit,home,'--rollback',old);verify(kit,home);assert slot(home)==old
        refusal=build(portal,src/'raster.portal',cc,exe,1)
        assert b'prototype excludes fixed-width named-worker' in refusal.stderr and sha(exe.read_bytes())==candidate_sha
        build(portal,legacy,cc,legacy_exe);assert sha(legacy_exe.read_bytes())==legacy_sha;exact(legacy_exe,[],b'42')
        install(kit,home,'--use',new);verify(kit,home);assert slot(home)==new
        build(portal,src/'raster.portal',cc,exe);assert sha(exe.read_bytes())==candidate_sha and exact(exe,[image_input,'8'],expected)==wire
        verify(kit,home)
        rows.append({'profile':profile,'compiler':result['compiler'],'baseline_slot':old,'candidate_slot':new,'old_feature_refusal':True,'upgrade':True,'rollback':True,'rollback_preserved_candidate_executable':True,'reselection':True,'legacy_executable_sha256':legacy_sha,'candidate_executable_sha256':candidate_sha,'native_wire_sha256':wire,'verified_inventory_after_use':True,'focused_native_receipt':oracle.name,'focused_native_sha256':sha(oracle.read_bytes())})
print('Two managed profiles: native exact output, verified upgrade/rollback/reselection, all focused proofs passed.')
(out/'lifecycle.json').write_text(json.dumps(rows,indent=2)+'\n')
