"""Reproduce the GCC matched allocation/memory-only comparator on AVX2 hosts."""
import argparse,json,pathlib,random,statistics,subprocess,sys,tempfile
p=argparse.ArgumentParser()
p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc');p.add_argument('--out',type=pathlib.Path)
a=p.parse_args();sdk=a.portal.resolve().parents[1];src=pathlib.Path(__file__).resolve().parent
rng=random.Random(94);rows={}
with tempfile.TemporaryDirectory(prefix='portal-hex-floor-') as td:
    root=pathlib.Path(td);header=root/'codec.h';exe=root/'floor'
    header.write_bytes(subprocess.check_output([sys.executable,'-B','-c','import sys;sys.path.insert(0,sys.argv[1]);import byte_codec_codegen;sys.stdout.write(byte_codec_codegen.runtime(True))',sdk/'lib']))
    subprocess.run([a.cc,'-O2','-std=gnu11','-I',str(sdk/'lib'),'-DCODEC_HEADER="'+str(header)+'"',str(src/'floor.c'),'-o',str(exe)],check=True)
    for n,reps in [(4096,20000),(1048576,128),(33554432,8),(134217728,4)]:
        values={v:[] for v in ('decode','floor')}
        for _ in range(7):
            order=list(values);rng.shuffle(order)
            for v in order:
                result=subprocess.check_output([str(exe),str(n),str(reps),v],text=True,timeout=90)
                values[v].append(float(result.split()[0]))
        med={v:statistics.median(x)/reps for v,x in values.items()}
        rows[str(n)]={'reps':reps,'times':values,'median_s_per_call':med,'decode_floor_ratio':med['decode']/med['floor'],'logical_traffic_gib_s':{v:2.5*n/med[v]/(1024**3) for v in values}}
print(json.dumps(rows,indent=2))
if a.out:a.out.write_text(json.dumps(rows,indent=2)+'\n')
