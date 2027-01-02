from pathlib import Path
import json,subprocess,random,time,statistics,os,tempfile,psutil,resource,hashlib
p=Path(__file__).resolve().parent;f=p/'fixtures';bin=p/'bin'
portal=Path(os.environ['ADOPTION_PORTAL']);blood=Path(os.environ['ADOPTION_BLOOD']);clang=Path(os.environ['ADOPTION_CLANG']);gcc=Path(os.environ['ADOPTION_GCC']);strip_tool=Path(os.environ['ADOPTION_STRIP']);blood_home=Path(os.environ['ADOPTION_BLOOD_HOME'])
cases=json.loads((p/'cases.json').read_text());rng=random.Random(51167)
def tree_measure(args,env,cwd):
 before=resource.getrusage(resource.RUSAGE_CHILDREN);start=time.monotonic_ns();q=subprocess.Popen(args,env=env,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE);peak=0
 while q.poll() is None:
  try:
   proc=psutil.Process(q.pid);rss=0
   for child in [proc]+proc.children(recursive=True):
    try:rss+=child.memory_info().rss
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
   peak=max(peak,rss)
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
  time.sleep(.005)
 out,err=q.communicate();after=resource.getrusage(resource.RUSAGE_CHILDREN)
 return dict(status=q.returncode,wall_ms=(time.monotonic_ns()-start)/1e6,cpu_ms=(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime)*1000,sampled_tree_rss_kib=peak//1024,stdout=out.decode(errors='replace'),stderr=err.decode(errors='replace'))
def native_contract(lang,task,e):
 for c in cases:
  if c['task']!=task:continue
  d=f/c['name'];q=subprocess.run([e,d,'old.tsv','new.tsv'] if task=='catalog' else [e],input=None if task=='catalog' else (d/'input').read_bytes(),capture_output=True,timeout=30)
  ex=(d/'oracle').read_bytes()
  if task=='worker':assert [json.loads(x) for x in q.stdout.splitlines()]==[json.loads(x) for x in ex.splitlines()]
  else:assert q.stdout==ex
  assert q.returncode==c['rc'] and not q.stderr,(lang,task,c['name'],q.returncode,q.stderr)
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
# Clean independent native outputs, fresh Blood local cache AND db, installed
# std pack shared read-only in sense no install; OS cache not flushed.
d=p/'fresh-builds';d.mkdir(exist_ok=True)
receipt=p/'build-timing.json';rows=json.loads(receipt.read_text()) if receipt.exists() else []
plan=[(task,lang,i) for task in ('catalog','worker') for lang in ('portal','blood') for i in range(3)];rng.shuffle(plan)
for task,lang,i in plan:
 if any((x['task'],x['lang'],x['rep'])==(task,lang,i) for x in rows):continue
 e=d/f'{lang}-{task}-{i}';env=os.environ.copy()
 if lang=='portal':
  args=[portal,'compiler','build',p/'portal'/f'{task}.portal','--cc',gcc,'--opt','O2','-o',e]
  m=tree_measure(args,env,p)
 else:
  with tempfile.TemporaryDirectory(prefix='blood-adoption-clean-') as tmp:
   db=Path(tmp)/'db';cache=Path(tmp)/'cache';cache.mkdir()
   env.update(HOME=str(blood_home),BLOOD_CACHE_DIR=str(cache),BLOOD_OFFLINE='1',BLOOD_TOOLCHAIN='local',BLOOD_CC=str(clang),BLOOD_CPU='generic',BLOOD_JOBS='1')
   args=[blood,'--db',db,'build','--release','--opt','2','--lto','off','--offline','-o',e]
   m=tree_measure(args,env,p/f'blood-{task}')
 assert m['status']==0,(lang,task,m)
 native_contract(lang,task,e)
 strip=d/(e.name+'-stripped');subprocess.run([strip_tool,'-o',strip,e],check=True)
 native_contract(lang,task,strip)
 row=dict(task=task,lang=lang,rep=i,exe_bytes=e.stat().st_size,stripped_bytes=strip.stat().st_size,sha256=sha(e),stripped_sha256=sha(strip),**m)
 rows.append(row);receipt.write_text(json.dumps(rows,indent=2)+'\n')
 print('build',task,lang,i,round(m['wall_ms']),round(m['cpu_ms']),round(m['sampled_tree_rss_kib']/1024,1),row['stripped_bytes'],flush=True)
# Direct paired native runtime on the exact stripped first-build artifacts,
# same immutable inputs, output verified separately; no source changes.
runtime=[];rr=p/'runtime-timing.json'
for c in cases:
 if c['name'] not in ('catalog-27','catalog-13079','worker-29','worker-12007'):continue
 task=c['task'];folder=f/c['name'];out={}
 for lang in ('portal','blood'):
  e=d/f'{lang}-{task}-0-stripped';native_contract(lang,task,e);out[lang]=dict(bytes=e.stat().st_size,sha256=sha(e),wall=[],cpu=[],rss=[])
 for _ in range(15):
  order=['portal','blood'];rng.shuffle(order)
  for lang in order:
   e=d/f'{lang}-{task}-0-stripped';args=[e,folder,'old.tsv','new.tsv'] if task=='catalog' else [e]
   start=time.monotonic_ns();q=subprocess.run([p/'wait',*args],input=None if task=='catalog' else (folder/'input').read_bytes(),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30);elapsed=(time.monotonic_ns()-start)/1e6
   assert q.returncode==0,(lang,c,q.stderr)
   rss,cpu=q.stderr.split();out[lang]['wall'].append(elapsed);out[lang]['cpu'].append(float(cpu));out[lang]['rss'].append(int(rss))
 for lang,x in out.items():x['median']={k:statistics.median(x[k]) for k in ('wall','cpu','rss')}
 runtime.append(dict(case=c['name'],task=task,variants=out));rr.write_text(json.dumps(runtime,indent=2)+'\n');print('runtime',c['name'],{w:x['median'] for w,x in out.items()},flush=True)
