#!/usr/bin/env python3
"""Reproduce bounded native project checks with an ordinary shared-module project."""
import json, os, pathlib, subprocess, sys, tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
ENV=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
for k in ('PYTHONOPTIMIZE','PYTHONDEVMODE','PYTHONNODEBUGRANGES'):ENV.pop(k,None)

def run(args,env=ENV):return subprocess.run(list(map(str,args)),capture_output=True,env=env)
def equal(a,b):assert (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
with tempfile.TemporaryDirectory(prefix='portal-parallel-check-') as t:
    root=pathlib.Path(t);home=root/'sdk'
    assert run([sys.executable,'-B',ROOT/'kit/install.py',home]).returncode==0
    p=home/'current/bin/portal';proj=root/'project';(proj/'src').mkdir(parents=True)
    (proj/'src/shared.portal').write_text('pub fn sum(a:i64,b:i64)->i64{return a+b;}\n')
    roots=[]
    for i in range(6):
        name=f'src/root-{i}.portal';roots.append(name)
        (proj/name).write_text(f'use "shared.portal" as shared; fn main()->i64{{if shared::sum({i},2)!={i+2}{{return 1;}}return 0;}}\n')
    (proj/'portal.json').write_text(json.dumps({'name':'parallel-check-example','edition':'graph-v1','entry':roots[0],'tests':roots[1:]}))
    def check(n=None,mode=None,extra=(),env=ENV):
        return run([p]+(['fast','--roots',str(n)] if n else [])+['--project',proj,'check']+(['--diagnostics',mode] if mode else [])+list(extra),env)
    for mode in (None,'grouped','json'):
        serial=check(mode=mode);assert serial.returncode==0
        for width in (1,2,4):equal(serial,check(width,mode))
    (proj/roots[2]).write_text('fn main()->i64{return @;}\n')
    (proj/roots[4]).write_text('fn main()->i64{return "wrong";}\n')
    for mode in (None,'grouped','json'):
        a=check(mode=mode);assert a.returncode!=0;equal(a,check(4,mode))
    driver=root/'probe.py';log=root/'calls.jsonl'
    driver.write_text('''#!/usr/bin/env python3
import fcntl,json,os,subprocess,sys,time
ischeck='-fsyntax-only' in sys.argv[1:]
def record(event):
 with open(os.environ['CHECK_LOG'],'a') as f:
  fcntl.flock(f,fcntl.LOCK_EX);f.write(json.dumps({'event':event,'pid':os.getpid(),'time':time.monotonic_ns()})+'\\n');f.flush();fcntl.flock(f,fcntl.LOCK_UN)
if ischeck:record('start')
try:sys.exit(subprocess.call(['/usr/bin/gcc',*sys.argv[1:]]))
finally:
 if ischeck:record('end')
''');driver.chmod(0o700)
    result=check(4,extra=['--cc',driver],env=dict(ENV,CHECK_LOG=str(log)));assert result.returncode!=0
    active=set();starts=peak=0
    for item in sorted(map(json.loads,log.read_text().splitlines()),key=lambda x:x['time']):
        if item['event']=='start':starts+=1;active.add(item['pid']);peak=max(peak,len(active))
        else:active.remove(item['pid'])
    assert starts==4 and not active and peak<=4
    (proj/roots[3]).unlink()
    for mode in (None,'grouped','json'):equal(check(mode=mode),check(4,mode))
    for width in ('0','5'):assert run([p,'fast','--roots',width,'--project',proj,'check']).returncode!=0
    assert run([sys.executable,'-B',ROOT/'kit/install.py',home,'--verify']).returncode==0
print('parallel checks: same manifest-order diagnostics, actual four valid-root GCC invocations, missing roots and width bound passed')
