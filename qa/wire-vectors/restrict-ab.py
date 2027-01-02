"""Focused isolated A/B read-vector restrict competitor. A unchanged; no package seal."""
from pathlib import Path
import argparse,hashlib,json,os,random,statistics,subprocess,tempfile,time,shutil
p=argparse.ArgumentParser()
for k in ('a','b','fixtures','kernel','out'):p.add_argument('--'+k,type=Path,required=True)
p.add_argument('--gcc',default='gcc');p.add_argument('--clang',required=True);p.add_argument('--pin-cpu',type=int,default=8)
args=p.parse_args(); A=args.a.resolve(); B=args.b.resolve(); f=args.fixtures.resolve(); out=args.out.resolve()
os.sched_setaffinity(0,{args.pin_cpu});os.environ['PYTHONDONTWRITEBYTECODE']='1'
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
assert digest(A/'SHA256SUMS')=='8c1c7bdca60fb24945191d42875dcb628a7a9583d807d5f2dde77a1aeae8c0b4'
assert digest(f/'frozen.json')=='a1b8895669172922003fa62c3d9bb5760ca4b9c71d2a7d07d74e47aa2b39f42b'
manifest=json.loads((f/'frozen.json').read_text())
for row in manifest['files']:
 b=(f/row['path']).read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256'],row
shutil.copytree(A,B);out.mkdir(parents=True,exist_ok=False)
wire=B/'compiler/bundle/lib/wire_vectors.py'
assert digest(wire)=='028a0f905a3452c275ea6e2634298858e065267cbc0490bac2db49a31b318ef5'
s=wire.read_text();prefix,tail=s.split('\ndef write(',1)
assert prefix.count('v->p[i]')==3;prefix=prefix.replace('v->p[i]','dst[i]')
assert prefix.count('const unsigned char *p=data.p+(size_t)offset;')==1
prefix=prefix.replace('const unsigned char *p=data.p+(size_t)offset;','const unsigned char *restrict p=data.p+(size_t)offset;')
old='v->p=lt_resize_in(v->owner,NULL,n,sizeof({ct}));v->n=v->c=n;'
assert prefix.count(old)==1
prefix=prefix.replace(old,old+'\n  {ct} *restrict dst=v->p;')
wire.write_text(prefix+'\ndef write('+tail)
def seal(root):
 rows={p.relative_to(root).as_posix():digest(p)for p in root.rglob('*')if p.is_file()and p!=root/'SHA256SUMS'}
 (root/'SHA256SUMS').write_text(''.join(rows[p]+'  '+p+'\n'for p in sorted(rows)))
seal(B/'compiler/bundle');seal(B)
def ok(cmd):
 z=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=120);assert z.returncode==0,(cmd,z.stderr);return z.stdout
def run_timed(exe,case):
 with tempfile.TemporaryFile()as so,tempfile.TemporaryFile()as se:
  start=time.monotonic_ns();p=subprocess.Popen([exe,f/case['input']],stdout=so,stderr=se)
  _,st,u=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(st)
  wall=(time.monotonic_ns()-start)/1e6;so.seek(0);se.seek(0);o=so.read();assert p.returncode==0 and not se.read()and sha(o)==case['output_sha256']
  return {'cpu_ms':(u.ru_utime+u.ru_stime)*1000,'wall_ms':wall,'peak_rss_kib':u.ru_maxrss,'stdout_sha256':sha(o)}
rows=[];kernels=[];times=[]
rng=random.Random(43927)
with tempfile.TemporaryDirectory(prefix='wire-restrict-ab-')as td:
 d=Path(td)
 for cc in (args.gcc,args.clang):
  name=Path(cc).name;apps={};kexes={}
  for label,root in [('A',A),('B',B)]:
   bundle=root/'compiler/bundle';P=bundle/'bin/portal'
   for workload in ('samples','ids'):
    src=f/(workload+'-bulk.portal');exe=d/f'{name}-{label}-{workload}'
    ok([P,'compiler','build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe]);apps[label,workload]=exe
    for case in manifest['contracts']:
     if case['workload']!=workload:continue
     z=subprocess.run([exe,f/case['input']],capture_output=True,timeout=120)
     expected=(f/case['expected']).read_bytes()if case['expected']else b''
     assert (z.returncode,z.stdout,z.stderr)==(case['exit'],expected,b''),(label,case)
     rows.append(dict(cc=name,variant=label,workload=workload,case=case['case'],sha256=sha(z.stdout)))
   for mode in ([],['--callables'],['--edition','graph-v1']):
    src=f/'controls.portal';exe=d/f'{name}-{label}-controls'
    ok([P,'compiler',*mode,'build',src,'--source-root',src.parent,'--cc',cc,'--opt','O2','-o',exe]);assert ok([exe])==b'OK'
    rows.append(dict(cc=name,variant=label,mode=mode,case='all-widths'))
   src=f/'kernel.portal';raw=ok([P,'compiler','emit-c',src,'--source-root',src.parent])
   anchor=b'int main(int argc,char **argv)';assert raw.count(anchor)==1
   c=d/f'{name}-{label}-kernel.c';c.write_bytes(raw.replace(anchor,b'int portal_fixture_main(int argc,char **argv)',1)+b'\n'+args.kernel.read_bytes())
   for portable in (False,True):
    exe=d/f'{name}-{label}-kernel-{portable}'
    flags=['-DLT_PORTABLE_READS=1']if portable else []
    ok([cc,'-std=c11','-O2','-DLT_TRACK=1','-I',bundle/'lib',*flags,c,'-o',exe])
    assert json.loads(ok([exe,'guard-only']))=={'guards':'pass','live_blocks':0,'readers':0}
    rows.append(dict(cc=name,variant=label,portable=portable,case='guards'))
    if not portable:kexes[label]=exe
  for pair in range(5):
   labels=['A','B'];rng.shuffle(labels)
   for label in labels:
    z=[json.loads(line)for line in ok([kexes[label]]).splitlines()]
    assert len(z)==85 and z[0]=={'guards':'pass','live_blocks':0,'readers':0}
    kernels.extend(dict(cc=name,variant=label,pair=pair,**r)for r in z[1:])
  for workload in ('samples','ids'):
   case=next(x for x in manifest['contracts']if x['workload']==workload and x['case']=='large')
   for rep in range(11):
    labels=['A','B'];rng.shuffle(labels)
    for label in labels:times.append(dict(cc=name,variant=label,workload=workload,rep=rep,**run_timed(apps[label,workload],case)))
summary=[]
for cc in (args.gcc,args.clang):
 name=Path(cc).name
 for size in (2097152,33554432):
  for path in ('decode-native','decode-swapped','decode-copy-reference'):
   med={v:statistics.median(r['cpu_ms']for r in kernels if r['cc']==name and r['variant']==v and r['bytes']==size and r['path']==path)for v in ('A','B')}
   summary.append(dict(cc=name,bytes=size,path=path,**med,speedup=med['A']/med['B']))
 for workload in ('samples','ids'):
  med={v:statistics.median(r['cpu_ms']for r in times if r['cc']==name and r['variant']==v and r['workload']==workload)for v in ('A','B')}
  summary.append(dict(cc=name,workload=workload,**med,speedup=med['A']/med['B']))
result={'A_kit_manifest':digest(A/'SHA256SUMS'),'B_kit_manifest':digest(B/'SHA256SUMS'),'B_bundle_manifest':digest(B/'compiler/bundle/SHA256SUMS'),'B_wire_source':digest(wire),'summary':summary,'correctness':rows,'kernel_rows':kernels,'whole_app_rows':times}
(out/'restrict-ab.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(summary,indent=2))

