#!/usr/bin/env python3
"""Independent decimal formatting oracle and native workflow checks."""
import argparse,hashlib,json,pathlib,random,subprocess,sys,tempfile
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("portal",type=pathlib.Path)
parser.add_argument("baseline",nargs="?",type=pathlib.Path)
parser.add_argument("--cc",default="gcc")
a=parser.parse_args();P=a.portal.resolve();BASE=a.baseline.resolve() if a.baseline else None
CC=a.cc
count=0
with tempfile.TemporaryDirectory(prefix='portal-width-format-') as td:
 root=pathlib.Path(td)
 def run(args,code=0,p=P,cwd=root):
  global count
  r=subprocess.run([str(p),*map(str,args)],cwd=cwd,capture_output=True)
  assert r.returncode==code,(args,r.returncode,r.stdout[:500],r.stderr[:1000])
  count+=1
  return r
 def proc(path,args=(),want=b'',code=0):
  global count
  r=subprocess.run([str(path),*args],cwd=root,capture_output=True)
  assert (r.returncode,r.stdout,r.stderr)==(code,want,b''),(r.returncode,r.stdout[:500],r.stderr,want[:500])
  count+=1
 def receipt(r):return next(json.loads(line) for line in r.stdout.splitlines() if line.startswith(b'{') and b'"compiled"' in line)
 def build(src,out,mode=(),more=(),p=P):
  return run(['compiler',*mode,'build',src,'--cc',CC,'-o',out,*more],p=p)
 # A real maintenance console generates identifiers, percentage, battery and
 # cold-temperature reports. Parsed exact-width command-line inputs and values.
 report=root/'telemetry.portal'
 report.write_text('''
fn main()->i64{
 if argc()!=8{return 1;}
 let sensor:result<u64>=parse_u64(arg(1));
 let seq:result<u32>=parse_u32(arg(2));
 let humidity:result<u8>=parse_u8(arg(3));
 let battery:result<u16>=parse_u16(arg(4));
 let delta:result<i16>=parse_i16(arg(5));
 let jitter:result<i8>=parse_i8(arg(6));
 let bias:result<i32>=parse_i32(arg(7));
 if !is_ok(sensor)||!is_ok(seq)||!is_ok(humidity)||!is_ok(battery)||!is_ok(delta)||!is_ok(jitter)||!is_ok(bias){return 2;}
 if value(humidity)>100u8{return 3;}
 print(format("sensor={} seq={:012} rh={:03}% mv={:05} delta={} jitter={:04} bias={}\\n",value(sensor),value(seq),value(humidity),value(battery),value(delta),value(jitter),value(bias)));
 return 0;
}''')
 if BASE:
  r=run(['compiler','build',report,'--cc',CC,'-o',root/'old-report'],1,p=BASE)
  assert b'unsupported field type u64' in r.stderr,r.stderr
 expected_inputs=(
    (2**64-1,2**32-1,7,9,-32768,-7,-2**31),
    (0,0,0,65535,32767,127,2**31-1),
    (2**63,2147483648,100,1200,-1,-128,0),
 )
 def expected(vals):
  a,b,c,d,e,f,g=map(str,vals)
  return ('sensor='+a+' seq='+b.zfill(12)+' rh='+c.zfill(3)+'% mv='+d.zfill(5)+' delta='+e+' jitter='+f.zfill(4)+' bias='+g+'\n').encode()
 for mode,tag in (((), 'ordinary'),(('--callables',),'typed'),(('--edition','graph-v1'),'graph')):
  exe=root/('report-'+tag)
  build(report,exe,mode)
  for vals in expected_inputs:proc(exe,tuple(map(str,vals)),expected(vals))
  proc(exe,tuple(map(str,(2**64,1,10,10,1,1,1))),code=2)
  proc(exe,tuple(map(str,(1,1,101,10,1,1,1))),code=3)
  proc(exe,(),code=1)
 print('telemetry: all 3 compile modes and valid/invalid entry cases passed',flush=True)
 # Held-out deterministic oracle, all seven widths including full unsigned max.
 rng=random.Random(0x20F04)
 lines=['fn main()->i64{'];out=[]
 widths={'u8':(0,2**8-1),'u16':(0,2**16-1),'u32':(0,2**32-1),'u64':(0,2**64-1),'i8':(-2**7,2**7-1),'i16':(-2**15,2**15-1),'i32':(-2**31,2**31-1)}
 fields=0
 for typ,(lo,hi) in widths.items():
  values=sorted(set([lo,hi,0,1,9,10,99,min(100,hi),min(127,hi),lo+1,hi-1,*([-1,-9,-10] if lo<0 else []),*(rng.randint(lo,hi) for _ in range(12))]))
  for j,val in enumerate(values):
   for w in (0,1,3,5,10,20,21,1024):
    # Large max width retained 1 per width/value set instead of every case.
    if w==1024 and val not in (lo,hi,0):continue
    f='{}' if not w else '{:0'+str(w)+'}'
    lines.append('print(format("'+f+'\\n",'+str(val)+typ+'));')
    out.append(str(val).zfill(w)+'\n');fields+=1
 lines.append('return 0;}')
 oracle=root/'oracle.portal';oracle.write_text('\n'.join(lines))
 oracle_bytes=''.join(out).encode()
 for mode,tag in (((), 'ordinary'),(('--callables',),'typed'),(('--edition','graph-v1'),'graph')):
  exe=root/('oracle-'+tag);build(oracle,exe,mode);proc(exe,want=oracle_bytes)
 print('oracle:',fields,'formatted fields × 3 native modes; SHA256',hashlib.sha256(oracle_bytes).hexdigest(),flush=True)
 # Source order/evaluation, nested scratch, immutable lifetime and binary bytes.
 lifetime=root/'lifetime.portal'
 lifetime.write_text('''
fn one(trace:vec<i64>)->u8{push(trace,1);return 9u8;}
fn two(trace:vec<i64>)->i32{push(trace,2);return -19i32;}
fn three(trace:vec<i64>)->u64{push(trace,3);return 18446744073709551615u64;}
fn local(trace:vec<i64>)->str{
 arena{
  return format("{{Reading}} {:03}\\u0000{:05} value={}",one(trace),two(trace),three(trace));
 }
}
fn main()->i64{
 let trace:vec<i64>=vec_new<i64>();
 let outer:str=local(trace);
 arena{print(format("{}",format("[{}]",0u64)));}
 print(outer);
 if length(trace)!=3{return 1;}
 print(format("|{},{},{}|{:01}|{}|{}|{}|{}",get(trace,0),get(trace,1),get(trace,2),1u16,-7i8,1.5,true,"done"));
 return 0;
}
''')
 life=b'[0]{Reading} 009\x00-0019 value=18446744073709551615|1,2,3|1|-7|1.5|true|done'
 for mode,tag in (((), 'ordinary'),(('--callables',),'typed'),(('--edition','graph-v1'),'graph')):
  exe=root/('life-'+tag);build(lifetime,exe,mode);proc(exe,want=life)
 # Existing literal grammar, field count and no padding for float/string/bool.
 bad=[
  ('format("{",1u8)','expected {}'),('format("}",1u8)','expected {}'),
  ('format("{:00}",1u8)','expected {}'),('format("{:0}",1u8)','expected {}'),
  ('format("{:01025}",1u8)','expected {}'),('format("{:x}",1u8)','expected {}'),
  ('format("{}")','missing argument'),('format("x",1u8)','extra argument'),
  ('format("{:04}",1.5)','requires an integer'),('format("{:04}",true)','requires an integer'),
  ('format("{:04}","str")','requires an integer'),('format("{}",parse_u64("1"))','unsupported field type'),
  ('format(t,1u8)','literal template'),
  ('format("'+'{}'*65+'",'+','.join(['1u8']*65)+')','at most 64 fields')
 ]
 err=root/'invalid.portal'
 for mode in ((),('--callables',),('--edition','graph-v1')):
  for expression,msg in bad:
   err.write_text('fn main()->i64{let t:str="{}";print('+expression+');return 0;}')
   r=run(['compiler',*mode,'check',err],1)
   assert msg.encode() in r.stderr,(expression,r.stderr)
 # Max 64 fields, escaped braces and width 1024, still valid.
 limit=root/'limit.portal'
 limit.write_text('fn main()->i64{print(format("{{'+('|'.join(['{}']*64))+'}}",'+','.join(['0u64']*64)+'));return 0;}')
 build(limit,root/'limit');proc(root/'limit',want=('{'+('|'.join(['0']*64))+'}').encode())
 print('side effects, arena lifetime, nested format, NUL bytes, 42 malformed cases, max fields passed',flush=True)
 # Exact no-change control against RC20. Old C emission and native cached
 # objects remain byte-identical, and only changed width formatting adds helper.
 if BASE:
  old=root/'legacy.portal'
  old.write_text('fn main()->i64{print(format("{{old}} {:05} {} {} {}",-7,true,1.5,"ok"));return 0;}')
  for mode,tag in (((), 'ordinary'),(('--callables',),'typed'),(('--edition','graph-v1'),'graph')):
   args=['compiler',*mode,'emit-c',old]
   assert run(args,p=BASE).stdout==run(args).stdout
  cache=root/'legacy-cache'
  build(old,root/'old',more=['--incremental-dir',cache],p=BASE)
  r=build(old,root/'new',more=['--incremental-dir',cache])
  assert not receipt(r)['compiled'] and set(receipt(r)['reused'])=={'legacy.portal','<entry>'}
  assert (root/'old').read_bytes()==(root/'new').read_bytes()
  proc(root/'new',want=b'{old} -0007 true 1.5 ok')
 # Multi-module graph-incremental real report: width formatting helper from
 # an imported function parameter, even without a width literal in that body.
 project=root/'graph-report';run(['--edition','graph-v1','new',project])
 part=project/'src/line.portal';part.write_text('pub fn line(id:u64,delta:i16)->str{return format("id={} delta={:05}",id,delta);}')
 main=project/'src/main.portal';main.write_text('use "line.portal" as line; fn main()->i64{print(line::line(18446744073709551615u64,-8i16));return 0;}')
 r=run(['build','--incremental','--cc',CC],cwd=project);assert set(receipt(r)['compiled'])=={'src/line.portal','src/main.portal'}
 exe=project/'.portal/bin/graph-report';proc(exe,want=b'id=18446744073709551615 delta=-0008')
 r=run(['build','--incremental','--cc',CC],cwd=project);assert not receipt(r)['compiled']
 part.write_text(part.read_text().replace('delta={:05}','delta={:06}'))
 r=run(['build','--incremental','--cc',CC],cwd=project);assert receipt(r)['compiled']==['src/line.portal'] and receipt(r)['reused']==['src/main.portal']
 proc(exe,want=b'id=18446744073709551615 delta=-00008')
 # Ordinary incremental compiles oracle and reuses identical objects.
 for mode,tag in (((), 'ordinary'),(('--edition','graph-v1'),'graph')):
  exe=root/('oracle-inc-'+tag);cache=root/('inc-'+tag)
  build(oracle,exe,mode,['--incremental-dir',cache]);proc(exe,want=oracle_bytes)
  r=build(oracle,exe,mode,['--incremental-dir',cache]);assert not receipt(r)['compiled']
 print('graph multi-module incremental and ordinary/graph incremental oracle passed',flush=True)
 print(count,'CLI/native controls passed',flush=True)
