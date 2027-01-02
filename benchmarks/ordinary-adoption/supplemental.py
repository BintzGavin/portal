from pathlib import Path
import json,subprocess,hashlib
p=Path(__file__).resolve().parent
def req(op,key,rev,value=''):return (json.dumps(dict(op=op,key=key,rev=rev,value=value),ensure_ascii=False,separators=(',',':'))+'\n').encode()
def response(status,rev=0,value=''):return dict(status=status,revision=rev,value=value)
def pad(frame,n):return frame[:-1]+b' '*(n-len(frame))+b'\n'
frames=[
 b'{"op":"put","key":"bad","rev":0,"value":"\xff"}\n',
 req('get','bad',0),
 b'{"op":"put","key":"emoji","rev":0,"value":"\\ud83d\\ude80"}\n',
 req('get','emoji',0),
 req('put','emoji',1,'�'),
 req('get','emoji',0),
 b'{"\\u006f\\u0070":"get","key":"emoji","rev":0,"value":""}\n',
 b'{"op":"get","\\u006f\\u0070":"get","key":"emoji","rev":0,"value":""}\n',
 pad(req('get','emoji',0),1024),pad(req('get','emoji',0),1025),
 req('put','bounded',0,'é'*128),req('put','bounded',1,'é'*128+'x'),req('get','bounded',0),
 b'x'*1025,
]
expected=[
 response('invalid'),response('missing'),response('ok',1,'🚀'),response('ok',1,'🚀'),
 response('ok',2,'�'),response('ok',2,'�'),response('ok',2,'�'),response('invalid'),
 response('ok',2,'�'),response('too_large'),response('ok',1,'é'*128),response('invalid'),
 response('ok',1,'é'*128),response('too_large'),
]
# This is a separately frozen risk-focused supplemental contract; do not alter
# any original input/oracle. Execute only after writing and hashing this.
d=p/'supplemental';d.mkdir(exist_ok=True)
(d/'worker-input').write_bytes(b''.join(frames))
(d/'worker-oracle').write_text(''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n' for x in expected))
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
(p/'supplemental-precommit.json').write_text(json.dumps(dict(original=sha(p/'precommit.json'),input=sha(d/'worker-input'),oracle=sha(d/'worker-oracle'),source=sha(Path(__file__))),indent=2)+'\n')
rows=[]
for lang in ('portal','blood'):
 q=subprocess.run([p/'bin'/f'{lang}-worker'],input=(d/'worker-input').read_bytes(),capture_output=True,timeout=30)
 actual=[json.loads(x) for x in q.stdout.splitlines()];diff=[dict(index=i,actual=a,expected=e) for i,(a,e) in enumerate(zip(actual,expected)) if a!=e]
 rows.append(dict(lang=lang,status=q.returncode,frames=len(actual),expected=len(expected),mismatches=diff,stderr=q.stderr.decode(),output_sha256=hashlib.sha256(q.stdout).hexdigest()))
 print(lang,q.returncode,len(actual),diff,flush=True)
(p/'supplemental-receipt.json').write_text(json.dumps(rows,indent=2)+'\n')
