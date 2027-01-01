"""Exercise native process supervision and the closed-stream wait path.

Uses only disposable child processes, no network, no shell expansion. Optional
baseline bundle compares the original compiler against the same real workloads.
"""
import argparse,hashlib,json,pathlib,random,statistics,subprocess,tempfile,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/'kit/compiler/bundle/bin/portal'
CHILD=r'''
#define _POSIX_C_SOURCE 200809L
#include <unistd.h>
#include <signal.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
int main(int argc,char **argv){
 if(argc<2)return 99;
 if(!strcmp(argv[1],"exit"))return 7;
 if(!strcmp(argv[1],"signal")){raise(SIGTERM);return 99;}
 if(!strcmp(argv[1],"stdout")||!strcmp(argv[1],"stderr")){
  int fd=!strcmp(argv[1],"stdout")?1:2;char b[2048];memset(b,'x',sizeof b);write(fd,b,sizeof b);return 0;
 }
 if(!strcmp(argv[1],"closed")){
  close(1);close(2);struct timespec t={0,1000L*1000L*atol(argv[2])};nanosleep(&t,0);return 0;
 }
 if(!strcmp(argv[1],"literal")){write(1,argv[2],strlen(argv[2]));return 0;}
 if(!strcmp(argv[1],"echo")){
  char b[4096];ssize_t n;
  while((n=read(0,b,sizeof b))>0){ssize_t off=0;while(off<n){ssize_t k=write(1,b+off,n-off);if(k<0)return 3;off+=k;}}
  return n<0?2:0;
 }
 if(!strcmp(argv[1],"both")){
  const unsigned char a[]={0,1,2,255},b[]={9,0,8};write(1,a,sizeof a);write(2,b,sizeof b);return 0;
 }
 return 0;
}
'''
PROGRAM=r'''
fn main()->i64{
 let args:vec_str=vec_str();
 for i in range(3,argc()){push_str(args,arg(i));}
 let cap:i64=value(parse_i64(arg(2)));
 let r:result<ProcessResult>=CALL;
 if !is_ok(r){print("error\n");return 0;}
 let p:ProcessResult=value(r);
 print_i64(p.exit_code);print(" ");print_i64(p.signal);print(" ");
 if p.timed_out {print("1 ");}else{print("0 ");}
 if p.output_limited {print("1 ");}else{print("0 ");}
 print_i64(len(p.stdout));print(" ");print_i64(len(p.stderr));print("\n");
 print(p.stdout);print(p.stderr);return 0;
}
'''
def run(args,timeout=60):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout)
 assert r.returncode==0,(args,r.returncode,r.stderr)
 return r.stdout
def build(compiler,src,exe,cc):
 run([compiler,'compiler','build',src,'--cc',cc,'--opt','O2','-o',exe])
def decode(raw):
 if raw==b'error\n':return None
 h,p=raw.split(b'\n',1);code,sig,timed,limited,n,m=map(int,h.split())
 assert len(p)==n+m
 return (code,sig,timed,limited,p[:n],p[n:])
def behaviors(exe,child,io):
 def c(mode,*args,cap=64,program=child):
  return decode(run([exe,program,cap,mode,*args],timeout=3))
 assert c('exit')==(7,0,0,0,b'',b'')
 assert c('signal')==(-1,15,0,0,b'',b'')
 assert c('literal','a b;$(echo no)')==(0,0,0,0,b'a b;$(echo no)',b'')
 assert c('both')==(0,0,0,0,b'\0\1\2\xff',b'\t\0\x08')
 assert c('literal','a'*64)==(0,0,0,0,b'a'*64,b'')
 for mode in ('stdout','stderr'):
  x=c(mode);assert x[2:4]==(0,1) and x[4:]==((b'x'*64,b'')if mode=='stdout'else(b'',b'x'*64)),x
 assert c('none',program=child.with_name('missing')) is None
 assert c('none',program='relative') is None
 assert c('none',cap=0) is None
 assert c('closed','8')==(0,0,0,0,b'',b'')
 x=c('closed','250');assert x[:4]==(-1,9,1,0) and x[4:]==(b'',b''),x
 if io:assert c('echo')==(0,0,0,0,b'\0\1\2\xff',b'')
 else:assert c('echo')==(0,0,0,0,b'',b'')
 # Repeated short exits expose waitpid-after-EOF races, without assuming timings.
 for i in range(40):assert c('none')==(0,0,0,0,b'',b'')
 return 53
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--cc',default='gcc');ap.add_argument('--portal',type=pathlib.Path,default=P);ap.add_argument('--baseline',type=pathlib.Path);a=ap.parse_args()
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);child=d/'child';src=d/'child.c';src.write_text(CHILD);run([a.cc,'-O2',src,'-o',child])
  for io in (False,True):
   call='process_run(arg(1),args,100,cap)'
   # Use bytes constructed by the ordinary language rather than assumptions about escaped text.
   if io:
    inp=d/'input';inp.write_bytes(bytes([0,1,2,255]));call='process_communicate(arg(1),args,value(try_read_file("'+str(inp)+'")),100,cap)'
   src=d/'app.portal';src.write_text(PROGRAM.replace('CALL',call));exe=d/'app';build(a.portal,src,exe,a.cc)
   print('communicate'if io else 'run',behaviors(exe,child,io),'native outcomes passed',flush=True)
   # Simulate compile-time absence of pidfd_open without changing the SDK or
   # relying on an artificial kernel error. The verified fallback code is used.
   c=d/'fallback.c'
   c.write_bytes(run([a.portal,'compiler','emit-c',src]))
   raw=c.read_text();assert raw.count('#ifdef SYS_pidfd_open')==1
   c.write_text(raw.replace('#ifdef SYS_pidfd_open','#if 0',1))
   fallback=d/'fallback';run([a.cc,'-O2','-I',a.portal.resolve().parents[1]/ 'lib',c,'-lm','-o',fallback])
   print('fallback','communicate'if io else 'run',behaviors(fallback,child,io),'native outcomes passed',flush=True)
   if io:
    payload=random.Random(39611).randbytes(131072);inp.write_bytes(payload)
    for native in (exe,fallback):
     assert decode(run([native,child,len(payload),'echo'],timeout=3))==(0,0,0,0,payload,b'')
    print('128 KiB binary input/output exact, native and fallback',flush=True)
  if a.baseline:
   rng=random.Random(80179);files=[]
   for i in range(150):
    f=d/('asset %04d.dat'%i);f.write_bytes(rng.randbytes((i*1777)%32768));files.append(f)
   bins={}
   for label,compiler in [('baseline',a.baseline),('candidate',a.portal)]:
    exe=d/label;build(compiler,ROOT/'examples/manifest-checksums/main.portal',exe,a.cc);bins[label]=exe
   for n in (10,60,150):
    expected=b''.join((hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f)+'\n').encode()for f in files[:n])
    results={k:[]for k in bins}
    for i in range(7):
     for label in (list(bins)if i%2==0 else list(reversed(bins))):
      t=time.monotonic_ns();out=run([bins[label],*files[:n]],timeout=60);results[label].append((time.monotonic_ns()-t)/1e6);assert out==expected
    print(json.dumps(dict(files=n,medians_ms={k:statistics.median(v)for k,v in results.items()},samples_ms=results)),flush=True)
if __name__=='__main__':main()
