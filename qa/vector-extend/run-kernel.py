"""Actual emitted-C vector append, allocation counts, and memmove comparator."""
import argparse,json,pathlib,subprocess,tempfile,random,statistics,os
p=argparse.ArgumentParser();p.add_argument('--stock',type=pathlib.Path,required=True);p.add_argument('--candidate',type=pathlib.Path,required=True);p.add_argument('--reserve-loop',type=pathlib.Path);p.add_argument('--cc',default='gcc');p.add_argument('--pin-cpu',type=int);p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
src=pathlib.Path(__file__).resolve().parent;rng=random.Random(96011);rows={}
if a.pin_cpu is not None:assert a.pin_cpu in os.sched_getaffinity(0);os.sched_setaffinity(0,{a.pin_cpu})
with tempfile.TemporaryDirectory(prefix='portal-vector-kernel-')as d:
 root=pathlib.Path(d);exes={}
 variants=[('stock',a.stock,'kernel-stock.portal'),('bulk',a.candidate,'kernel-candidate.portal')]
 if a.reserve_loop:variants.append(('reserve-loop',a.reserve_loop,'kernel-candidate.portal'))
 for flavor,portal,source in variants:
  sdk=portal.resolve().parents[1];generated=root/(flavor+'.c');exe=root/flavor;exes[flavor]=exe
  generated.write_bytes(subprocess.check_output([str(portal.resolve()),'compiler','emit-c',str(src/source)]))
  subprocess.run([a.cc,'-O2','-std=gnu11','-I',str(sdk/'lib'),'-DPROGRAM="'+str(generated)+'"',str(src/'kernel.c'),'-Wl,--wrap=malloc','-Wl,--wrap=realloc','-o',str(exe)],check=True)
 for n,reps in [(1024,20000),(1048576,64),(16777216,8)]:
  for mode in ('fresh','preallocated'):
   choices=list(exes)+(['floor']if mode=='preallocated'else[])
   vals={v:[]for v in choices}
   for _ in range(7):
    order=list(vals);rng.shuffle(order)
    for v in order:
     text=subprocess.check_output([str(exes['bulk'if v=='floor'else v]),str(n),str(reps),'floor'if v=='floor'else mode],text=True,timeout=120)
     t,m,ra,_=text.split();vals[v].append({'elapsed_s':float(t),'malloc_calls':int(m),'realloc_calls':int(ra)})
   med={v:{'s_per_append':statistics.median(x['elapsed_s']for x in z)/reps,'malloc_per_append':statistics.median(x['malloc_calls']for x in z)/reps,'realloc_per_append':statistics.median(x['realloc_calls']for x in z)/reps}for v,z in vals.items()}
   row={'items':n,'reps':reps,'samples':vals,'medians':med,'bulk_speedup':med['stock']['s_per_append']/med['bulk']['s_per_append'],'bulk_gib_s':2*n/med['bulk']['s_per_append']/1024**3}
   if'floor'in med:row['bulk_vs_floor']=med['bulk']['s_per_append']/med['floor']['s_per_append']
   rows[f'{n}:{mode}']=row;print(n,mode,row['bulk_speedup'],flush=True)
if a.out:a.out.write_text(json.dumps(rows,indent=2)+'\n')
