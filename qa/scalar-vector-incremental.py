"""Actual binary sensor vector returned across a module and nested arena."""
import argparse,pathlib,subprocess,tempfile,json
p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr);return r
def keys(r):return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='scalar-vector-incremental-')as tmp:
 w=pathlib.Path(tmp);raw=w/'data.bin';raw.write_bytes(bytes.fromhex('140000ff'))
 for mode in ('ordinary','graph'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'packet.portal';flags=['--edition','graph-v1']if mode=='graph'else [];pub='pub 'if mode=='graph'else '';ref='packet::decode'if mode=='graph'else 'decode'
  main.write_text(('use "packet.portal" as packet; 'if mode=='graph'else 'use "packet.portal"; ')+f'fn main()->i64{{let v:vec<u16>=value({ref}(read_file(arg(1))));if length(v)!=2||get(v,0)!=20u16{{return 1;}}print(u16_text(get(v,1)));return 0;}}')
  src=pub+'fn decode(data:str)->result<vec<u16>>{arena{arena{let v:vec<u16>=vec_filled<u16>(2,0u16)?;set(v,0,try_u16(read_u16_le(data,0)?)?);set(v,1,wrap_add_u16(try_u16(read_u16_le(data,2)?)?,0u16));return ok<vec<u16>>(v);}}}'
  dep.write_text(src);exe=root/'out';cache=root/'obj';cmd=[P,'compiler',*flags,'build',main,'--incremental-dir',cache,'--cc',a.cc,'-o',exe]
  def check(n):assert run([exe,raw],root).stdout==str(n).encode()
  cold=keys(run(cmd,root));check(65280);prior=exe.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled']and len(warm['reused'])==len(cold['compiled'])and exe.read_bytes()==prior;check(65280)
  dep.write_text(src.replace('?,0u16','?,1u16'));edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check(65281);last=exe.read_bytes()
  dep.write_text(src.replace('?,0u16','?,1u8'));run(cmd,root,False);assert exe.read_bytes()==last;check(65281)
  dep.write_text(src);keys(run(cmd,root));assert exe.read_bytes()==prior;check(65280)
  print(mode,'cold build, exact warm reuse, module edit, invalid rollback, exact restored output PASS',flush=True)
