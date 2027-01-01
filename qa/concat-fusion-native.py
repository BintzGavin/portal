"""Native conservative concatenation fusion: actual lowered and fallback paths."""
import argparse,pathlib,shutil,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=r'''
fn owned(payload:str)->str{
 arena{return concat(concat("(",payload),concat(")",""));}
}
fn main()->i64{
 let data:str=read_file(arg(1));
 let saved:vec<str>=vec_new<str>();
 let b:buffer=buffer_new();buffer_append(b,"old");
 arena{
  let original:str=buffer_value(b);
  push(saved,concat(concat(original,"|"),concat("",data)));
  push(saved,owned(data));
  buffer_clear(b);buffer_append(b,"new");
  if !eq(original,"old"){return 1;}
 }
 print(get(saved,0));print(get(saved,1));print(buffer_value(b));return 0;
}
'''
FAULT=r'''
fn main()->i64{let v:vec<str>=vec_new<str>();print(concat(concat("prefix",get(v,0)),slice("later",8,1)));return 0;}
'''
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('portal',nargs='?',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal')
 p.add_argument('--cc',default='gcc');a=p.parse_args();portal=a.portal.resolve();lib=portal.parent.parent/'lib'
 modes=[('ordinary',[portal,'compiler']),('graph',[portal,'compiler','--edition','graph-v1']),('typed',[sys.executable,'-B',lib/'portal.py','--callables'])]
 def run(cmd,check=True):
  r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=90)
  if check:assert r.returncode==0,(cmd,r.returncode,r.stdout[:500],r.stderr)
  return r
 with tempfile.TemporaryDirectory(prefix='portal-concat-fusion-') as tmp:
  w=pathlib.Path(tmp);src=w/'fixture.portal';exe=w/'fixture';data=w/'input'
  payload=bytes(range(256))*1025+b'\0'+ 'café-東京'.encode();data.write_bytes(payload)
  for mode,cmd in modes:
   shutil.copyfile(ROOT/'qa/concat-fusion.portal',src)
   code=run([*cmd,'emit-c',src]).stdout
   assert code.count(b'lt_concat_many(')==2 and code.count(b'lt_concat_size(')==7 and code.count(b'lt_concat(')==2,(mode,code)
   run([*cmd,'build',src,'--cc',a.cc,'-o',exe])
   got=run([exe]);assert got.stdout=='alphaé\nABC\n'.encode() and got.stderr==b'ABC',(mode,got)
   src.write_text(SOURCE);code=run([*cmd,'emit-c',src]).stdout
   assert code.count(b'lt_concat_many(')==2 and b'lt_concat(' not in code,(mode,code)
   run([*cmd,'build',src,'--cc',a.cc,'-o',exe])
   got=run([exe,data]);assert got.stdout==b'old|'+payload+b'('+payload+b')new' and not got.stderr,mode
   src.write_text(FAULT);run([*cmd,'build',src,'--cc',a.cc,'-o',exe])
   got=run([exe],False);assert got.returncode!=0 and not got.stdout and b'vector index' in got.stderr and b'slice bounds' not in got.stderr,(mode,got)
 print('native safe concat fusion: three frontends, checked postorder, fallback effects, UTF8/NUL bytes, arena ownership PASS')
if __name__=='__main__':main()
