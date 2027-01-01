"""Measure the general native owning-integer-map reader lifetime gate."""
import argparse,json,pathlib,re,subprocess,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
FIX=ROOT/'qa/integer-reader-lifetime-fixtures'
def run(args):
 r=subprocess.run([str(x) for x in args],capture_output=True,timeout=120)
 assert r.returncode==0,(args,r.returncode,r.stdout[:200],r.stderr[:2000])
 return r
def check_source(src,marker):assert (b'/* reader scope */' in src)==marker
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc');p.add_argument('--baseline',type=pathlib.Path);a=p.parse_args()
 portal=a.portal.resolve();lib=portal.parent.parent/'lib';assert lib.is_dir();rows=[]
 with tempfile.TemporaryDirectory(prefix='portal-int-reader-life-') as tmp:
  w=pathlib.Path(tmp)
  for name,mode in [('ordinary',[]),('graph',['--edition','graph-v1']),('typed',['--callables'])]:
   for app,expected_marker in [('int',True),('str',True),('explicit',False)]:
    cmd=[portal,'compiler',*mode,'emit-c',FIX/f'{app}.portal'];c=run(cmd).stdout;check_source(c,expected_marker)
    if a.baseline:
     old=run([a.baseline.resolve(),'compiler',*mode,'emit-c',FIX/f'{app}.portal']).stdout
     if app in ('str','explicit'):assert old==c,(name,app)
     else:check_source(old,False)
    src=w/f'{name}-{app}.c';src.write_bytes(c);exe=w/'app'
    run([a.cc,'-std=c11','-O2','-DLT_TRACK','-I',lib,src,'-o',exe])
    for seed in (b'',b'z','café'.encode(),b'x'*8192):
     # old record consumed after overwrite, including multibyte byte lengths
     expected=(str(2000*len(seed)+7+sum(len(str(i))for i in range(1999))+sum(range(2000)))+' 2000').encode()
     r=run([exe,seed.decode('utf-8')]);assert r.stdout==expected
     m=re.search(rb'tracked blocks=(\d+) readers=(\d+) peak_blocks=(\d+) allocation_calls=(\d+)',r.stderr)
     assert m and tuple(map(int,m.groups()[:2]))==(0,0) and int(m.group(3))<=16,(name,app,r.stderr)
     rows.append(dict(mode=name,app=app,seed_bytes=len(seed),peak_blocks=int(m.group(3)),allocation_calls=int(m.group(4))))
   # A reference escaping into an outer binding must not shorten the lifetime.
   escape=w/'escape.portal';escape.write_text('''record Item{label:str;count:i64;}
fn main()->i64{let items:map<i64,Item>=map_new<i64,Item>();map_store(items,1,Item("a",0));var saved:Item=Item("init",-1);var i:i64=0;while i<8{saved=value(map_find(items,1));map_store(items,1,Item(concat("x",i64_text(i)),i));i=i+1;}print(saved.label);print_i64(saved.count);return 0;}''')
   raw=run([portal,'compiler',*mode,'emit-c',escape]).stdout;check_source(raw,False)
   if a.baseline:assert raw==run([a.baseline.resolve(),'compiler',*mode,'emit-c',escape]).stdout
   f=w/'escape.c';f.write_bytes(raw);exe=w/'escape';run([a.cc,'-std=c11','-O2','-DLT_TRACK','-I',lib,f,'-o',exe]);r=run([exe]);assert r.stdout==b'x66'
 print(json.dumps(dict(native_cases=len(rows),escape_modes=3,peak=max(x['peak_blocks']for x in rows),details=rows)))
if __name__=='__main__':main()
