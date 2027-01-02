"""Independent oracle run for the emitted-C opt-in map snapshot profile."""
import argparse,os,subprocess,tempfile,pathlib,json,itertools
p=argparse.ArgumentParser();p.add_argument('--portal',required=True,type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
r=pathlib.Path(__file__).resolve().parent;cli=a.portal.resolve();lib=cli.parent.parent/'lib';env=os.environ.copy();cases=builds=0
with tempfile.TemporaryDirectory(prefix='portal-key-snapshot-')as t:
 d=pathlib.Path(t);fixtures=d/'fixtures';subprocess.run([os.sys.executable,r/'freeze.py',fixtures],check=True,capture_output=True);assert json.loads((fixtures/'manifest.json').read_text())==json.loads((r/'precommit.json').read_text())
 for mode,app in itertools.product(((),('--callables',),('--edition','graph-v1')),('registry','erasable')):
  source=d/'test.c';source.write_bytes(subprocess.check_output([cli,'compiler',*mode,'emit-c',r/(app+'.portal')],env=env))
  binaries=[]
  for flag in ([],['-DPORTAL_KEY_SNAPSHOT_SHARE=1']):
   exe=d/('on' if flag else 'off');q=subprocess.run([a.cc,'-std=c11','-Werror=return-type','-Werror=implicit-function-declaration','-I',lib,source,'-O2','-s','-fno-ident','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-lm','-pthread',*flag,'-o',exe],capture_output=True,env=env,timeout=60);assert q.returncode==0,q.stderr;builds+=1;binaries.append(exe.read_bytes())
   for n in (0,17,2047,65537):
    q=subprocess.run([exe,str(n)],capture_output=True,env=env,timeout=40);assert q.returncode==0 and not q.stderr and q.stdout==(fixtures/f'{app}-{n}.oracle').read_bytes(),(app,mode,n,q);cases+=1
  if app=='erasable':assert binaries[0]==binaries[1]
  print(mode,app,cases,flush=True)
print('PASS',builds,'native builds',cases,'independent oracle controls')
