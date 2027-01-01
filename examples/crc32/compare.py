"""Equivalent bounded-memory bitwise checksum applications and an independent oracle."""
import json,os,pathlib,random,shutil,statistics,subprocess,sys,tempfile,time,zlib
HERE=pathlib.Path(__file__).resolve().parent
def run(args,**kwargs):
 return subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kwargs)
def measure(args,**kwargs):
 t=time.perf_counter();r=run(args,**kwargs);return r,(time.perf_counter()-t)*1000
RSS_WRAPPER=r"""
#define _GNU_SOURCE
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
int main(int argc,char **argv){
 if(argc!=3)return 125;
 pid_t pid=fork();if(pid<0)return 125;
 if(pid==0){execv(argv[1],argv+1);_exit(127);}
 int status;struct rusage usage;
 if(wait4(pid,&status,0,&usage)<0)return 125;
 if(!WIFEXITED(status)||WEXITSTATUS(status))return 126;
 fprintf(stderr,"%ld\n",usage.ru_maxrss);return 0;
}
"""
def rss_run(wrapper,bin,path,want):
 # A new small native wrapper forks the measured child. Python's large
 # fixture-generation image would otherwise contaminate inherited RSS.
 r=run([wrapper,bin,path]);assert r.returncode==0 and r.stdout==want,r
 return int(r.stderr)
def main():
 if len(sys.argv)!=4:raise SystemExit('usage: compare.py PORTAL BLOOD CLANG')
 portal,blood,clang=[str(pathlib.Path(x).resolve(strict=True))for x in sys.argv[1:]]
 env=dict(os.environ,BLOOD_CC=clang)
 with tempfile.TemporaryDirectory(prefix='crc-app-')as tmp:
  w=pathlib.Path(tmp);rng=random.Random(20270101)
  wrapper=w/'rss';c=w/'rss.c';c.write_text(RSS_WRAPPER)
  r=run([clang,'-O2',c,'-o',wrapper]);assert r.returncode==0,r.stderr
  # Freeze diverse stable regular file fixtures before timing either executable.
  cases=[]
  for label,data in [('empty',b''),('check',b'123456789'),('all-bytes',bytes(range(256))),('zero-pattern',bytes(65537)),*[(str(n),rng.randbytes(n))for n in (1,31,65535,65536,65537,1048576,8388608,33554432)]]:
   path=w/label;path.write_bytes(data);cases.append((path,len(data),str(zlib.crc32(data)).encode()+b'\n'))
  cold=[[],[]];warm=[[],[]];exe=[None,None]
  for j in range(3):
   for i in ([0,1]if j%2==0 else[1,0]):
    out=w/f'program-{i}-{j}';db=w/f'blood-db-{j}';cwd=HERE if i==0 else HERE/'blood'
    args=[portal,'compiler','build',HERE/'main.portal','--cc',clang,'--opt','O2','-o',out]if i==0 else[blood,'--db',db,'build','--offline','--release','--opt','2','-o',out]
    for store in (cold,warm):
     r,ms=measure(args,cwd=cwd,env=env);assert r.returncode==0,(r.stderr,r.stdout)
     store[i].append(round(ms,3))
    exe[i]=out
  strip=shutil.which('strip');assert strip
  for bin in exe:
   r=run([strip,bin]);assert r.returncode==0,r.stderr
  for bin in exe:
   for file,_,want in cases:
    r=run([bin,file]);assert r.returncode==0 and r.stdout==want,(file,r)
   for args in ([],[w/'missing'],[w],[w/'empty',w/'check']):
    r=run([bin,*args]);assert r.returncode!=0 and not r.stdout,(args,r)
  # Stable symlinks to regular files are rejected by both readers.
  link=w/'link';link.symlink_to(w/'check')
  for bin in exe:
   r=run([bin,link]);assert r.returncode!=0 and not r.stdout,r
  # All runs include process startup and I/O (warm OS file cache, no eviction).
  runtime=[]
  for path,size,want in cases:
   if size not in (65536,1048576,8388608,33554432):continue
   samples=[[],[]]
   for k in range(5):
    for i in ([0,1]if k%2==0 else[1,0]):
     r,ms=measure([exe[i],path]);assert r.returncode==0 and r.stdout==want,(path,r);samples[i].append(round(ms,3))
   memory=[]
   for bin in exe:
    memory.append(rss_run(wrapper,bin,path,want))
   runtime.append(dict(bytes=size,medianMs=[statistics.median(x)for x in samples],samplesMs=samples,peakRssKiB=memory))
  # Separate supported GNU graph/native-cache path (not direct Clang mode).
  app=w/'graph';app.mkdir();shutil.copyfile(HERE/'main.portal',app/'main.portal')
  (app/'portal.json').write_text(json.dumps(dict(name='crc',edition='graph-v1',entry='main.portal',tests=[])))
  helper=w/'cached';r=run([portal,'native-cache','--out',helper]);assert r.returncode==0,r.stderr
  graph=[]
  for _ in range(8):
   r,ms=measure([helper,portal,app])
   assert r.returncode==0,r.stderr
   hit=b'native receipt'in r.stdout
   assert hit==bool(graph),(r.stdout,r.stderr)
   check=run([app/'.portal/bin/crc',cases[1][0]])
   assert check.returncode==0 and check.stdout==cases[1][2]
   graph.append(dict(ms=round(ms,3),hit=hit))
  result=dict(order=['Portal','Blood'],positivePerLanguage=len(cases),negativePerLanguage=5,
   strippedBytes=[x.stat().st_size for x in exe],freshBuildMs=cold,repeatBuildMs=warm,
   medianFreshBuildMs=[statistics.median(x)for x in cold],medianRepeatBuildMs=[statistics.median(x)for x in warm],
   nativeDependencies=[run(['ldd',x]).stdout.decode()for x in exe],runtime=runtime,portalGnuGraphNativeCache=graph,portalGnuGraphMedianHitMs=statistics.median(v['ms']for v in graph[1:]))
  print(json.dumps(result,indent=2))
if __name__=='__main__':main()
