"""Real fixed-range file writer, contextual record compatibility and receipt faults."""
import argparse,os,pathlib,shutil,subprocess,sys,tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);p.add_argument('--baseline',type=pathlib.Path);a=p.parse_args()
P=str(a.portal.resolve());CC=a.cc;BASE=str(a.baseline.resolve())if a.baseline else None
fixtures=pathlib.Path(__file__).with_name('entry-patch-fixtures')
def run(args,cwd,code=0):
 q=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=90)
 assert q.returncode==code,(args,q.returncode,q.stdout[-300:],q.stderr[-1200:])
 return q
with tempfile.TemporaryDirectory(prefix='portal-entry-patch-') as td:
 w=pathlib.Path(td);shutil.copytree(fixtures,w,dirs_exist_ok=True)
 def compiler(verb,file,*flags,out=None,p=P,code=0):
  return run([p,'compiler',*flags,verb,w/file,'--cc',CC,*(['-o',out]if out else[])],w,code)
 for file in ('header','existing-writers','payload','patch'):compiler('build',file+'.portal',out=w/file)
 (w/'patch-generated.c').write_bytes(compiler('emit-c','patch.portal').stdout)
 run([CC,'-O2','-c','fault.c','-o','fault.o'],w)
 bundle=pathlib.Path(P).parent.parent
 run([CC,'-std=c11','-O2','-I'+str(bundle/'lib'),'-Dpwrite=study_pwrite','-Dfdatasync=study_fdatasync','-Dclose=study_close','-c','patch-generated.c','-o','patch-generated-fault.o'],w)
 run([CC,'patch-generated-fault.o','fault.o','-o','patch-fault'],w)
 for file in ('test.py','extra-test.py','receipt-controls.py'):
  q=run([sys.executable,'-B',file],w);print(q.stdout.decode().strip().splitlines()[-1])
 for mode,flags in [('ordinary',()),('typed',('--callables',)),('graph',('--edition','graph-v1'))]:
  for file in ('legacy-receipt.portal','header.portal','existing-writers.portal','legacy-shadow.portal','legacy-generic.portal','legacy-enum.portal','mods-alias/main.portal'):
   candidate=compiler('emit-c',file,*flags)
   if BASE:assert compiler('emit-c',file,*flags,p=BASE).stdout==candidate.stdout,(mode,file,'legacy C changed')
  compiler('build','legacy-receipt.portal',*flags,out=w/'legacy');run([w/'legacy'],w,42)
  for file in ('mixed.portal','mods-conflict/main.portal'):
   r=compiler('check',file,*flags,code=1);assert b'entry_patch intrinsic conflicts with a user declaration of FilePatchReceipt' in r.stderr
  compiler('build','mods-separate/main.portal',*flags,out=w/'mod-separate')
  (w/'fixture').mkdir(exist_ok=True);(w/'fixture/data').write_bytes(b'ABC')
  run([w/'mod-separate',w/'fixture'],w);assert(w/'fixture/data').read_bytes()==b'ZBC'
  compiler('build','patch.portal',*flags,out=w/'patch-mode')
  (w/'fixture/data').write_bytes(b'ABCDEFGH')
  q=run([w/'patch-mode',w/'fixture','data',2,'00ff','sync'],w);assert q.stdout==b'0 2 0 8 8 1 1\n' and(w/'fixture/data').read_bytes()==b'AB\x00\xffEFGH'
  print(mode,'native receipt, legacy record, alias and conflict')
 for file in ('worker-deny.portal','read-worker-deny.portal','wrong-type.portal'):compiler('check',file,code=1)
 compiler('build-policy','policy-deny.portal',out=w/'deny.so',code=1)
 q=run([P,'compiler','build',w/'patch.portal','--cc',CC,'--allow-effects','arguments,stdio','-o',w/'denied'],w,1)
 compiler('build','shadow.portal',out=w/'shadow');run([w/'shadow'],w)
 print('worker, policy, effect, local shadow controls PASS')
