"""No new named-worker authority for explicit local floating wire operations."""
import pathlib,subprocess,sys,tempfile
P=pathlib.Path(sys.argv[1]).resolve()
tests={'reader':'fn work(s:str)->i64{let r:result<f64>=read_f64_le(s,0);return 0;}fn main()->i64{let v:vec<str>=vec_new<str>();let result:vec<i64>=parallel_map(v,work,2);return 0;}','writer':'fn work(x:i64)->i64{let b:buffer=buffer_new();let r:result<i64>=buffer_write_f64(b,1.25,false);return 0;}fn main()->i64{let v:vec<i64>=vec_new<i64>();let r:vec<i64>=parallel_map(v,work,2);return 0;}'}
with tempfile.TemporaryDirectory()as td:
 for n,s in tests.items():
  f=pathlib.Path(td)/(n+'.portal');f.write_text(s)
  for mode in [[],['--callables'],['--edition','graph-v1']]:
   r=subprocess.run([P,'compiler',*mode,'check',f],capture_output=True);assert r.returncode!=0 and b'forbidden effect' in r.stderr,(n,mode,r.stderr);print(n,mode,r.stderr.decode().strip())
print('all six local wire named-worker boundaries pass')
