"""Combined native wire IO and width-module incremental integration."""
import argparse,pathlib,subprocess,tempfile,json,hashlib
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc')
a=p.parse_args();cli=a.portal.resolve()
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=90)
 assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr)
 return r
def keys(r):
 return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='portal-width-wire-') as tmp:
 w=pathlib.Path(tmp);v=0xfedcba9876543210;raw=v.to_bytes(8,'big');f=w/'wire.bin';f.write_bytes(raw)
 for mode in ('graph','ordinary'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'packet.portal'
  public='pub 'if mode=='graph'else ''
  caller='packet::pack'if mode=='graph'else 'pack'
  main.write_text(('use "packet.portal" as packet; 'if mode=='graph'else 'use "packet.portal"; ')+f'fn main()->i64{{let b:buffer=buffer_new();let r:result<i64>={caller}(read_file(arg(1)),b);if !is_ok(r){{return 2;}}print(buffer_value(b));return 0;}}')
  src=public+'fn pack(data:str,b:buffer)->result<i64>{let n:u64=read_u64_be(data,0)?;return buffer_write_u64(b,n,8,false);}'
  dep.write_text(src)
  e=root/'out';c=root/'objects'
  flags=['--edition','graph-v1']if mode=='graph'else []
  cmd=[cli,'compiler',*flags,'build',main,'--incremental-dir',c,'--cc',a.cc,'-o',e]
  def check(expected):assert run([e,f],root).stdout==expected
  cold=keys(run(cmd,root));check(v.to_bytes(8,'little'));before=e.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled'] and len(warm['reused'])==len(cold['compiled']) and e.read_bytes()==before
  dep.write_text(src.replace('8,false','8,true'))
  edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check(raw);prev=e.read_bytes()
  dep.write_text(src.replace('8,false','8u8,false'))
  run(cmd,root,False);assert e.read_bytes()==prev;check(raw)
  dep.write_text(src);keys(run(cmd,root));assert e.read_bytes()==before;check(v.to_bytes(8,'little'))
  print(mode,'combined wire/full-u64 cross-module incremental cold, exact hit, edit, failed-build rollback and restore PASS')
