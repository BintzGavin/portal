from pathlib import Path
import tempfile,subprocess,os
D=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=D) as td:
 p=Path(td);q=p/'file';b=p/'data';orig=b'A'*(1048576+1);q.write_bytes(orig);b.write_bytes(b'B'*(1048576+1))
 r=subprocess.run([str(D/'payload'),td,q.name,str(b)],capture_output=True,text=True);assert r.returncode==1 and q.read_bytes()==orig,(r.returncode,r.stdout,r.stderr);print('cap+1 reject exact:',r.stdout.strip())
 b.write_bytes(b'B'*1048576);r=subprocess.run([str(D/'payload'),td,q.name,str(b)],capture_output=True,text=True);assert r.returncode==0 and q.read_bytes()==b'B'*1048576+b'A';print('cap accepted exact:',r.stdout.strip())
 q.write_bytes(b'ABCDEFGHIJKLMNOPQRST')
 r=subprocess.run([str(D/'patch-fault'),td,q.name,'3','112233','nosync'],capture_output=True,text=True,env={**os.environ,'FIXED_PATCH_TEST_FAULT':'noncooperating-truncate'})
 assert r.returncode==9 and list(map(int,r.stdout.split()))==[9,3,0,20,6,1,0] and q.read_bytes()==b'A\0\0\x11\x22\x33',(r.returncode,r.stdout,q.read_bytes())
 print('explicit unsupported truncate negative; not prevention:',r.stdout.strip(),q.read_bytes().hex())
