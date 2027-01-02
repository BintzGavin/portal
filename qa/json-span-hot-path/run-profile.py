"""Measure exact JSON scanner and memory comparators from two source SDKs."""
import argparse,pathlib,subprocess,tempfile,statistics,random,json
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
src=pathlib.Path(__file__).resolve().parent;rng=random.Random(95);rows={}
with tempfile.TemporaryDirectory(prefix='portal-json-profile-')as d:
 root=pathlib.Path(d);exes={}
 for flavor,portal in [('stock',a.stock),('candidate',a.portal)]:
  sdk=portal.resolve().parents[1];exe=root/flavor;exes[flavor]=exe
  subprocess.run([a.cc,'-O2','-std=gnu11','-I',str(sdk/'lib'),'-DJSON_HEADER="'+str(sdk/'lib/json_dom_runtime.h')+'"',str(src/'profile.c'),'-o',str(exe)],check=True)
 for n,reps in [(4096,4000),(1048576,32),(8388608,8)]:
  for period in (0,256,16):
   for operation in ('parse','quote'):
    samples={v:[]for v in ('stock','candidate','comparator')}
    for _ in range(7):
     order=list(samples);rng.shuffle(order)
     for variant in order:
      exe=exes['candidate' if variant=='comparator' else variant]
      op=('scan' if period==0 and operation=='parse' else operation+'floor') if variant=='comparator' else operation
      text=subprocess.check_output([str(exe),str(n),str(reps),str(period),op],text=True,timeout=90)
      samples[variant].append(float(text.split()[0]))
    med={v:statistics.median(x)/reps for v,x in samples.items()}
    rows[f'{n}:{period}:{operation}']={'bytes':n,'escape_period':period,'operation':operation,'reps':reps,'times':samples,'median_s_per_call':med,'speedup':med['stock']/med['candidate'],'candidate_vs_comparator':med['candidate']/med['comparator']}
print(json.dumps(rows,indent=2))
if a.out:a.out.write_text(json.dumps(rows,indent=2)+'\n')
