"""Native concrete integer keys: exact byte ownership, collision and ABI checks."""
import argparse,hashlib,json,pathlib,random,shutil,subprocess,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=ROOT/'qa/integer-map-fixtures'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('baseline',type=pathlib.Path,nargs='?');p.add_argument('--cc',default='gcc');a=p.parse_args()
 portal=a.portal.resolve();base=a.baseline.resolve() if a.baseline else None
 def run(args,code=0):
  p=subprocess.run([str(x) for x in args],capture_output=True,timeout=120)
  assert p.returncode==code,(args,p.returncode,p.stdout[:200],p.stderr[:2000]);return p
 rng=random.Random(7628591);mask=(1<<64)-1
 def hash64(x):
  z=x&mask;z=((z^(z>>30))*0xbf58476d1ce4e5b9)&mask;z=((z^(z>>27))*0x94d049bb133111eb)&mask
  return z^(z>>31)
 # Deterministic concentrated initial bucket plus regular signed identities.
 colliding=[x for x in range(-20000,20000) if hash64(x)&63==63][:96]
 keys=[-(1<<63),(1<<63)-1,0,-1,1]+colliding+[rng.randrange(-(1<<62),(1<<62)) for _ in range(350)]
 d={};ops=[];out=[]
 def put(op,k):
  label=f'référence-{rng.randrange(10000)}'.encode()+b'\0'+rng.randbytes(6).hex().encode()+b'\xff';size=rng.randrange(-100,100000)
  ops.append(b'\t'.join((op,str(k).encode(),label,str(size).encode())))
  if op==b'A':
   exists=k in d;out.append(b'A0\n' if exists else b'A1\n')
   if exists:return
  d[k]=(label,size)
 for k in keys[:100]:put(b'S',k)
 for i in range(2600):
  k=rng.choice(keys);n=rng.randrange(4)
  if n==0:put(b'S',k)
  elif n==1:put(b'A',k)
  elif n==2:
   ops.append(b'D\t'+str(k).encode());out.append(b'D1\n' if k in d else b'D0\n');d.pop(k,None)
  else:
   ops.append(b'Q\t'+str(k).encode());out.append(d[k][0]+b'|'+str(d[k][1]).encode()+b'\n' if k in d else b'missing\n')
 for k,(label,size) in sorted(d.items()):out.append(str(k).encode()+b'|'+label+b'|'+str(size).encode()+b'\n')
 data=b'\n'.join(ops);oracle=b''.join(out)
 with tempfile.TemporaryDirectory(prefix='portal-integer-map-') as td:
  w=pathlib.Path(td);files=w/'events';files.write_bytes(data);raw=w/'binary';raw.write_bytes(b'\xff\x00'+bytes(range(256))*1025)
  for f in F.iterdir():shutil.copyfile(f,w/f.name)
  for mode in ([],['--edition','graph-v1'],['--callables']):
   cmd=[portal,'compiler',*mode]
   for name,arg,expected in [('ownership',raw,b'native integer-key ownership PASS\n'),('randomized',files,oracle)]:
    exe=w/'app';run([*cmd,'build',w/f'{name}.portal','--cc',a.cc,'-o',exe]);p0=run([exe,arg]);assert p0.stdout==expected and not p0.stderr
   old=run([*cmd,'emit-c',w/'synonym-old.portal']).stdout;new=run([*cmd,'emit-c',w/'synonym-new.portal']).stdout;assert old==new
   if base:assert run([base,'compiler',*mode,'emit-c',w/'synonym-old.portal']).stdout==new
   bad=run([*cmd,'check',w/'worker.portal'],1);assert b'forbidden effect map_new<i64,V>' in bad.stderr
  # Imported generic helpers retain the exact map layouts in both incremental modes.
  shutil.copyfile(w/'module-main.portal',w/'main.portal')
  for label,mode in [('ordinary',[]),('graph',['--edition','graph-v1'])]:
   cmd=[portal,'compiler',*mode,'build',w/'main.portal','--cc',a.cc,'--incremental-dir',w/f'cache-{label}','-o',w/'app']
   initial=json.loads(run(cmd).stdout.splitlines()[0]);second=json.loads(run(cmd).stdout.splitlines()[0]);assert initial['compiled'] and not second['compiled'] and second['reused']
   assert run([w/'app']).stdout==b'prior 42'
  negatives={
   'wrong-key':('fn main()->i64{let m:map<i64,str>=map_new<i64,str>();map_store(m,"x","y");return 0;}','expected i64, got str'),
   'bool-key':('fn main()->i64{let m:map<bool,str>=map_new<bool,str>();return 0;}','map key type must be concrete str or i64'),
   'escape':('fn main()->i64{var m:map<i64,str>=map_new<i64,str>();arena{m=map_new<i64,str>();}return 0;}','arena reference escape'),
   'return':('fn make()->map<i64,str>{arena{return map_new<i64,str>();}} fn main()->i64{let m:map<i64,str>=make();return map_length(m);}','owned reference cannot return across arena'),
   'range':('fn main()->i64{let m:map<i64,str>=map_new<i64,str>();return length(map_range_keys(m,"a","z"));}','map_range_keys requires string keys'),
   'ffi':('extern "local" fn consume(x:map<i64,str>)->result<i64>; fn main()->i64{let m:map<i64,str>=map_new<i64,str>();return value(consume(m));}','native integer-key maps have no local C ABI')}
  for name,(source,expected) in negatives.items():
   src=w/f'{name}.portal';src.write_text(source)
   assert expected.encode() in run([portal,'compiler','check',src],1).stderr
  policy=w/'policy.portal';policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let m:map<i64,i64>=map_new<i64,i64>();return c;}')
  p0=run([portal,'compiler','build-policy',policy,'--cc',a.cc,'-o',w/'policy.so'],1);assert b'forbidden effect' in p0.stderr or b'unavailable in live policy' in p0.stderr
  api=lambda name:json.loads(run([portal,'api','--builtin','--format','json',name]).stdout)['matches'][0]
  assert any(f['syntax']=='map_new<i64,T>() -> map<i64,T>' for f in api('map_new')['forms'])
  assert any(f['syntax']=='map_keys(m: map<i64,T>) -> vec<i64>' for f in api('map_keys')['forms'])
  effects=json.loads(run([portal,'compiler','effects',w/'ownership.portal']).stdout)
  assert set(effects['effects'])=={'arguments','file_read','mutable_collection','stdio'}
  assert all('__g_imap' not in site['operation'] for fn in effects['functions'] for site in fn['sites'])
  print(json.dumps({'native_modes':3,'incremental_modes':2,'randomized_ops':len(ops),'oracle_sha256':hashlib.sha256(oracle).hexdigest(),'output_bytes':len(oracle)}))
if __name__=='__main__':main()
