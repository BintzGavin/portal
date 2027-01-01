"""Native cross-module f32 JSON, exact decimal midpoint and incremental rollback."""
import argparse,pathlib,subprocess,tempfile,json,sys
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve();F=pathlib.Path(__file__).resolve().parent/'f32-json-frozen'
sys.path.insert(0,str(F));from oracle import parse,bits
def run(args,cwd,ok=True):
 r=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(r.args,r.returncode,r.stdout,r.stderr);return r
def keys(r):return next(json.loads(l)for l in r.stdout.decode().splitlines()if l.startswith('{')and '"compiled"'in l)
with tempfile.TemporaryDirectory(prefix='f32-json-incremental-')as tmp:
 w=pathlib.Path(tmp);raw=w/'input.json';raw.write_text('{"samples":['+(F/'scalar-12.json').read_text()+'],"gain":null}')
 for mode in ('ordinary','graph'):
  root=w/mode;root.mkdir();main=root/'main.portal';dep=root/'codec.portal';flags=['--edition','graph-v1']if mode=='graph'else[];pub='pub 'if mode=='graph'else '';ref='codec::'if mode=='graph'else ''
  main.write_text(('use "codec.portal" as codec; 'if mode=='graph'else 'use "codec.portal"; ')+f'fn main()->i64{{let r:result<{ref}Calibration>={ref}load(read_file(arg(1)));if !is_ok(r){{return 2;}}print(value(json_encode<{ref}Calibration>(value(r))));return 0;}}')
  src=pub+'record Calibration{samples:f32[];gain:f32?;} '+pub+'fn load(text:str)->result<Calibration>{arena{let b:Calibration=json_decode<Calibration>(text)?;return ok<Calibration>(Calibration(b.samples,present<f32>(1.25f32)));}}'
  dep.write_text(src);exe=root/'out';cache=root/'obj';cmd=[P,'compiler',*flags,'build',main,'--incremental-dir',cache,'--cc',a.cc,'-o',exe]
  def check(g):
   o=parse(run([exe,raw],root).stdout);assert [bits(x)for x in o['samples']]==[0x3f800001]and bits(o['gain'])==bits(g)
  cold=keys(run(cmd,root));check('1.25');prior=exe.read_bytes()
  warm=keys(run(cmd,root));assert not warm['compiled']and len(warm['reused'])==len(cold['compiled'])and exe.read_bytes()==prior
  dep.write_text(src.replace('1.25f32','-0f32'));edit=keys(run(cmd,root));assert len(edit['compiled'])==1 and edit['reused'];check('-0');last=exe.read_bytes()
  dep.write_text(src.replace('1.25f32','1.25'));run(cmd,root,False);assert exe.read_bytes()==last;check('-0')
  dep.write_text(src);keys(run(cmd,root));assert exe.read_bytes()==prior;check('1.25')
  print(mode,'direct binary32 decimal midpoint, cold, warm, edit, invalid retention, exact restore PASS')
