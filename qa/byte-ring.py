#!/usr/bin/env python3
"""Exercise the native byte ring against an independent Python bytearray oracle."""
import argparse, pathlib, random, subprocess, tempfile
p=argparse.ArgumentParser();p.add_argument('--portal',type=pathlib.Path,required=True);p.add_argument('--cc',default='gcc');p.add_argument('--seed',type=int,default=680217);a=p.parse_args()
portal=a.portal.resolve();here=pathlib.Path(__file__).resolve().parent;rng=random.Random(a.seed)
def call(args, **kw):
    r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120,**kw)
    assert r.returncode==0,(args,r.returncode,r.stdout[-300:],r.stderr[-500:]);return r
with tempfile.TemporaryDirectory(prefix='portal-byte-ring-') as td:
    work=pathlib.Path(td);owned=work/'ownership';exe=work/'differential'
    for name,x in [('ownership',owned),('differential',exe)]:
        call([portal,'compiler','build',here/f'byte-ring-{name}.portal','--cc',a.cc,'-o',x])
    assert call([owned]).stdout==b'ring ownership ok\n'
    checks=0
    for cap in (1,3,17,256,4097):
        q=bytearray();commands=[];expected=[]
        for _ in range(1000):
            op=rng.choice('AAAPPTDBF')
            if op=='A':
                b=rng.randbytes(rng.randrange(0,min(cap+3,200)));commands.append('A\t'+b.hex())
                if len(b)>cap-len(q):v='err'
                else:q.extend(b);v=str(len(b))
            elif op in 'PTD':
                n=rng.randrange(-2,len(q)+3);commands.append(f'{op}\t{n}')
                if 0<=n<=len(q):
                    v=str(n) if op=='D' else bytes(q[:n]).hex()
                    if op!='P':del q[:n]
                else:v='err'
            elif op=='B':
                n=rng.randrange(-2,len(q)+3);commands.append(f'B\t{n}');v=str(q[n]) if 0<=n<len(q) else 'err'
            else:
                b=rng.randrange(-2,258);start=rng.randrange(-2,len(q)+3);commands.append(f'F\t{b}\t{start}')
                if 0<=b<=255 and 0<=start<=len(q):
                    i=q.find(bytes([b]),start);v=str(len(q) if i<0 else i)
                else:v='err'
            expected.append(f'{v}\t{len(q)}\t{cap-len(q)}\t{q.hex()}')
        (work/'input').write_bytes(('\n'.join(commands)+'\n').encode())
        actual=call([exe,cap,work]);assert actual.stderr==b''
        assert actual.stdout==('\n'.join(expected)+'\n').encode(),f'oracle mismatch, capacity {cap}'
        checks+=len(commands)
    print(f'PASS ownership and {checks} native byte-ring operations via {a.cc}')
