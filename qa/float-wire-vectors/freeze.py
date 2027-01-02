#!/usr/bin/env python3
"""Generate public synthetic finite IEEE bit fixtures, no external input."""
from pathlib import Path
import argparse,hashlib,json,random,shutil
p=argparse.ArgumentParser();p.add_argument('out',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parent;out=a.out;out.mkdir(parents=True,exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
contracts=[]
def put(name,b):
 (out/name).write_bytes(b)
 return name
def signed_bits(bits,n,seed):
 rng=random.Random(seed);mant=23 if bits==32 else 52;exp=8 if bits==32 else 11
 # Finite arbitrary mantissas/exponents with deterministic sign.
 return [(rng.randrange(2)<<(bits-1))|(rng.randrange((1<<exp)-1)<<mant)|rng.getrandbits(mant) for _ in range(n)]
def emit(workload,bits,source_order,output_order,magic_in,magic_out):
 width=bits//8;mant=23 if bits==32 else 52;em=8 if bits==32 else 11
 sign=1<<(bits-1);mask=((1<<em)-1)<<mant;maxfinite=mask-1
 boundaries=[0,sign,1,sign|1,(1<<mant)-1,sign|((1<<mant)-1),1<<mant,sign|(1<<mant),maxfinite,sign|maxfinite,1<<(bits-2),sign|(1<<(bits-2))]
 # Both rectangular planes and coordinate triples are generated bit fixtures,
 # not measured data or claimed workloads.
 n=96 if bits==32 else 99;large=3072 if bits==32 else 3075
 def encode(values,order,magic,count=None,marker=167):
  return magic+(len(values) if count is None else count).to_bytes(4,'big')+bytes([marker])+b''.join(v.to_bytes(width,order) for v in values)
 def case(label,values=None,raw=None,valid=False):
  raw=raw if raw is not None else encode(values,source_order,magic_in)
  name=put(f'{workload}-{label}.bin',raw);expected=encode(values,output_order,magic_out) if valid else b''
  path=put(f'{workload}-{label}.out',expected) if valid else None
  contracts.append(dict(workload=workload,case=label,input=name,expected=path,exit=0 if valid else 2,stdout_bytes=len(expected),stdout_sha256=sha(expected)))
 for label,values in [('empty',[]),('boundaries',boundaries),('small',signed_bits(bits,n,155+bits)),('large',signed_bits(bits,large,355+bits))]:case(label,values,valid=True)
 v=signed_bits(bits,n,255+bits)
 for label,b in [('posinf-tail',mask),('neginf-tail',sign|mask),('qnan-tail',mask|(1<<(mant-1))),('snan-tail',mask|1)]:
  case(label,v[:-1]+[b])
 raw=encode(v,source_order,magic_in)
 case('truncated',raw=raw[:-1]);case('extra',raw=raw+b'\0');case('bad-count',raw=encode(v,source_order,magic_in,count=len(v)+1))
 case('short-header',raw=raw[:8]);case('wrong-magic',raw=b'BAD!'+raw[4:]);case('bad-marker',raw=encode(v,source_order,magic_in,marker=0))
emit('plane32',32,'little','big',b'FL32',b'FB32')
emit('points64',64,'big','little',b'FB64',b'FL64')
for f in ['freeze.py','plane32.portal','points64.portal','controls.portal','guards.c']:shutil.copyfile(root/f,out/f)
files=[dict(path=f.name,bytes=f.stat().st_size,sha256=sha(f.read_bytes())) for f in sorted(out.iterdir())]
(out/'frozen.json').write_text(json.dumps(dict(schema='portal.synthetic-finite-wire/1',contracts=contracts,files=files),indent=2)+'\n')
