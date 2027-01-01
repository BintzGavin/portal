"""Actual cross-module typed JSON counter and exact incremental rollback."""
import argparse,pathlib,subprocess,tempfile,json
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr);return r
def keys(r):return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='width-json-incremental-')as tmp:
 w=pathlib.Path(tmp);raw=w/'input.json';raw.write_text('9223372036854775808')
 for mode in ('ordinary','graph'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'codec.portal';flags=['--edition','graph-v1']if mode=='graph'else[];pub='pub 'if mode=='graph'else '';ref='codec::count'if mode=='graph'else 'count'
  main.write_text(('use "codec.portal" as codec; 'if mode=='graph'else 'use "codec.portal"; ')+f'fn main()->i64{{let r:result<u64>={ref}(read_file(arg(1)));if !is_ok(r){{return 2;}}print(value(json_encode<u64>(value(r))));return 0;}}')
  src=pub+'fn count(text:str)->result<u64>{let x:u64=json_decode<u64>(text)?;return ok<u64>(wrap_add_u64(x,0u64));}'
  dep.write_text(src);exe=root/'out';cache=root/'obj';cmd=[P,'compiler',*flags,'build',main,'--incremental-dir',cache,'--cc',a.cc,'-o',exe]
  def check(n):assert run([exe,raw],root).stdout==str(n).encode()
  cold=keys(run(cmd,root));check(9223372036854775808);prior=exe.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled']and len(warm['reused'])==len(cold['compiled'])and exe.read_bytes()==prior
  dep.write_text(src.replace('0u64','1u64'));edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check(9223372036854775809);last=exe.read_bytes()
  dep.write_text(src.replace('0u64','1u8'));run(cmd,root,False);assert exe.read_bytes()==last;check(9223372036854775809)
  dep.write_text(src);keys(run(cmd,root));assert exe.read_bytes()==prior;check(9223372036854775808)
  print(mode,'exact counter JSON cold, warm, edit, failure rollback, restore PASS')
