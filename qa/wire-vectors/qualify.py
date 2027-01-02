"""Actual native RC100 wire-vector qualification and paired workload measurement."""
from pathlib import Path
import argparse,hashlib,json,os,random,statistics,subprocess,sys,tempfile,time
p=argparse.ArgumentParser()
for key in ('stock','portal','fixtures','kernel','out'):p.add_argument('--'+key,type=Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',required=True);p.add_argument('--pin-cpu',type=int);p.add_argument('--trials',type=int,default=7)
a=p.parse_args();stock=a.stock.resolve();portal=a.portal.resolve();f=a.fixtures.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
if a.pin_cpu is not None:os.sched_setaffinity(0,{a.pin_cpu})
os.environ['PYTHONDONTWRITEBYTECODE']='1'
def sha(b):return hashlib.sha256(b).hexdigest()
manifest=json.loads((f/'frozen.json').read_text())
assert sha((f/'frozen.json').read_bytes())=='a1b8895669172922003fa62c3d9bb5760ca4b9c71d2a7d07d74e47aa2b39f42b'
for row in manifest['files']:
 b=(f/row['path']).read_bytes();assert len(b)==row['bytes']and sha(b)==row['sha256'],row
def run(cmd,**kw):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120,**kw);return z.returncode,z.stdout,z.stderr
def ok(cmd,**kw):
 z=run(cmd,**kw);assert z[0]==0,(cmd,z[2]);return z
def build(P,mode,src,cc,exe,*flags):
 return ok([P,'compiler',*mode,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe,*flags])
def emit(P,mode,src):return ok([P,'compiler',*mode,'emit-c',src,'--source-root',src.parent])[1]
def timed(exe,path,want_sha):
 with tempfile.TemporaryFile()as stdout,tempfile.TemporaryFile()as stderr:
  start=time.monotonic_ns();p=subprocess.Popen([exe,path],stdout=stdout,stderr=stderr)
  _,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
  wall=(time.monotonic_ns()-start)/1e6
  stdout.seek(0);stderr.seek(0);o=stdout.read();e=stderr.read()
  assert p.returncode==0 and not e and sha(o)==want_sha
  return dict(cpu_ms=(usage.ru_utime+usage.ru_stime)*1e3,wall_ms=wall,process_peak_rss_kib=usage.ru_maxrss,stdout_sha256=sha(o))
