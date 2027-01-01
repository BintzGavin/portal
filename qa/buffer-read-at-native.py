import argparse,hashlib,json,pathlib,random,re,sqlite3,subprocess,tempfile,wave
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',default='gcc');p.add_argument('--baseline',type=pathlib.Path);a=p.parse_args();P=a.portal.resolve();B=a.baseline.resolve()if a.baseline else None
lib=P.parent.parent/'lib'
NEW='fn append_range(b:buffer,r:reader,off:i64,n:i64)->result<i64>{return buffer_read_at(b,r,off,n);}'
OLD='fn append_range(b:buffer,r:reader,off:i64,n:i64)->result<i64>{let s:str=read_at(r,off,n)?;buffer_append(b,s);return ok<i64>(len(s));}'
HEADS={
 'wave':r'''let h:str=value(read_at(r,0,44));if len(h)!=44||!eq(slice(h,0,4),"RIFF")||!eq(slice(h,8,12),"WAVE")||!eq(slice(h,36,40),"data"){return 2;}let unit:i64=value(read_u16_le(h,32));let origin:i64=44;''',
 'sqlite':r'''let h:str=value(read_at(r,0,100));if len(h)!=100||!eq(slice(h,0,15),"SQLite format 3"){return 2;}let unit:i64=value(read_u16_be(h,16));let origin:i64=0;''',
 'sparse':'let unit:i64=1;let origin:i64=0;'}
BODY='''let b:buffer=buffer_new();var i:i64=2;while i+1<argc(){arena{let pos:i64=value(parse_i64(arg(i)));let n:i64=value(parse_i64(arg(i+1)));let got:result<i64>=append_range(b,r,origin+pos*unit,n*unit);if !is_ok(got){return 3;}i=i+2;}}print(buffer_value(b));if !is_ok(reader_close(r)){return 4;}return 0;}'''
def src(append,head):return append+'\nfn main()->i64{let r:reader=value(open_input(arg(1)));'+head+BODY+'\n'
def run(cmd,cwd,code=0):
 r=subprocess.run(list(map(str,cmd)),cwd=cwd,capture_output=True,timeout=120);assert r.returncode==code,(cmd,r.returncode,r.stderr[-1200:]);return r
