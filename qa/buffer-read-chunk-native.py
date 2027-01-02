#!/usr/bin/env python3
"""Public focused sequential buffer controls, no private evaluator fixtures."""
import argparse,gzip,hashlib,json,os,pathlib,re,subprocess,tempfile,threading
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--cc',required=True);a=p.parse_args()
P=a.portal.resolve();B=a.baseline.resolve();L=P.parent.parent/'lib';M=[[],['--callables'],['--edition','graph-v1']]
FIXTURE="fn main()->i64{\n let r:reader=value(try_open(arg(1)));\n let line:result<str>=read_line(r);if !is_ok(line)||!eq(value(line),\"head\\n\"){return 1;}\n let b:buffer=buffer_new();buffer_append(b,\"prefix:\");\n let alias:buffer=b;let before:str=buffer_value(alias);\n if is_ok(buffer_read_chunk(alias,r,0))||is_ok(buffer_read_chunk(alias,r,1048577)){return 2;}\n if !eq(buffer_value(b),before){return 3;}\n let part:result<i64>=buffer_read_chunk(b,r,3);if !is_ok(part)||value(part)!=3{return 4;}\n if !eq(before,\"prefix:\")||!eq(buffer_value(alias),\"prefix:A\\u0000B\"){return 5;}\n arena{\n  let v:result<str>=read_chunk_view(r,1);if !is_ok(v)||!eq(value(v),\"C\"){return 6;}\n  if is_ok(buffer_read_chunk(b,r,2))||!eq(buffer_value(b),\"prefix:A\\u0000B\"){return 7;}\n }\n let last:result<i64>=buffer_read_chunk(alias,r,1048576);\n if !is_ok(last)||value(last)!=2||!eq(buffer_value(b),\"prefix:A\\u0000BDE\"){return 8;}\n let eof:result<i64>=buffer_read_chunk(b,r,7);if !is_ok(eof)||value(eof)!=0{return 9;}\n let done:result<i64>=reader_close(r);if !is_ok(done)||is_ok(buffer_read_chunk(b,r,1)){return 10;}\n print(buffer_value(b));return 0;\n}"
DIRECT='let got:result<i64>=buffer_read_chunk(b,r,4096);if !is_ok(got){return 1;}let n:i64=value(got);'
OLD='let chunk:str=value(read_chunk(r,4096));buffer_append(b,chunk);let n:i64=len(chunk);'
COUNTER='fn main()->i64{let r:reader=value(try_open(arg(1)));let b:buffer=buffer_new();var total:i64=0;while true{arena{READ if n==0{break;}total=total+n;buffer_clear(b);}}let closed:result<i64>=reader_close(r);if !is_ok(closed){return 2;}print_i64(total);return 0;}'
def run(*args,code=0,env=None):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,env=env)
 assert q.returncode==code,(args,q.returncode,q.stderr[-1500:]);return q
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='portal-sequential-qa-') as tmp:
 w=pathlib.Path(tmp);src=w/'app.portal';gz=w/'sample.gz';bad=w/'bad.gz';data=w/'data.bin';exe=w/'app';c=w/'emitted.c'
 raw=b'head\nA\x00BCDE';want=b'prefix:A\x00BDE';data.write_bytes(raw);gz.write_bytes(gzip.compress(raw,mtime=0));bad.write_bytes(gz.read_bytes()[:-5])
 big=w/'bulk.bin';big.write_bytes(bytes(range(256))*16384+bytes(range(7)))
 for mode in M:
  src.write_text(FIXTURE);run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);q=run(exe,data);assert q.stdout==want and not q.stderr
  # Existing nonregular reader; writer produces the identical local bytes.
  fifo=w/'pipe';os.mkfifo(fifo)
  th=threading.Thread(target=lambda: fifo.write_bytes(raw),daemon=True);th.start();q=run(exe,fifo);th.join(5);assert not th.is_alive() and q.stdout==want and not q.stderr;fifo.unlink()
  src.write_text(FIXTURE.replace('try_open(arg(1))','__g_gzip_open(arg(1),100000)'))
  run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);q=run(exe,gz);assert q.stdout==want and not q.stderr
  src.write_text('fn main()->i64{let r:reader=value(__g_gzip_open(arg(1),100000));let b:buffer=buffer_new();buffer_append(b,"sentinel");let n:result<i64>=buffer_read_chunk(b,r,1024);if is_ok(n)||!eq(buffer_value(b),"sentinel"){return 1;}print(buffer_value(b));return 0;}')
  run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);q=run(exe,bad);assert q.stdout==b'sentinel' and not q.stderr
  counts={}
  for label,body in [('old',OLD),('direct',DIRECT)]:
   src.write_text(COUNTER.replace('READ',body));emitted=run(P,'compiler',*mode,'emit-c',src).stdout
   if label=='old':assert emitted==run(B,'compiler',*mode,'emit-c',src).stdout
   c.write_bytes(emitted);run(a.cc,'-std=c11','-O2','-DLT_TRACK','-I'+str(L),c,'-lm','-o',exe);q=run(exe,big);assert q.stdout==str(big.stat().st_size).encode()
   m=re.search(rb'tracked blocks=0 readers=0 peak_blocks=(\d+) allocation_calls=(\d+)',q.stderr);assert m,q.stderr
   counts[label]={'peak':int(m[1]),'allocations':int(m[2])}
  assert counts['direct']['allocations']<counts['old']['allocations'];print(mode,'tracked',counts,flush=True)
  src.write_text('fn buffer_read_chunk(x:i64)->i64{return x+1;}fn main()->i64{return buffer_read_chunk(0)-1;}')
  assert run(P,'compiler',*mode,'emit-c',src).stdout==run(B,'compiler',*mode,'emit-c',src).stdout
  run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);run(exe)
  module=w/'part.portal';module.write_text('pub fn chunk(b:buffer,r:reader)->result<i64>{return buffer_read_chunk(b,r,3);}')
  src.write_text('use "part.portal" as p;fn buffer_read_chunk(x:i64)->i64{return x+1;}fn main()->i64{let r:reader=value(try_open(arg(1)));let b:buffer=buffer_new();let n:i64=value(p::chunk(b,r));if n!=3||buffer_read_chunk(0)!=1{return 2;}print(buffer_value(b));return 0;}')
  run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe);assert run(exe,data).stdout==b'hea'
  effects=json.loads(run(P,'compiler',*mode,'effects',src).stdout);part=next(f for f in effects['functions'] if f['name']=='chunk');assert set(part['direct'])=={'file_read','mutable_collection'}
  for call in ['buffer_read_chunk(b,r)','buffer_read_chunk(b,r,"bad")','buffer_read_chunk(r,b,1)']:
   src.write_text('fn main()->i64{let r:reader=value(try_open(arg(1)));let b:buffer=buffer_new();let n:result<i64>='+call+';return 0;}')
   before=sha(exe);run(P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe,code=1);assert sha(exe)==before
  src.write_text('fn job(x:str)->i64{let r:reader=value(try_open(x));let b:buffer=buffer_new();return value(buffer_read_chunk(b,r,1));}fn main()->i64{let xs:vec<str>=vec_new<str>();push(xs,arg(1));let out:vec<i64>=parallel_read_map(xs,job,1);return 0;}')
  run(P,'compiler',*mode,'check',src,code=1);src.write_text(src.read_text().replace('parallel_read_map','parallel_map'));run(P,'compiler',*mode,'check',src,code=1)
  print(mode,'regular FIFO gzip malformed gzip aliases/errors/worker boundaries PASS',flush=True)
 row=json.loads(run(P,'api','--builtin','buffer_read_chunk','--format','compact').stdout)['matches'][0]
 assert row['parameters']==['buffer','reader','i64'] and row['returns']=='result<i64>' and set(row['effect_categories'])=={'file_read','mutable_collection'}
 for mode in [M[0],M[2]]:
  src.write_text('use "part.portal" as p;fn main()->i64{let r:reader=value(try_open(arg(1)));let b:buffer=buffer_new();let n:i64=value(p::chunk(b,r));print(buffer_value(b));return 0;}')
  module.write_text('pub fn chunk(b:buffer,r:reader)->result<i64>{return buffer_read_chunk(b,r,3);}')
  cache=w/('cache-'+str(len(mode)));env=dict(os.environ,PORTAL_INCREMENTAL_PROTOTYPES='reachable')
  cmd=[P,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe,'--incremental-dir',cache]
  cold=json.loads(run(*cmd,env=env).stdout);assert len(cold['compiled'])>=2 and run(exe,data).stdout==b'hea'
  warm=json.loads(run(*cmd,env=env).stdout);assert not warm['compiled']
  module.write_text(module.read_text().replace('r,3','r,4'));edit=json.loads(run(*cmd,env=env).stdout);assert len(edit['compiled'])>=1 and run(exe,data).stdout==b'head'
  print(mode,'incremental reachable cold/warm/body PASS',flush=True)
 # Actual GNU stdio partial callback failure and logical buffer retention.
 src.write_text(FIXTURE)
 emitted=run(P,'compiler','emit-c',src).stdout.decode()
 start=emitted.index('int main(int argc,char **argv)')
 c.write_text(emitted[:start]+(pathlib.Path(__file__).resolve().parent/'buffer-read-chunk-fault.c').read_text())
 run(a.cc,'-D_GNU_SOURCE','-O2','-DLT_TRACK','-I'+str(L),c,'-lm','-pthread','-o',exe)
 q=run(exe);assert b'partial source consumed; destination unchanged' in q.stdout and b'blocks=0 readers=0' in q.stderr
 print('partial host read error PASS',flush=True)
print('public focused sequential buffer native QA PASS')