modes=[('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]
rows=[];times=[];kernel_rows=[]
lib=portal.parents[1]/'lib'
with tempfile.TemporaryDirectory(prefix='portal-wire-native-')as td:
 d=Path(td)
 order=d/'order.portal';order.write_text('''fn mark_data(log:vec<i64>)->str{push(log,1);return "ab";}
fn mark_offset(log:vec<i64>)->i64{push(log,2);return 0;}
fn mark_count(log:vec<i64>)->i64{push(log,3);return 2;}
fn mark_order(log:vec<i64>)->bool{push(log,4);return false;}
fn main()->i64{let log:vec<i64>=vec_new<i64>();let r:result<vec<u16>>=read_vector<u16>(mark_data(log),mark_offset(log),mark_count(log),mark_order(log));if is_ok(r)||length(log)!=4{return 1;}for i in range(0,4){if get(log,i)!=i+1{return 2;}}print("OK");return 0;}
''')
 noops=d/'old.portal';noops.write_text('fn main()->i64{let v:vec<u16>=vec_new<u16>();push(v,7u16);let b:buffer=buffer_new();let n:result<i64>=buffer_write_int(b,7,2,false,false);print(u16_text(get(v,0)));return 0;}\n')
 negatives={
 'float':'fn main()->i64{let r:result<vec<f32>>=read_vector<f32>("abcd",0,1,false);return 0;}',
 'bool':'fn main()->i64{let r:result<vec<bool>>=read_vector<bool>("a",0,1,false);return 0;}',
 'record':'record R {a:i64;} fn main()->i64{let r:result<vec<R>>=read_vector<R>("abcdef",0,1,false);return 0;}',
 'legacy':'fn main()->i64{let b:buffer=buffer_new();let v:vec_i64=vec_i64();let r:result<i64>=buffer_write_vector<i64>(b,v,false);return 0;}',
 'mismatch':'fn main()->i64{let b:buffer=buffer_new();let v:vec<u16>=vec_new<u16>();let r:result<i64>=buffer_write_vector<i16>(b,v,true);return 0;}',
 'arity':'fn main()->i64{let r:result<vec<u16>>=read_vector<u16>("abc",0,1);return 0;}',
 'worker-read':'fn f(x:i64)->i64{let r:result<vec<u16>>=read_vector<u16>("ab",0,1,false);return 1;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,f,1);return 0;}',
 'worker-write':'fn f(x:i64)->i64{let v:vec<u16>=vec_new<u16>();let b:buffer=buffer_new();let r:result<i64>=buffer_write_vector<u16>(b,v,false);return 1;}fn main()->i64{let v:vec<i64>=vec_new<i64>();push(v,1);let w:vec<i64>=parallel_map(v,f,1);return 0;}'}
 for name,src in negatives.items():(d/(name+'.portal')).write_text(src)
 for mode_name,mode in modes:
  old=emit(stock,mode,noops);new=emit(portal,mode,noops)
  assert old==new and b'lt_wire_'not in new
  rows.append(dict(mode=mode_name,case='stock-emitted-C-parity',sha256=sha(new)))
 for cc in (a.gcc,a.clang):
  ccname=Path(cc).name
  bins={}
  for workload in ('samples','ids'):
   src=f/f'{workload}-scalar.portal';exe=d/f'{ccname}-{workload}-scalar'
   build(stock,[],src,cc,exe);bins[(workload,'scalar')]=exe
   for mode_name,mode in modes:
    src=f/f'{workload}-bulk.portal';exe=d/f'{ccname}-{workload}-{mode_name}'
    build(portal,mode,src,cc,exe)
    if mode_name=='ordinary':bins[(workload,'bulk')]=exe
    for case in manifest['contracts']:
     if case['workload']!=workload:continue
     expected=(f/case['expected']).read_bytes()if case['expected']else b''
     z=run([exe,f/case['input']]);assert z==(case['exit'],expected,b''),(ccname,mode_name,case['case'],z[0],z[2])
     rows.append(dict(cc=ccname,mode=mode_name,workload=workload,case=case['case'],exit=z[0],stdout_sha256=sha(z[1])))
   for case in manifest['contracts']:
    if case['workload']!=workload:continue
    expected=(f/case['expected']).read_bytes()if case['expected']else b''
    z=run([bins[(workload,'scalar')],f/case['input']]);assert z==(case['exit'],expected,b''),(ccname,'scalar',case['case'],z[0],z[2])
    rows.append(dict(cc=ccname,mode='scalar-stock',workload=workload,case=case['case'],exit=z[0],stdout_sha256=sha(z[1])))
  for mode_name,mode in modes:
   for control in (f/'controls.portal',order):
    exe=d/f'{ccname}-{mode_name}-{control.stem}';build(portal,mode,control,cc,exe)
    assert ok([exe])[1:]==(b'OK',b'')
    rows.append(dict(cc=ccname,mode=mode_name,case=control.stem,pass_=True))
   for name in negatives:
    z=run([portal,'compiler',*mode,'check',d/(name+'.portal'),'--cc',cc])
    assert z[0]!=0,(mode,name)
    if name.startswith('worker-'):assert b'forbidden effect'in z[2],z
    rows.append(dict(cc=ccname,mode=mode_name,case=name,refused=True,stderr_sha256=sha(z[2])))
   report=json.loads(ok([portal,'compiler',*mode,'effects',f/'controls.portal'])[1])
   sites={(s['operation'],s['effect'])for fn in report['functions']for s in fn['sites']}
   assert ('read_vector','mutable_collection')in sites and ('buffer_write_vector','mutable_collection')in sites
   rows.append(dict(cc=ccname,mode=mode_name,case='effect-report',mutable_collection=True))
  # Actual portable C path with all eight widths/endian/ownership source checks.
  cfile=d/f'{ccname}-portable-controls.c';cfile.write_bytes(emit(portal,[],f/'controls.portal'));exe=d/f'{ccname}-portable-controls'
  ok([cc,'-std=c11','-O2','-DLT_PORTABLE_READS=1','-I',lib,cfile,'-o',exe])
  assert ok([exe])[1:]==(b'OK',b'')
  rows.append(dict(cc=ccname,case='portable-all-widths',pass_=True))
  # Actual generated kernel: fake overflowing C metadata, guard pages, zero
  # tracked blocks/readers, memory-copy comparators (not wire-semantic bounds).
  emitted=emit(portal,[],f/'kernel.portal');anchor=b'int main(int argc,char **argv)'
  assert emitted.count(anchor)==1
  cfile=d/f'{ccname}-actual-kernel.c';cfile.write_bytes(emitted.replace(anchor,b'int portal_fixture_main(int argc,char **argv)',1)+b'\n'+a.kernel.read_bytes())
  for profile,flags in [('native',[]),('portable',['-DLT_PORTABLE_READS=1'])]:
   exe=d/f'{ccname}-kernel-{profile}'
   # LT_TRACK is only in this focused allocation/guard/comparator harness.
   ok([cc,'-std=c11','-O2','-DLT_TRACK=1','-I',lib,*flags,cfile,'-o',exe])
   z=ok([exe,*(['guard-only']if profile=='portable'else [])])
   results=[json.loads(line)for line in z[1].splitlines()]
   assert results[0]=={'guards':'pass','live_blocks':0,'readers':0}
   if profile=='native':assert len(results)==85
   else:assert len(results)==1
   kernel_rows.extend(dict(cc=ccname,profile=profile,**r)for r in results)
  # Incremental distinct module edit exercises generated common helper and
  # unchanged ordinary/graph partition invalidation.
  for mode_name,mode in (modes[0],modes[2]):
   work=d/f'{ccname}-{mode_name}-inc';work.mkdir()
   mod=work/'wire.portal';main=work/'main.portal'
   original='pub fn recode(data:str)->str{let r:result<vec<u16>>=read_vector<u16>(data,0,2,false);let b:buffer=buffer_new();if !is_ok(r){return "";}if !is_ok(buffer_write_vector<u16>(b,value(r),true)){return "";}return buffer_take(b);}\n'
   main.write_text('use "wire.portal" as wire;fn main()->i64{print(wire::recode("abcd"));return 0;}\n')
   exe=work/'app';cache=work/'objects'
   seen=[]
   for changed,want in [(False,b'badc'),(False,b'badc'),(True,b'abcd'),(False,b'badc')]:
    mod.write_text(original.replace('0,2,false','0,2,true')if changed else original)
    build(portal,mode,main,cc,exe,'--incremental-dir',cache)
    assert ok([exe])[1:]==(want,b'');seen.append(sha(exe.read_bytes()))
   assert seen[0]==seen[1]==seen[3]and seen[0]!=seen[2]
   rows.append(dict(cc=ccname,mode=mode_name,case='incremental-edit-restore',binary_sha256=seen))
  # Paired complete executable CPU times. No data-specific compiler tuning.
  rng=random.Random(4907)
  for workload in ('samples','ids'):
   # Small and large held input distributions; compare complete native
   # executable, stdout and input parsing, not just kernel.
   for size in ('small','large'):
    case=next(x for x in manifest['contracts']if x['workload']==workload and x['case']==size)
    for rep in range(a.trials):
     profiles=['scalar','bulk'];rng.shuffle(profiles)
     for profile in profiles:
      r=timed(bins[(workload,profile)],f/case['input'],case['output_sha256'])
      times.append(dict(cc=ccname,workload=workload,size=size,bytes=case['input_bytes'],profile=profile,rep=rep,**r))
   print('native qualification and paired whole workload',ccname,workload,flush=True)
(out/'correctness.json').write_text(json.dumps(rows,indent=2)+'\n')
(out/'whole-app-pairs.json').write_text(json.dumps(times,indent=2)+'\n')
(out/'native-kernel.json').write_text(json.dumps(kernel_rows,indent=2)+'\n')
for cc in (a.gcc,a.clang):
 for workload in ('samples','ids'):
  for size in ('small','large'):
   groups={p:statistics.median(r['cpu_ms']for r in times if r['cc']==Path(cc).name and r['workload']==workload and r['size']==size and r['profile']==p)for p in ('scalar','bulk')}
   print(Path(cc).name,workload,size,groups,'speedup',groups['scalar']/groups['bulk'])
print('correctness rows',len(rows),'timing rows',len(times),'kernel rows',len(kernel_rows))

