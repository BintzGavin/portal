from pathlib import Path
import subprocess,json,hashlib,os,select,time
p=Path(__file__).resolve().parent;f=p/'fixtures';pre=json.loads((p/'precommit.json').read_text());sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
for path,h in pre['files'].items():assert sha(p/path)==h
for n,k in (('contract.md','contract'),('freeze.py','generator'),('cases.json','cases')):assert sha(p/n)==pre[k]
cases=json.loads((p/'cases.json').read_text());rows=[]
def objects(x):return [json.loads(line) for line in x.splitlines()]
for lang in ('portal','blood'):
 for c in cases:
  d=f/c['name'];e=p/'bin'/f"{lang}-{c['task']}"
  if c['task']=='catalog':
   q=subprocess.run([e,d,'old.tsv','new.tsv'],capture_output=True,timeout=30);actual=q.stdout;expected=(d/'oracle').read_bytes()
  else:
   q=subprocess.run([e],input=(d/'input').read_bytes(),capture_output=True,timeout=30);actual=objects(q.stdout);expected=objects((d/'oracle').read_bytes())
  assert q.returncode==c['rc'] and actual==expected and not q.stderr,(lang,c['name'],q.returncode,q.stderr[:300])
  rows.append(dict(lang=lang,**c,output_bytes=len(q.stdout),output_sha256=hashlib.sha256(q.stdout).hexdigest(),stderr_sha256=hashlib.sha256(q.stderr).hexdigest(),pass_=True))
 q=subprocess.run([p/'bin'/f'{lang}-catalog'],capture_output=True);assert (q.returncode,q.stdout,q.stderr)==(1,b'',b'')
 rows.append(dict(lang=lang,task='catalog',name='wrong-invocation',rc=1,output_bytes=0,pass_=True))
(p/'native-receipt.json').write_text(json.dumps(rows,indent=2)+'\n')
print('PASS bulk',len(rows),flush=True)
# Live stdio contract: responses while producer still connected. Send actual frozen
# frames in different chunking, including oversized recovery and final EOF frame.
frames=(f/'worker-29/input').read_bytes().splitlines(keepends=True);expected=objects((f/'worker-29/oracle').read_bytes());live=[]
for lang in ('portal','blood'):
 q=subprocess.Popen([p/'bin'/f'{lang}-worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
 buf=b'';latencies=[];observed=[]
 def response():
  global buf
  deadline=time.monotonic()+3
  while b'\n' not in buf:
   left=deadline-time.monotonic();assert left>0,(lang,len(observed),'timeout without EOF')
   r,_,_=select.select([q.stdout],[],[],left)
   assert r,(lang,len(observed),'no response before EOF')
   block=os.read(q.stdout.fileno(),4096);assert block,(lang,len(observed),'early EOF')
   buf+=block
  line,buf=buf.split(b'\n',1);return json.loads(line)
 try:
  for i,(frame,want) in enumerate(zip(frames,expected)):
   if not frame.endswith(b'\n'):
    q.stdin.write(frame);q.stdin.close();t=time.monotonic_ns();got=response()
   else:
    # Fragment the first request and the overlong frame, without changing bytes.
    if i in (0,19):
     split=len(frame)//2;q.stdin.write(frame[:split]);time.sleep(.02)
     # Incomplete line cannot produce a response yet.
     assert not select.select([q.stdout],[],[],0)[0],(lang,i,'premature response')
     t=time.monotonic_ns();q.stdin.write(frame[split:])
    else:t=time.monotonic_ns();q.stdin.write(frame)
    got=response()
    assert q.poll() is None,(lang,i,'process exited before EOF')
   latencies.append((time.monotonic_ns()-t)/1e6);observed.append(got);assert got==want,(lang,i,got,want)
  if not q.stdin.closed:q.stdin.close()
  q.wait(timeout=5);extra=q.stdout.read();err=q.stderr.read();assert q.returncode==0 and not buf and not extra and not err,(lang,q.returncode,buf,extra,err)
 finally:
  if q.poll() is None:q.kill();q.wait()
 live.append(dict(lang=lang,frames=len(observed),before_eof=len(frames)-1,latency_ms=latencies,pass_=True));print('PASS live',lang,len(observed),flush=True)
(p/'interactive-receipt.json').write_text(json.dumps(live,indent=2)+'\n')
