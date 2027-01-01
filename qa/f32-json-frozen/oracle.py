"""Exact independent decimal-rational nearest-even IEEE binary32 oracle."""
from decimal import Decimal
from fractions import Fraction
import re,json
NUM=re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z')
MAX=0x7f7fffff
def at(bits):
 e=(bits>>23)&255;m=bits&0x7fffff
 n=m if not e else (1<<23)+m
 shift=-149 if not e else e-150
 return Fraction(n<<shift,1)if shift>=0 else Fraction(n,1<<(-shift))
def bits(text):
 s=str(text)
 if not NUM.fullmatch(s):raise ValueError('not decimal JSON')
 d=Decimal(s);neg=d.is_signed();x=Fraction(d.copy_abs())
 if x>=at(MAX)+(at(MAX)-at(MAX-1))/2:raise ValueError('nonfinite binary32')
 lo=0;hi=MAX
 while lo<hi:
  m=(lo+hi+1)//2
  if at(m)<=x:lo=m
  else:hi=m-1
 n=lo
 if lo<MAX:
  left=x-at(lo);right=at(lo+1)-x
  if left>right or(left==right and lo%2):n=lo+1
 return n|(0x80000000 if neg else 0)
def parse(raw):return json.loads(raw,parse_float=Decimal,parse_int=Decimal)
def encoded(app,raw):
 x=parse(raw)
 if app=='scalar':return bits(x)
 if app=='batch':return [bits(v)for v in x]
 return dict(device=int(x['device']),label=x['label'],samples=[bits(v)for v in x['samples']],**({'gain':None if x['gain']is None else bits(x['gain'])}if 'gain'in x else{}))
