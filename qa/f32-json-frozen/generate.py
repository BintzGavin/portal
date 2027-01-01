from pathlib import Path
import json,hashlib,random
from fractions import Fraction
from decimal import Decimal,localcontext
from oracle import bits,at,encoded
P=Path('.');cases=[];rng=random.Random(4517)
def exact(q):
 with localcontext()as c:c.prec=400;return str(Decimal(q.numerator)/Decimal(q.denominator))
def put(name,app,raw,valid=True):
 f=P/(name+'.json');f.write_bytes(raw)
 if valid:
  e=encoded(app,raw)
  if app=='batch':e=[bits('-0'),bits('1.25')]+e
 else:e=None
 cases.append(dict(file=f.name,app=app,valid=valid,expected=e))
mid=Fraction(1,1)+Fraction(1,1<<24);tiny=Fraction(1,1<<150);maxfinite=at(0x7f7fffff);overflow=maxfinite+(maxfinite-at(0x7f7ffffe))/2
tokens=['0','-0','-0.0','1','-1.25','0.1','-0.1','1e-100','-1e-100','16777217','16777219',exact(mid),exact(mid+Fraction(1,10**40)),exact(mid-Fraction(1,10**40)),exact(-mid-Fraction(1,10**40)),exact(tiny),exact(tiny+Fraction(1,10**200)),exact(-tiny-Fraction(1,10**200)),exact(at(1)),exact(at(0x007fffff)),exact(at(0x00800000)),exact(maxfinite),exact(overflow-Fraction(1,1)), '3.40282347e38']
for n in range(24):tokens.append(exact(at(rng.randrange(0x7f7fffff))) if n%2==0 else exact(-at(rng.randrange(0x7f7fffff))))
for i,s in enumerate(tokens):put('scalar-'+str(i),'scalar',s.encode())
for i,s in enumerate([exact(overflow),exact(-overflow),'3.5e38','1e1000','-1e1000','NaN','Infinity','-Infinity','01','1.','+1','0x1','1e','"0.1"','null','true','[1]','1 2','1\xff']):put('invalid-'+str(i),'scalar',s.encode('latin1'),False)
def profile(seq,samples,gain=None,missing=False):
 fields=['"device":'+str(seq),'"samples":['+','.join(samples)+']','"label":"calibration 雪"']
 if not missing:fields.append('"gain":'+('null'if gain is None else gain))
 return ('{'+','.join(fields)+'}').encode()
put('profile-missing','profile',profile(2**64-1,tokens[:12],missing=True));put('profile-null','profile',profile(2**53+1,tokens[12:24]));put('profile-present','profile',profile(7,tokens[24:],'-0'))
many=[tokens[i%len(tokens)]for i in range(5000)]
put('profile-large','profile',profile(8,many,'0.1'));put('profile-bad-late','profile',profile(8,many+['1e1000'],'0.1'),False);put('profile-bad-gain','profile',profile(8,['1'],'1e1000'),False);put('profile-duplicate','profile',profile(8,['1'],'0.1')[:-1]+b',"gain":0}',False)
put('batch-good','batch',('['+','.join(tokens)+']').encode());put('batch-empty','batch',b'[]');put('batch-bad-late','batch',('['+','.join(tokens[:20]+['1e1000'])+']').encode(),False)
(P/'oracles.json').write_text(json.dumps(cases,separators=(',',':'))+'\n')
m=[dict(path=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest())for f in sorted(P.iterdir())if f.is_file()and f.name!='manifest.json'];(P/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
print('cases',len(cases),'scalar midpoint results',hex(bits(tokens[11])),hex(bits(tokens[12])),hex(bits(tokens[13])))
import struct
s=tokens[12];naive=struct.unpack('>I',struct.pack('>f',float(s)))[0]
assert naive!=bits(s);print('exact',hex(bits(s)),'via binary64',hex(naive))
