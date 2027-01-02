from pathlib import Path
import random,json,re,hashlib
p=Path(__file__).resolve().parent;d=p/'fixtures';d.mkdir(exist_ok=True);r=random.Random(827319);cases=[]
def write(path,b):
 x=d/path;x.parent.mkdir(parents=True,exist_ok=True);x.write_bytes(b if isinstance(b,bytes) else b.encode())
def catalog_bytes(rows,end=True):return ('\n'.join('\t'.join(map(str,x)) for x in rows)+('\n' if end and rows else '')).encode()
def expected(a,b):
 out=[];count=dict(added=0,removed=0,changed=0,unchanged=0)
 for k in sorted(a.keys()|b.keys()):
  x=a.get(k);y=b.get(k);status='added' if x is None else 'removed' if y is None else 'changed' if x!=y else 'unchanged';count[status]+=1
  if status!='unchanged':out.append('\t'.join([k,status,*(map(str,x) if x else ('','')),*(map(str,y) if y else ('',''))])+'\n')
 return ''.join(out)+'summary\t'+'\t'.join(str(count[k]) for k in ('added','removed','changed','unchanged'))+'\n'
for n in (27,13079):
 a={f'item-{i:05d}':(r.choice(['Blue cord','Café','山道','Brass washer','Möbel','water bottle']),r.randrange(0,100000)) for i in range(n)}
 b=a.copy()
 for i in range(n):
  k=f'item-{i:05d}'
  if i%11==0:del b[k]
  elif i%7==0:b[k]=(a[k][0]+' v2',a[k][1]+13)
  elif i%13==0:b[k]=(a[k][0],a[k][1]+1)
 for i in range(n//9+1):b[f'new-{i:05d}']=(r.choice(['New part','新しい','résumé']),r.randrange(1000))
 aa=[(k,*v) for k,v in a.items()];bb=[(k,*v) for k,v in b.items()];r.shuffle(aa);r.shuffle(bb)
 name=f'catalog-{n}';write(name+'/old.tsv',catalog_bytes(aa));write(name+'/new.tsv',catalog_bytes(bb,False));write(name+'/oracle',expected(a,b))
 cases.append(dict(task='catalog',name=name,rc=0))
neg={
 'catalog-duplicate':(b'a\tOne\t12\na\tTwo\t13\n',b'',2),
 'catalog-bad-price':(b'a\tOne\t-1\n',b'',2),
 'catalog-bad-label':(b'a\t\xff\t1\n',b'',2),
 'catalog-extra-column':(b'a\tOne\t1\tx\n',b'',2),
 'catalog-blank':(b'a\tOne\t1\n\n',b'',2),
 'catalog-bad-key':(b'a b\tOne\t1\n',b'',2),
 'catalog-leading-zero':(b'a\tOne\t0001\n',b'a\tOne\t1\n',0),
 'catalog-empty':(b'',b'',0),
 'catalog-oversize':(b'x'*(4*1024*1024+1),b'',3),
}
for n,(a,b,rc) in neg.items():
 write(n+'/old.tsv',a);write(n+'/new.tsv',b);write(n+'/oracle','summary\t0\t0\t0\t'+('1' if n=='catalog-leading-zero' else '0')+'\n' if rc==0 else b'');cases.append(dict(task='catalog',name=n,rc=rc))
write('catalog-missing/new.tsv',b'');write('catalog-missing/oracle',b'');cases.append(dict(task='catalog',name='catalog-missing',rc=3))
class Invalid(Exception):pass
def unique(pairs):
 o={}
 for k,v in pairs:
  if k in o:raise Invalid()
  o[k]=v
 return o
def oracle(line,state):
 def reply(status,rev=0,value=''):return dict(status=status,revision=rev,value=value)
 if len(line)>1024:return reply('too_large')
 try:
  x=json.loads(line.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(Invalid()))
  if type(x)!=dict or set(x)!=set(('op','key','rev','value')):raise Invalid()
  op,k,rev,val=(x[q] for q in ('op','key','rev','value'))
  if type(op)!=str or type(k)!=str or type(rev)!=int or type(val)!=str or not 0<=rev<=9223372036854775807 or not re.fullmatch('[A-Za-z0-9_.-]{1,32}',k) or len(val.encode('utf8'))>256:raise Invalid()
  if op not in ('get','put','delete') or (op=='get' and (rev!=0 or val!='')) or (op=='delete' and val!=''):raise Invalid()
 except (ValueError,TypeError,UnicodeError,Invalid):return reply('invalid')
 current,live,stored=state.get(k,(0,False,''))
 if op=='get':return reply('ok' if live else 'missing',current,stored if live else '')
 if rev!=current:return reply('stale',current)
 if op=='delete' and not live:return reply('missing',current)
 current+=1;live=op=='put';stored=val if live else '';state[k]=(current,live,stored)
 return reply('ok',current,stored)
def frame(op,key,rev,value=''):
 obj=dict(op=op,key=key,rev=rev,value=value);items=list(obj.items());r.shuffle(items)
 return (json.dumps(dict(items),ensure_ascii=r.choice([True,False]),separators=(',',':'))+'\n').encode()
base=[
 frame('get','alpha',0),frame('put','alpha',0,'Café\n山'),frame('put','alpha',0,'stale'),frame('get','alpha',0),
 frame('delete','alpha',1),frame('get','alpha',0),frame('put','alpha',0,'stale'),frame('put','alpha',2,''),
 b'{"op":"get","key":"alpha","rev":0,"value":"","extra":1}\n',
 b'{"op":"get","key":"alpha","rev":0,"rev":0,"value":""}\n',
 b'{"op":"get","key":"alpha","rev":true,"value":""}\n',b'{"op":"get","key":"alpha","rev":0}\n',
 b'{"op":"put","key":"alpha","rev":3,"value":"\\ud800"}\n',b'{"op":"get","key":"a","rev":NaN,"value":""}\n',
 b'{"op":"get","key":"a","rev":9223372036854775808,"value":""}\n',
 b'{"op":"get","key":"a","rev":0.0,"value":""}\n',b'not-json\n',b'\n',b'\xff\n',b'x'*1025+b'\n',
 frame('get','alpha',0),frame('put','bad key',0,'x'),frame('put','long',0,'é'*129),frame('delete','alpha',3),frame('delete','alpha',4)
]
for n in (29,12007):
 state={};frames=[];responses=[]
 for line in base:frames.append(line);responses.append(oracle(line,state))
 while len(frames)<n:
  k=f'key-{r.randrange(337)}';old=state.get(k,(0,False,''))[0];op=r.choice(['get','put','delete','put'])
  rev=0 if op=='get' else old if r.random()<.8 else old+1
  val=r.choice(['status:ready','réunion','山','quote"slash\\newline\n','']) if op=='put' else ''
  if len(frames)%211==0:line=b'{"op":"put","key":"x","rev":0,"value":"'+b'z'*1050+b'"}\n'
  elif len(frames)%173==0:line=b'{"op":"get","key":"x","rev":0,"value":"","value":"repeated"}\n'
  else:line=frame(op,k,rev,val)
  if len(frames)==n-1:line=line.rstrip(b'\n')
  frames.append(line);responses.append(oracle(line,state))
 name=f'worker-{n}';write(name+'/input',b''.join(frames));write(name+'/oracle',''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n' for x in responses));cases.append(dict(task='worker',name=name,rc=0,frames=n))
write('worker-empty/input',b'');write('worker-empty/oracle',b'');cases.append(dict(task='worker',name='worker-empty',rc=0,frames=0))
(p/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
(p/'precommit.json').write_text(json.dumps(dict(files={str(x.relative_to(p)):sha(x) for x in sorted(d.rglob('*')) if x.is_file()},contract=sha(p/'contract.md'),generator=sha(p/'freeze.py'),cases=sha(p/'cases.json')),sort_keys=True,indent=2)+'\n')