with tempfile.TemporaryDirectory(prefix='portal-buffer-read-at-')as td:
 w=pathlib.Path(td);rng=random.Random(42091);wav=w/'sound.wav';dbpath=w/'records.db';sparse=w/'sparse.bin'
 with wave.open(str(wav),'wb')as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(48000);f.writeframes(rng.randbytes(400000))
 db=sqlite3.connect(dbpath);db.execute('PRAGMA page_size=4096');db.execute('CREATE TABLE item(id INTEGER PRIMARY KEY,body BLOB)');db.executemany('INSERT INTO item(body)VALUES(?)',[(rng.randbytes(2048),)for _ in range(180)]);db.commit();db.close()
 far=5*1024**3+123
 with sparse.open('wb')as f:f.write(b'ABC');f.seek(far);f.write(rng.randbytes(1031))
 def oracle(path,base,unit,pairs):
  out=bytearray()
  with path.open('rb')as f:
   for pos,n in pairs:f.seek(base+pos*unit);out.extend(f.read(n*unit))
  return bytes(out)
 def arguments(path,pairs):return [path,*[n for pair in pairs for n in pair]]
 cases=[]
 for name,path,origin,unit,size,maxn in [('wave',wav,44,4,100000,64),('sqlite',dbpath,0,4096,dbpath.stat().st_size//4096,3)]:
  for seed,rows in [(573,512),(91321,173)]:
   r=random.Random(seed);pairs=[(r.randrange(size+2),r.randint(1,maxn))for _ in range(rows)]+[(size-1,maxn),(size+1,1)]
   cases.append((name,path,origin,unit,pairs))
 cases.append(('sparse',sparse,0,1,[(0,3),(far-4,20),(far+1027,12),(far+1032,10),(far,1024)]))
 modes=[(),('--callables',),('--edition','graph-v1')]
 for name in HEADS:
  for kind,append in [('old',OLD),('new',NEW)]:
   f=w/(name+'-'+kind+'.portal');f.write_text(src(append,HEADS[name]))
   for mi,mode in enumerate(modes):
    exe=w/(name+'-'+kind+str(mi));run([P,'compiler',*mode,'build',f,'--cc',a.cc,'-o',exe],w)
    for app,path,origin,unit,pairs in cases:
     if app==name:assert run([exe,*arguments(path,pairs)],w).stdout==oracle(path,origin,unit,pairs),(name,kind,mi)
    if kind=='old' and B:assert run([P,'compiler',*mode,'emit-c',f],w).stdout==run([B,'compiler',*mode,'emit-c',f],w).stdout
  if name!='sparse':
   app,path,origin,unit,pairs=next(x for x in cases if x[0]==name);counts={}
   for kind in ('old','new'):
    f=w/(name+'-'+kind+'.portal');c=w/'emitted.c';c.write_bytes(run([P,'compiler','emit-c',f],w).stdout);exe=w/'tracked';run([a.cc,'-std=c11','-O2','-DLT_TRACK','-I'+str(lib),c,'-o',exe,'-lm'],w);r=run([exe,*arguments(path,pairs)],w);assert r.stdout==oracle(path,origin,unit,pairs);m=re.search(rb'tracked blocks=0 readers=0 peak_blocks=(\d+) allocation_calls=(\d+)',r.stderr);assert m,r.stderr;counts[kind]=int(m[2])
   assert counts['new']<counts['old'],counts;print(name,'tracked allocation calls',counts)
  print(name,'exact old/new output oracle across three native modes',flush=True)
 tiny=w/'tiny';tiny.write_bytes(b'ABCDEFGH');mod=w/'part.portal';mod.write_text('pub fn part(b:buffer,r:reader)->result<i64>{return buffer_read_at(b,r,2,3);}')
 imp=w/'imp.portal';imp.write_text('use "part.portal" as p;fn buffer_read_at(x:i64)->i64{return x+1;}fn main()->i64{let b:buffer=buffer_new();let r:reader=value(open_input(arg(1)));let n:i64=value(p::part(b,r));if n!=3||buffer_read_at(41)!=42{return 2;}print(buffer_value(b));return 0;}')
 worker=w/'worker.portal';code='fn job(x:str)->i64{arena{let r:reader=value(open_input(x));let b:buffer=buffer_new();let n:result<i64>=buffer_read_at(b,r,0,3);if !is_ok(n){return -1;}return value(n);}}fn main()->i64{let xs:vec<str>=vec_new<str>();push(xs,arg(1));let out:vec<i64>=parallel_read_map(xs,job,1);return get(out,0)-3;}'
 for mode in modes:
  exe=w/'imp';run([P,'compiler',*mode,'build',imp,'--cc',a.cc,'-o',exe],w);assert run([exe,tiny],w).stdout==b'CDE'
  report=json.loads(run([P,'compiler',*mode,'effects',imp],w).stdout);assert {'file_read','mutable_collection'}<=set(report['effects']);part=next(f for f in report['functions']if f['name']=='part');assert set(part['direct'])=={'file_read','mutable_collection'} and {s['effect'] for s in part['sites']}=={'file_read','mutable_collection'},part
  for allowed in ('arguments,stdio,file_read','arguments,stdio,mutable_collection'):run([P,'compiler',*mode,'check',imp,'--allow-effects',allowed],w,1)
  worker.write_text(code);run([P,'compiler',*mode,'build',worker,'--cc',a.cc,'-o',exe],w);run([exe,tiny],w)
  worker.write_text(code.replace('parallel_read_map','parallel_map'));run([P,'compiler',*mode,'check',worker],w,1)
  bad=w/'bad.portal'
  for call in ('buffer_read_at(b,r,0)','buffer_read_at(b,r,"bad",1)','buffer_read_at(r,b,0,1)'):
   bad.write_text('fn main()->i64{let b:buffer=buffer_new();let r:reader=value(open_input(arg(1)));let q:result<i64>='+call+';return 0;}');run([P,'compiler',*mode,'check',bad],w,1)
 policy=w/'policy.portal';policy.write_text('fn policy(a:i64,b:i64,c:i64)->i64{let r:reader=value(open_input("unused"));let out:buffer=buffer_new();return value(buffer_read_at(out,r,a,1));}');run([P,'compiler','build-policy',policy,'--cc',a.cc,'-o',w/'deny.so'],w,1)
 row=json.loads(run([P,'api','--builtin','buffer_read_at','--format','compact'],w).stdout)['matches'][0];assert row['parameters']==['buffer','reader','i64','i64'] and row['returns']=='result<i64>' and set(row['effect_categories'])=={'file_read','mutable_collection'}
 print('imports/local shadow, explicit read worker, pure/live denial, effect controls, argument validation PASS')
