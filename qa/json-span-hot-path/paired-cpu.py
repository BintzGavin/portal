"""Independent generated JSON DOM and typed catalog workloads, exact native bytes."""
import argparse,pathlib,subprocess,tempfile,random,json,hashlib,statistics,time,resource,os
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path);p.add_argument('--pin-cpu',type=int);a=p.parse_args()
if a.pin_cpu is not None:
 assert a.pin_cpu in os.sched_getaffinity(0);os.sched_setaffinity(0,{a.pin_cpu})
stock=a.stock.resolve();portal=a.portal.resolve();src=pathlib.Path(__file__).resolve().parent;rows=[]
def run(cmd,want=0,**kw):
 z=subprocess.run([str(x)for x in cmd],timeout=90,**kw);assert z.returncode==want,(cmd,z.returncode,z.stderr[:1000]);return z
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
rng=random.Random(1302701)
# These two application inputs are selected independently of the scanner's training spans.
def paragraph(n):
 tokens=['temperature','check','analysis','location','transport','sensor','record','batch','section','école','東京','🙂','a/b','"quoted"','back\\slash','line\nnext','tab\tstop','nul\x00value','\rreturn']
 result=[];size=0
 while size<n:
  t=rng.choice(tokens) if rng.randrange(8)==0 else rng.choice(tokens[:9])
  result.append(t);size+=len(t)+1
 return ' '.join(result)
# Structured diagnostics: mixed ordinary text and actual escaped traces, nested metadata.
report={'title':'diagnostic archive','events':[{'id':i,'severity':rng.choice(['warn','info','error']),'context':{'source':'ingest','active':i%2==0},'message':paragraph(rng.choice([120,512,2048,8192])),'retry':None} for i in range(1150)]}
# Independent typed content catalog: varying text lengths, realistic multi-language snippets and short keys.
catalog=[{'title':paragraph(rng.randrange(8,100)),'body':paragraph(rng.choice([8,32,128,512,1536,4096])),'locale':rng.choice(['en','fr','ja','de']),'id':i-1300} for i in range(2000)]
# Held dense tiny-record workload to detect a short-field regression, not a speed marketing target.
dense=[{'id':i,'status':rng.choice(['ok','warn','down']),'message':paragraph(rng.randrange(1,30))}for i in range(16000)]
with tempfile.TemporaryDirectory(prefix='portal-json-held-')as d:
 root=pathlib.Path(d)
 datasets=[]
 for label,app,obj in [('reports','roundtrip-dom',report),('catalog','roundtrip-typed',catalog),('dense-short','roundtrip-dom',dense)]:
  canonical=canon(obj);filename=root/(label+'.json')
  # Feed whitespace and alternative input escaping, require canonical bytes after native processing.
  if label=='dense-short':incoming=json.dumps(obj,ensure_ascii=True).encode()
  else:incoming=json.dumps(obj,ensure_ascii=False,indent=1).encode()
  filename.write_bytes(incoming);datasets.append((label,app,filename,canonical))
 for mode,flags in [('ordinary',[])]:
  apps={}
  for app in ('roundtrip-dom','roundtrip-typed'):
   exes={}
   for flavor,sdk in [('stock',stock),('candidate',portal)]:
    exe=root/(mode+'-'+app+'-'+flavor);run([sdk,'compiler',*flags,'build',src/(app+'.portal'),'--source-root',src,'--cc',a.cc,'-o',exe],capture_output=True);exes[flavor]=exe
   apps[app]=exes
  for label,app,filename,expected in datasets:
   exes=apps[app];row={'app':label,'mode':mode,'input_bytes':filename.stat().st_size,'output_bytes':len(expected),'output_sha256':sha(expected)}
   for flavor,exe in exes.items():
    z=run([exe,filename],capture_output=True)
    assert z.stdout==expected and z.stderr==b'',(label,mode,flavor,z.stdout[:100],expected[:100],len(z.stdout),len(expected))
   # Warm both native executables, then alternate paired measurements.
   for flavor in exes:run([exes[flavor],filename],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
   wall={flavor:[] for flavor in exes};cpu={flavor:[] for flavor in exes}
   for _ in range(25):
    order=list(exes);rng.shuffle(order)
    for flavor in order:
     before=resource.getrusage(resource.RUSAGE_CHILDREN);begin=time.perf_counter()
     run([exes[flavor],filename],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
     end=time.perf_counter();after=resource.getrusage(resource.RUSAGE_CHILDREN)
     wall[flavor].append(end-begin);cpu[flavor].append((after.ru_utime-before.ru_utime)+(after.ru_stime-before.ru_stime))
   row['elapsed_wall_s']=wall;row['elapsed_child_cpu_s']=cpu
   row['median_wall_s']={k:statistics.median(v)for k,v in wall.items()}
   row['median_child_cpu_s']={k:statistics.median(v)for k,v in cpu.items()}
   row['speedup']=row['median_child_cpu_s']['stock']/row['median_child_cpu_s']['candidate']
   row['median_paired_cpu_speedup']=statistics.median(x/y for x,y in zip(cpu['stock'],cpu['candidate']))
   rows.append(row);print(mode,label,row.get('speedup','exact'),flush=True)
if a.out:a.out.write_text(json.dumps({'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'pinned_cpu':a.pin_cpu,'cases':rows},indent=2)+'\n')
