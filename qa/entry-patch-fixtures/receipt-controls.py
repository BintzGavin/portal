from pathlib import Path
import tempfile,subprocess,os,errno
D=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=D) as td:
 p=Path(td);f=p/'file';orig=b'ABCDEFGHIJKLMNOPQRST'
 cases=[('partial','nosync',[6,3,errno.EIO,20,20,1,0],orig[:3]+bytes.fromhex('112233')+orig[6:]),('short','nosync',[0,6,0,20,20,1,0],orig[:3]+bytes.fromhex('112233445566')+orig[9:]),('zero','nosync',[6,0,errno.EIO,20,20,1,0],orig),('sync','sync',[7,6,errno.EIO,20,20,1,0],orig[:3]+bytes.fromhex('112233445566')+orig[9:]),('close','sync',[8,6,errno.EIO,20,20,1,0],orig[:3]+bytes.fromhex('112233445566')+orig[9:]),('noncooperating-truncate','nosync',[9,6,0,20,9,1,0],b'A\0\0'+bytes.fromhex('112233445566'))]
 for mode,sync,want,content in cases:
  f.write_bytes(orig);q=subprocess.run([str(D/'patch-fault'),td,'file','3','112233445566',sync],capture_output=True,text=True,env={**os.environ,'FIXED_PATCH_TEST_FAULT':mode});vals=list(map(int,q.stdout.split()));assert q.returncode==want[0] and vals==want and f.read_bytes()==content,(mode,q.returncode,vals,f.read_bytes());print(mode,vals, f.read_bytes().hex())
print('PASS',len(cases),'retained native fault receipts')
