"""Independent RLE raster and catalog record aggregation byte/summary oracles."""
import argparse,pathlib,subprocess,tempfile,random,json,hashlib,statistics,time,os,struct
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--candidate',type=pathlib.Path,required=True);p.add_argument('--reserve-loop',type=pathlib.Path);p.add_argument('--cc',default='gcc');p.add_argument('--pin-cpu',type=int);p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
if a.pin_cpu is not None:assert a.pin_cpu in os.sched_getaffinity(0);os.sched_setaffinity(0,{a.pin_cpu})
stock=a.stock.resolve();candidate=a.candidate.resolve();reserve=a.reserve_loop.resolve()if a.reserve_loop else None;src=pathlib.Path(__file__).resolve().parent
def run(cmd,want=0):
 z=subprocess.run([str(x)for x in cmd],capture_output=True,timeout=90);assert z.returncode==want,(cmd,z.returncode,z.stdout[:500],z.stderr[:1000]);return z
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
def stock_body():return "let n:i64=length(src);var i:i64=0;while i<n{push(dst,get(src,i));i=i+1;}return ok<i64>(n);"
def candidate_body():return 'return try_extend(dst,src);'
def encode_runs(runs):return b''.join(struct.pack('<HH',n,v)for n,v in runs)
def summary(runs):
 n=total=weighted=0;lo=65535;hi=0
 for count,v in runs:
  if count:lo=min(lo,v);hi=max(hi,v)
  total+=count*v
  # Analytical sum of the same periodic weight, independent of per-element native execution.
  cycles,tail=divmod(count,257);weight=cycles*(257*258//2)
  at=n%257
  weight+=sum((at+i)%257+1 for i in range(tail))
  weighted+=v*weight;n+=count
 return f'{n},{lo},{hi},{total},{weighted}'.encode()
def measure(executable,args):
 started=time.perf_counter()
 p=subprocess.Popen([str(executable),*[str(x)for x in args]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 pid,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
 assert p.returncode==0
 return {'wall_s':time.perf_counter()-started,'cpu_s':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss}
rng=random.Random(960117)
runs=[(0,65535),(1,65535),(2,0),(257,1)]
runs.extend((rng.choice([1,7,63,64,255,1024,8192,24000,65535]),rng.randrange(65536))for _ in range(400))
held_runs=[(1,0),(16,65535),(31,32768),(0,17),(3,513),(129,1)]
held_runs.extend((rng.randrange(0,4097),rng.randrange(65536))for _ in range(48))
batches=[]
for i in range(120):
 batch=[]
 for j in range(rng.choice([0,1,4,16,64,128,240])):
  k=i*1000+j;batch.append({'sku':f'item-{k}','label':{'title':rng.choice(['café','東京','ordinary','a\\b','quote "x"','\x00special'])+f'-{k}','lang':rng.choice(['en','ja','fr'])},'count':rng.randrange(-1000,1001)})
 batches.append(batch)
held_batches=[[{'sku':'a','label':{'title':'é\x00x','lang':'fr'},'count':0}],[],[{'sku':'a','label':{'title':'changed','lang':'en'},'count':-7},{'sku':'z','label':{'title':'東京','lang':'ja'},'count':9223372036854775807}]]
rows=[]
with tempfile.TemporaryDirectory(prefix='portal-vector-native-')as d:
 root=pathlib.Path(d)
 raster=root/'raster.rle';raster.write_bytes(encode_runs(runs));held=root/'held.rle';held.write_bytes(encode_runs(held_runs))
 catalog=root/'catalog.jsonl';catalog.write_bytes(b'\n'.join(canon(x)for x in batches));catalog_held=root/'catalog-held.jsonl';catalog_held.write_bytes(b'\n'.join(canon(x)for x in held_batches))
 for mode,flags in [('ordinary',[]),('typed',['--callables']),('graph',['--edition','graph-v1'])]:
  for app in ('raster','catalog'):
   exes={};template=(src/(app+'.template')).read_text();mark='APPEND_POD'if app=='raster'else'APPEND_TEXT'
   variants=[('stock',stock,stock_body()),('bulk',candidate,candidate_body())]
   if reserve and not flags:variants.append(('reserve-loop',reserve,candidate_body()))
   for flavor,sdk,body in variants:
    source=root/(mode+'-'+app+'-'+flavor+'.portal');source.write_text(template.replace(mark,body));exe=root/(mode+'-'+app+'-'+flavor)
    run([sdk,'compiler',*flags,'build',source,'--source-root',root,'--cc',a.cc,'-o',exe]);exes[flavor]=exe
   if app=='raster':
    cases=[([raster,'summary'],summary(runs)),([held,'raw'],b''.join(struct.pack('<H',v)*n for n,v in held_runs)),([held,'summary'],summary(held_runs))]
   else:cases=[([catalog],canon([x for b in batches for x in b])),([catalog_held],canon([x for b in held_batches for x in b]))]
   for args,expected in cases:
    for flavor,exe in exes.items():
     z=run([exe,*args]);assert z.stdout==expected and z.stderr==b'',(mode,app,flavor,z.stdout[:100],expected[:100])
   row={'app':app,'mode':mode,'exact_cases':len(cases),'oracles':[sha(b)for _,b in cases],'input_bytes':cases[0][0][0].stat().st_size,'items':sum(n for n,v in runs)if app=='raster'else sum(map(len,batches))}
   if not flags:
    args=cases[0][0];samples={v:[]for v in exes}
    for exe in exes.values():measure(exe,args)
    for _ in range(15):
     order=list(exes);rng.shuffle(order)
     for flavor in order:samples[flavor].append(measure(exes[flavor],args))
    row['samples']=samples;row['medians']={flavor:{metric:statistics.median(x[metric]for x in values)for metric in ('wall_s','cpu_s','peak_rss_kib')}for flavor,values in samples.items()}
    row['cpu_speedup']={flavor:row['medians']['stock']['cpu_s']/x['cpu_s']for flavor,x in row['medians'].items()}
   rows.append(row);print(mode,app,row.get('cpu_speedup','exact'),flush=True)
if a.out:a.out.write_text(json.dumps({'compiler':subprocess.check_output([a.cc,'--version'],text=True).splitlines()[0],'pinned_cpu':a.pin_cpu,'cases':rows},indent=2)+'\n')
