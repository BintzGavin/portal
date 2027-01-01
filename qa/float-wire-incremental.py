"""Native cross-module float wire endianness and exact incremental rollback."""
import argparse,pathlib,subprocess,tempfile,json,struct
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr);return r
def keys(r):return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='float-wire-incremental-')as td:
 w=pathlib.Path(td);raw=w/'input.bin';little=struct.pack('<IQ',0x80000001,0x3ff0000000000001);big=struct.pack('>IQ',0x80000001,0x3ff0000000000001);raw.write_bytes(little)
 for mode in ('ordinary','graph'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'wire.portal';flags=['--edition','graph-v1']if mode=='graph'else[];pub='pub 'if mode=='graph'else '';ref='wire::'if mode=='graph'else ''
  main.write_text(('use "wire.portal" as wire; 'if mode=='graph'else 'use "wire.portal"; ')+f'fn main()->i64{{let b:buffer=buffer_new();let r:result<i64>={ref}copy(read_file(arg(1)),b);if !is_ok(r){{return 2;}}print(buffer_value(b));return 0;}}')
  src=pub+'fn copy(data:str,b:buffer)->result<i64>{let x:f32=read_f32_le(data,0)?;let y:f64=read_f64_le(data,4)?;let a:i64=buffer_write_f32(b,x,true)?;let n:i64=buffer_write_f64(b,y,true)?;return ok<i64>(a+n);}'
  dep.write_text(src);exe=root/'out';cache=root/'obj';cmd=[P,'compiler',*flags,'build',main,'--incremental-dir',cache,'--cc',a.cc,'-o',exe]
  def check(want):assert run([exe,raw],root).stdout==want
  cold=keys(run(cmd,root));check(big);prior=exe.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled']and len(warm['reused'])==len(cold['compiled'])and exe.read_bytes()==prior
  dep.write_text(src.replace(',true',',false'));edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check(little);last=exe.read_bytes()
  dep.write_text(src.replace('b,x,true','b,x,1'));run(cmd,root,False);assert exe.read_bytes()==last;check(little)
  dep.write_text(src);keys(run(cmd,root));assert exe.read_bytes()==prior;check(big)
  print(mode,'float wire cold, warm, edit, failure retention, exact restored native output PASS')
