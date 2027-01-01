"""Native cross-module optional/frozen fixed-width JSON, exact output rollback."""
import argparse,pathlib,subprocess,tempfile,json
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr);return r
def keys(r):return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='width-values-incremental-')as tmp:
 w=pathlib.Path(tmp);raw=w/'input.json';raw.write_text('{"values":[0,65535],"flag":null}')
 for mode in ('ordinary','graph'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'codec.portal';flags=['--edition','graph-v1']if mode=='graph'else[];pub='pub 'if mode=='graph'else '';ref='codec::'if mode=='graph'else ''
  main.write_text(('use "codec.portal" as codec; 'if mode=='graph'else 'use "codec.portal"; ')+f'fn main()->i64{{let r:result<{ref}Block>={ref}load(read_file(arg(1)));if !is_ok(r){{return 2;}}let b:{ref}Block=value(r);if value(item_at<u16>(b.values,1))!=65535u16{{return 3;}}print(value(json_encode<{ref}Block>(b)));return 0;}}')
  src=pub+'record Block{values:u16[];flag:u8?;} '+pub+'fn load(text:str)->result<Block>{arena{let b:Block=json_decode<Block>(text)?;return ok<Block>(Block(b.values,present<u8>(7u8)));}}'
  dep.write_text(src);exe=root/'out';cache=root/'obj';cmd=[P,'compiler',*flags,'build',main,'--incremental-dir',cache,'--cc',a.cc,'-o',exe]
  def check(n):assert json.loads(run([exe,raw],root).stdout)=={'values':[0,65535],'flag':n}
  cold=keys(run(cmd,root));check(7);prior=exe.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled']and len(warm['reused'])==len(cold['compiled'])and exe.read_bytes()==prior
  dep.write_text(src.replace('7u8','8u8'));edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check(8);last=exe.read_bytes()
  dep.write_text(src.replace('7u8','8u16'));run(cmd,root,False);assert exe.read_bytes()==last;check(8)
  dep.write_text(src);keys(run(cmd,root));assert exe.read_bytes()==prior;check(7)
  print(mode,'optional/frozen JSON cold, warm, edit, failed retention, exact restore PASS')
