#!/usr/bin/env python3
"""Independently verify pinned patterns against a bounded dynamic program."""
import argparse, pathlib,random,struct,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--seed',type=int,default=690121);a=p.parse_args()
portal=a.portal.resolve();here=pathlib.Path(__file__).resolve().parent;rng=random.Random(a.seed)
def ok(args,**kw):
 q=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kw);assert q.returncode==0,(args,q.returncode,q.stdout[-300:],q.stderr[-500:]);return q.stdout
def oracle(p,s):
 if len(p)>256:return b'E'
 tokens=[];i=0
 while i<len(p):
  c=p[i];i+=1
  if c==92:
   if i==len(p) or p[i] not in (42,63,92):return b'E'
   tokens.append(('literal',p[i]));i+=1
  elif c==42:tokens.append(('star',0))
  elif c==63:tokens.append(('one',0))
  else:tokens.append(('literal',c))
 if len(s)>4096:return b'E'
 prev=[True]+[False]*len(s)
 for k,c in tokens:
  now=[False]*(len(s)+1)
  if k=='star':
   now[0]=prev[0]
   for j in range(1,len(now)):now[j]=prev[j] or now[j-1]
  else:
   for j,b in enumerate(s,1):now[j]=prev[j-1] and (k=='one' or c==b)
  prev=now
 return b'1' if prev[-1] else b'0'
with tempfile.TemporaryDirectory(prefix='portal-patterns-') as td:
 root=pathlib.Path(td);app=root/'matcher'
 ok([portal,'--edition','graph-v1','new',app]);ok([portal,'--project',app,'add-stdlib','patterns@0.1.0','--alias','pat'])
 (app/'src/main.portal').write_bytes((here/'patterns.portal').read_bytes())
 ok([portal,'--project',app,'build','--cc',a.cc])
 alphabet=[b'a',b'b',b'/',b'*',b'?',b'\\*',b'\\?',b'\\\\',b'\\x',b'\\',b'\0',b'\xff',b'\xc3\xa9']
 cases=[(b''.join(rng.choice(alphabet) for _ in range(rng.randrange(0,15))),rng.randbytes(rng.randrange(0,32))) for _ in range(1000)]
 cases.extend((b''.join(rng.choice(alphabet[:8]) for _ in range(rng.randrange(0,12))),bytes(rng.choice([0,97,98,47,42,63,92,255,195,169])for _ in range(rng.randrange(0,24))))for _ in range(1000))
 cases.extend([(b'*'*256,b'a'*4096),(b'*'+b'a'*254+b'b',b'a'*4096),(b'*'+b'a'*254+b'b',b'a'*4095+b'b'),(b'?'*257,b''),(b'*',b'x'*4097),(b'\\',b''),(b'caf??',b'caf\xc3\xa9'),(b'*\0*',b'ab\0cd'),(b'\\*',b'*'),(b'\\?',b'?')])
 framed=b''.join(struct.pack('<H',len(p))+p+struct.pack('<H',len(s))+s for p,s in cases);(root/'input').write_bytes(framed)
 expected=b''.join(oracle(p,s) for p,s in cases);actual=ok([app/'.portal/bin/matcher',root/'input',len(cases)])
 assert actual==expected,'native wildcard result mismatch'
 print(f'PASS {len(cases)} bounded patterns via {a.cc}')
