import pathlib,subprocess,os,tempfile,fcntl,struct,errno
D=pathlib.Path(__file__).resolve().parent
results=[]
with tempfile.TemporaryDirectory(dir=D) as td:
 p=pathlib.Path(td);f=p/'journal.bin'
 def run(exe,args,env=None):
  q=subprocess.run([str(D/exe),*map(str,args)],capture_output=True,text=True,timeout=5,env=env);return q
 def check(name,exe,offset,text,expected,expected_content=None,filename='journal.bin',sync='nosync',parent=p,env=None):
  q=run(exe,[parent,filename,offset,text,sync],env); vals=list(map(int,q.stdout.split()));assert vals[:2]==expected[:2] and q.returncode==expected[0],(name,q.returncode,q.stdout,q.stderr,expected)
  if len(expected)>2:assert vals[2:]==expected[2:],(name,vals,expected)
  if expected_content is not None:assert f.read_bytes()==expected_content,(name,f.read_bytes()[:24])
  results.append((name,vals,q.returncode));return vals
 fixture=b'ABCDEFGH'+struct.pack('<Q',7)+b'BODY';f.write_bytes(fixture)
 q=run('header',[f,'18446744073709551615']);assert q.returncode==0 and q.stdout.strip()==(fixture[:8]+b'\xff'*8).hex() and f.read_bytes()==fixture;results.append(('header-full-u64-native',q.stdout.strip(),q.returncode))
 q=run('header',[f,'18446744073709551616']);assert q.returncode==65 and f.read_bytes()==fixture;results.append(('header-reject-u64-overflow',q.stdout,q.returncode))
 f.write_bytes(b'short');q=run('header',[f,'1']);assert q.returncode==68 and f.read_bytes()==b'short';results.append(('header-reject-truncated',q.stdout,q.returncode))
 f.write_bytes(fixture)
 for mode,status in [('writer',2),('stage',4)]:
  q=run('existing-writers',[mode,f]);assert q.returncode==status and f.read_bytes()==fixture,(q.returncode,q.stderr);results.append((mode+'-exclusive-existing-control',q.stderr,q.returncode))
 # Small ordinary binary replacement, arbitrary bytes including NUL/FF.
 expected=fixture[:8]+b'\x00\xff\x12\x80'+fixture[12:]
 check('fixed-range-bytes','patch',8,'00ff1280',[0,4,0,len(fixture),len(fixture),1,0],expected)
 check('empty-at-eof-sync','patch',len(fixture),'',[0,0,0,len(fixture),len(fixture),0,1],expected,sync='sync')
 check('past-eof-empty','patch',len(fixture)+1,'',[5,0,0,len(fixture),len(fixture),0,0],expected)
 check('cross-eof','patch',len(fixture)-1,'aabb',[5,0,0,len(fixture),len(fixture),0,0],expected)
 check('negative-offset','patch',-1,'aa',[1,0,0,-1,-1,0,0],expected)
 check('i64-max-offset','patch',2**63-1,'aa',[5,0,0,len(fixture),len(fixture),0,0],expected)
 check('slash-name','patch',0,'aa',[1,0,0,-1,-1,0,0],expected,filename='../journal.bin')
 check('missing-name','patch',0,'aa',[2,0],expected,filename='missing')
 (p/'sym').symlink_to(f);check('final-symlink','patch',0,'aa',[2,0],expected,filename='sym')
 (p/'sub').mkdir();(p/'parent-sym').symlink_to(p,target_is_directory=True);check('parent-symlink','patch',0,'aa',[2,0],expected,parent=p/'parent-sym')
 check('parent-dotdot','patch',0,'aa',[2,0],expected,parent=p/'sub'/'..')
 (p/'fifo').touch();(p/'fifo').unlink();os.mkfifo(p/'fifo');check('nonregular-fifo','patch',0,'aa',[3,0],expected,filename='fifo')
 os.link(f,p/'hard');check('linked-file','patch',0,'aa',[3,0],expected);(p/'hard').unlink()
 with f.open('r+b') as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB);check('cooperating-lock-busy','patch',0,'aa',[4,0],expected);fcntl.flock(lock.fileno(),fcntl.LOCK_UN)
 check('sync-success','patch',0,'1122',[0,2,0,len(fixture),len(fixture),1,1],b'\x11\x22'+expected[2:],sync='sync')
 # Large sparse file: actual normal pwrite, verify exact content and length no sparse extension.
 g=p/'sparse.bin';n=16*1024*1024
 with g.open('wb') as z:z.seek(n-1);z.write(b'Z')
 with g.open('r+b') as z:z.seek(128);z.write(b'header!');z.seek(n//2);z.write(b'BEFORE')
 q=run('patch',[p,g.name,n//2,'deadbeef','sync']);vals=list(map(int,q.stdout.split()));assert vals==[0,4,0,n,n,1,1],vals
 with g.open('rb') as z:
  assert z.read(128)==b'\0'*128;assert z.read(7)==b'header!';z.seek(n//2);assert z.read(6)==bytes.fromhex('deadbeef')+b'RE';z.seek(n-1);assert z.read()==b'Z'
 # whole independent oracle, no unknown bytes
 oracle=bytearray(n);oracle[128:135]=b'header!';oracle[n//2:n//2+6]=bytes.fromhex('deadbeef')+b'RE';oracle[-1]=ord('Z');assert g.read_bytes()==oracle;assert g.stat().st_size==n
 results.append(('sparse-fixed-range-exact-oracle',vals,g.stat().st_blocks))
 q=run('patch',[p,g.name,n,'aa','nosync']);assert q.returncode==5 and g.read_bytes()==oracle;results.append(('sparse-no-growth',q.stdout,q.returncode))
 # Inject actual write/close/sync outcomes through local test link only.
 fault=lambda m:{**os.environ,'FIXED_PATCH_TEST_FAULT':m}
 f.write_bytes(fixture);check('partial-after-eintr','patch-fault',3,'112233445566',[6,3,errno.EIO,len(fixture),len(fixture),1,0],fixture[:3]+bytes.fromhex('112233')+fixture[6:],env=fault('partial'))
 f.write_bytes(fixture);check('short-and-eintr-success','patch-fault',3,'112233445566',[0,6,0,len(fixture),len(fixture),1,0],fixture[:3]+bytes.fromhex('112233445566')+fixture[9:],env=fault('short'))
 f.write_bytes(fixture);check('zero-write-incomplete','patch-fault',3,'112233',[6,0,errno.EIO,len(fixture),len(fixture),1,0],fixture,env=fault('zero'))
 f.write_bytes(fixture);check('sync-failure-visible','patch-fault',3,'112233',[7,3,errno.EIO,len(fixture),len(fixture),1,0],fixture[:3]+bytes.fromhex('112233')+fixture[6:],sync='sync',env=fault('sync'))
 f.write_bytes(fixture);check('close-failure-visible','patch-fault',3,'112233',[8,3,errno.EIO,len(fixture),len(fixture),1,0],fixture[:3]+bytes.fromhex('112233')+fixture[6:],sync='sync',env=fault('close'))
for x in results:print(x)
print('PASS',len(results),'actual independent CLI controls')
