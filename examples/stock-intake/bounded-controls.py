"""Additional RC29 application-level bounded/no-follow controls, disposable files only."""
import os,pathlib,subprocess,sys,tempfile,json
exe=pathlib.Path(sys.argv[1]).resolve();CAP=1048576;VALID=b'bolt 1\n';OUT=b'bolt 1\nTOTAL 1\n'
with tempfile.TemporaryDirectory(prefix='stock-bounded-') as tmp:
 root=pathlib.Path(tmp);count=0
 def fixture():
  global count
  count+=1;d=root/str(count);d.mkdir()
  for n in ('inbox','accepted','rejected'):(d/n).mkdir()
  (d/'sentinel').write_bytes(b'intact');return d
 def run(d,code,out=b'',name='batch.bin',argument=None):
  p=subprocess.run([os.fsencode(exe),os.fsencode(d if argument is None else argument),os.fsencode(name)],capture_output=True,timeout=5)
  assert (p.returncode,p.stdout)==(code,out),(d,p.returncode,p.stdout[:100],p.stderr[:100],code,out[:100]);assert (d/'sentinel').read_bytes()==b'intact';return p
 def noarchive(d):assert not list((d/'accepted').iterdir()) and not list((d/'rejected').iterdir())
 d=fixture();data=VALID+b' '*(CAP-len(VALID));p=d/'inbox/batch.bin';p.write_bytes(data);run(d,0,OUT);assert (d/'accepted/batch.bin').read_bytes()==data and not p.exists()
 d=fixture();p=d/'inbox/batch.bin';p.write_bytes(data+b' ');run(d,2);assert p.read_bytes()==data+b' ';noarchive(d)
 d=fixture();t=d/'target';t.write_bytes(VALID);p=d/'inbox/batch.bin';p.symlink_to(t);run(d,2);assert p.is_symlink() and t.read_bytes()==VALID;noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';p.symlink_to(d/'missing');run(d,2);assert p.is_symlink();noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';os.mkfifo(p);run(d,2);assert p.is_fifo();noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';p.mkdir();run(d,2);assert p.is_dir();noarchive(d)
 d=fixture();(d/'inbox').rmdir();t=d/'real-inbox';t.mkdir();(t/'batch.bin').write_bytes(VALID);(d/'inbox').symlink_to(t,target_is_directory=True);run(d,2);assert (t/'batch.bin').read_bytes()==VALID;noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';p.write_bytes(VALID);alias=root/(d.name+'-alias');alias.symlink_to(d,target_is_directory=True);run(d,2,argument=alias);assert p.read_bytes()==VALID;noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';p.write_bytes(VALID);run(d,2,argument=str(d)+'/../'+d.name);assert p.read_bytes()==VALID;noarchive(d)
 d=fixture();p=d/'inbox/batch.bin';p.write_bytes(VALID);dest=d/'accepted/batch.bin';dest.symlink_to(d/'missing');run(d,3);assert p.read_bytes()==VALID and dest.is_symlink()
 d=fixture();p=d/'inbox/batch.bin';p.write_bytes(VALID);(d/'accepted').rmdir();t=d/'real-accepted';t.mkdir();(d/'accepted').symlink_to(t,target_is_directory=True);run(d,3);assert p.read_bytes()==VALID and not list(t.iterdir())
 d=fixture();name=b'batch-\xff';p=os.fsencode(d/'inbox')+b'/'+name
 with open(p,'wb')as f:f.write(VALID)
 run(d,0,OUT,name=name)
 with open(os.fsencode(d/'accepted')+b'/'+name,'rb')as f:assert f.read()==VALID
 assert not os.path.lexists(p)
 print(json.dumps(dict(additional_cases=count,cap=CAP,binary=exe.stat().st_size)))
