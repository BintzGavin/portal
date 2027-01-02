from pathlib import Path
import argparse,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('portal',type=Path);p.add_argument('--cc',required=True);a=p.parse_args();lib=a.portal.resolve().parent.parent/'lib';src=Path(__file__).with_suffix('.c')
with tempfile.TemporaryDirectory(prefix='portal-legacy-map-')as t:
 exe=Path(t)/'control';q=subprocess.run([a.cc,'-std=c11','-O2','-I'+str(lib),str(src),'-lm','-o',str(exe)],capture_output=True,timeout=120);assert q.returncode==0,q.stderr
 q=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30);assert q.returncode==0,q.stderr
 for c in (16,32,64,128,256):assert f'threshold={c-c//4} update_capacity={c} update_allocs=0' in q.stdout,q.stdout
 assert 'entry=24' in q.stdout and 'duplicate/add and membership ok' in q.stdout and 'tracked blocks=0 readers=0' in q.stderr
 print(q.stdout.strip());print('legacy existing-key capacity correction PASS')
