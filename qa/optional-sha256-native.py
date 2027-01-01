"""Explicit curated host SHA-256 adapter; real byte vectors and native limits."""
import argparse,hashlib,json,pathlib,random,subprocess,tempfile

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc');a=p.parse_args()
 portal=a.portal.resolve()
 def call(args,code=0):
  z=subprocess.run([str(x) for x in args],capture_output=True,timeout=180)
  assert z.returncode==code,(args,z.returncode,z.stdout[:500],z.stderr[:2000]);return z
 with tempfile.TemporaryDirectory(prefix='portal-crypto-') as tmp:
  w=pathlib.Path(tmp);src=w/'main.portal';exe=w/'app';data=w/'data';decl='extern "crypto" fn sha256(data:str)->result<str>;\n'
  program=decl+'''
fn digest(path:str)->result<str>{arena{return sha256(try_read_file(path)?);}}
fn main()->i64{let r:result<str>=digest(arg(1));if !is_ok(r){eprint(error(r));return 3;}print(value(r));return 0;}
'''
  src.write_text(program)
  rng=random.Random(91027)
  inputs=[b'',b'abc',bytes(range(256)),b'\xff\x00\x80\xc3\xa9']
  inputs.extend(rng.randbytes(n) for n in (1,31,55,56,63,64,65,127,128,129,4095,4096,4097,1048583))
  for mode in ([],['--callables']):
   z=call([portal,'compiler',*mode,'build',src,'-o',exe,'--cc',a.cc]);assert not z.stderr,z.stderr
   dyn=call(['readelf','-d',exe]).stdout;assert b'libcrypto.so' in dyn
   for raw in inputs:
    data.write_bytes(raw);z=call([exe,data]);assert (z.stdout,z.stderr)==(hashlib.sha256(raw).digest(),b'')
   # Boundary actual sparse file. Its mathematical content is all zeroes.
   data.unlink();data.touch()
   with data.open('r+b') as f:f.truncate(64*1024*1024)
   h=hashlib.sha256();chunk=b'\x00'*1048576
   for _ in range(64):h.update(chunk)
   assert call([exe,data]).stdout==h.digest()
   with data.open('r+b') as f:f.truncate(64*1024*1024+1)
   z=call([exe,data],3);assert (z.stdout,z.stderr)==(b'',b'sha256 input limit')
   z=call([portal,'compiler',*mode,'effects',src]);report=json.loads(z.stdout);assert 'curated_native' in report['effects'] and 'file_read' in report['effects']
   print(mode or ['ordinary'],len(inputs)+2,'native digest/limit cases; explicit libcrypto and effects',flush=True)
  z=call([portal,'compiler','--edition','graph-v1','check',src,'--cc',a.cc],1);assert b'graph native calls require an explicit static preparation receipt' in z.stderr
  for mode in ([],['--callables']):
   z=call([portal,'compiler',*mode,'build',src,'-o',exe,'--cc',a.cc,'--incremental-dir',w/'objects'],1);assert b'incremental' in z.stderr
   for decl_bad in ['extern "crypto" fn sha256(data:i64)->result<str>;','extern "crypto" fn sha256(data:str)->str;','extern "crypto" fn sha512(data:str)->result<str>;']:
    src.write_text(decl_bad+'fn main()->i64{return 0;}')
    z=call([portal,'compiler',*mode,'check',src,'--cc',a.cc],1);assert b'foreign signature mismatch' in z.stderr or b'unsupported native binding' in z.stderr
   src.write_text(decl+'fn hash(i:i64)->i64{let r:result<str>=sha256(i64_text(i));if is_ok(r){return len(value(r));}return 0;} fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let z:vec<i64>=parallel_map(v,hash,1);return get(z,0);}')
   z=call([portal,'compiler',*mode,'check',src,'--cc',a.cc],1);assert b'forbidden effect' in z.stderr
   src.write_text(program)
  src.write_text(decl+'fn policy(a:i64,b:i64,c:i64)->i64{return a+b+c;}')
  z=call([portal,'compiler','build-policy',src,'-o',w/'policy.so','--cc',a.cc],1);assert b'no main or native bindings' in z.stderr
  src.write_text('fn main()->i64{print(hex_encode("x"));return 0;}')
  for mode in ([],['--callables'],['--edition','graph-v1']):
   call([portal,'compiler',*mode,'build',src,'-o',exe,'--cc',a.cc]);assert call([exe]).stdout==b'78'
   assert b'libcrypto.so' not in call(['readelf','-d',exe]).stdout
  print('graph/incremental/policy/worker guards and unrelated link absence passed')
if __name__=='__main__':main()
