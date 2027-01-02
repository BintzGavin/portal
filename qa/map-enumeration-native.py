"""Exercise the two explicit collection and checked output APIs in native modes."""
import argparse, os, pathlib, subprocess, tempfile
p=pathlib.Path(__file__).resolve().parent
a=argparse.ArgumentParser(description=__doc__); a.add_argument('--candidate',type=pathlib.Path,required=True);a.add_argument('--baseline',type=pathlib.Path,required=True);a.add_argument('--cc',default='/usr/bin/gcc');args=a.parse_args()
e=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
for k in ['CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','PORTAL_INCREMENTAL_FUNCTION_SHARDS']:e.pop(k,None)
def run(*cmd,**kw):return subprocess.run(list(map(str,cmd)),env=e,capture_output=True,timeout=120,**kw)
root=p/'map-enumeration-fixtures'
count=0
with tempfile.TemporaryDirectory(prefix='portal-map-native-') as d:
 d=pathlib.Path(d)
 for mode in ([],['--callables'],['--edition','graph-v1']):
  for f,expected in [('snapshot.portal',b'ownership ok\n'),('import/main.portal',b'import ok\n'),('buffer-owned.portal',b'A\x00Z')]:
   out=d/'program';q=run(args.candidate,'compiler',*mode,'build',root/f,'--cc',args.cc,'--opt','O2','-o',out)
   assert q.returncode==0,(f,mode,q.stderr)
   q=run(out);assert (q.returncode,q.stdout,q.stderr)==(0,expected,b''),(f,mode,q);count+=1
   if f=='buffer-owned.portal' and pathlib.Path('/dev/full').exists():
    with open('/dev/full','wb') as sink:q=subprocess.run([str(out)],env=e,stdout=sink,stderr=subprocess.PIPE,timeout=30)
    assert (q.returncode,q.stderr)==(4,b''),(mode,q);count+=1
  for label,source,diagnostic in [
   ('map_invalid','fn main()->i64{let x:vec<str>=map_keys_unordered(3);return 0;}','expects map<T>'),
   ('map_arity','fn main()->i64{let x:vec<str>=map_keys_unordered();return 0;}','wrong argument count'),
   ('writer_invalid','fn main()->i64{let x:result<i64>=buffer_stdout_write("x");return 0;}','expected buffer'),
   ('writer_arity','fn main()->i64{let x:result<i64>=buffer_stdout_write();return 0;}','wrong argument count')]:
   f=d/(label+'.portal');f.write_text(source+'\n')
   q=run(args.candidate,'compiler',*mode,'check',f);assert q.returncode and diagnostic in q.stderr.decode(),(mode,label,q.stderr);count+=1
  q=run(args.candidate,'compiler',*mode,'check',root/'buffer-owned.portal','--allow-effects','mutable_collection')
  assert q.returncode!=0 and b'stdio' in q.stderr;count+=1
  f=d/'old.portal';f.write_text('fn main()->i64{let m:map<i64>=map_new<i64>();map_store(m,"z",4);map_store(m,"a",2);let keys:vec<str>=map_keys(m);print(get(keys,0));return 0;}\n')
  old=run(args.baseline,'compiler',*mode,'emit-c',f);new=run(args.candidate,'compiler',*mode,'emit-c',f)
  # RC81 intentionally emits a dormant opt-in native key snapshot branch.
  # Confirm the full default C remains byte-for-byte unchanged after removing
  # only that explicitly disabled branch; retain the original comparison for
  # every other byte and for any baseline that already includes the profile.
  def default_key_snapshot_c(data):
   start=b'#ifdef PORTAL_KEY_SNAPSHOT_SHARE\n'
   while start in data:
    before,branch=data.split(start,1)
    fast,rest=branch.split(b'\n#else\n',1)
    assert b'#if' not in fast
    fallback,after=rest.split(b'\n#endif',1)
    assert b'#if' not in fallback
    data=before+fallback+after
   return data
  assert old.returncode==new.returncode==0 and default_key_snapshot_c(old.stdout)==default_key_snapshot_c(new.stdout),(mode,old.stderr,new.stderr);count+=1
print('PASS',count,'native map, output, diagnostics, effect and unchanged-code controls')
