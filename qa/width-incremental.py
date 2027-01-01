#!/usr/bin/env python3
"""Ordinary and graph incremental fixed-width tests with SDK-drift and rollback controls."""
import hashlib,json,os,pathlib,shutil,subprocess,sys,tempfile
P=pathlib.Path(sys.argv[1]).resolve()
sdk=P.parent.parent
count=0
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sh(cwd,args,ok=True, p=P):
 global count
 r=subprocess.run([str(p),*map(str,args)],cwd=cwd,text=True,capture_output=True)
 assert (r.returncode==0)==ok,(args,r.returncode,r.stdout,r.stderr)
 count+=1
 return r
def receipt(r):
 return next(json.loads(line) for line in r.stdout.splitlines() if line.startswith('{') and '"compiled"' in line)
def output(exe,want):
 global count
 p=subprocess.run([exe],text=True,capture_output=True)
 assert (p.returncode,p.stdout,p.stderr)==(0,want,''),(p,want)
 count+=1
def keys(r,compiled,reused):
 obj=receipt(r)
 assert set(obj['compiled'])==set(compiled) and set(obj['reused'])==set(reused),obj
 return obj
def say(s):print(s,flush=True)
with tempfile.TemporaryDirectory(prefix='portal-width-incremental-') as td:
 work=pathlib.Path(td)/'work';work.mkdir()
 graph=work/'shipping'
 sh(work,['--edition','graph-v1','new',graph])
 packet=graph/'src/packet.portal'
 packet.write_text('pub record Item{quantity:u16;lots:u64;delta:i16;} pub fn totals(a:u16,b:u16,lot:u64,delta:i16)->Item{return Item(a+b,lot,delta-1i16);}')
 entry=graph/'src/main.portal'
 entry.write_text('use "packet.portal" as packet; fn main()->i64{let item:packet::Item=packet::totals(600u16,54u16,18446744073709551615u64,-20i16); print(concat(u16_text(item.quantity),":")); print(concat(u64_text(item.lots),":")); print(i16_text(item.delta));return 0;}')
 expected='654:18446744073709551615:-21'
 desired='654:18446744073709551615:-22'
 exe=graph/'.portal/bin/shipping'
 modules={'src/packet.portal','src/main.portal'}
 sh(graph,['build']);output(exe,expected)
 sh(graph,['build','--incremental']);output(exe,expected)
 # First successful incremental build's receipt needs a fresh cache.
 shutil.rmtree(graph/'.portal/graph-incremental')
 first=keys(sh(graph,['build','--incremental','--jobs','2']),modules,[])
 assert first['jobs']==2 and first['peak_jobs']>0
 basehash=digest(exe)
 keys(sh(graph,['build','--incremental']),[],modules);assert digest(exe)==basehash
 output(exe,expected)
 prior=packet.read_text()
 packet.write_text(prior.replace('delta-1i16','delta-2i16'))
 keys(sh(graph,['build','--incremental']),['src/packet.portal'],['src/main.portal'])
 output(exe,desired);changed=digest(exe)
 keys(sh(graph,['build','--incremental']),[],modules);assert digest(exe)==changed
 packet.write_text(prior.replace('delta-1i16','delta-2u16'))
 sh(graph,['build','--incremental'],False);assert digest(exe)==changed
 output(exe,desired)
 packet.write_text(prior)
 keys(sh(graph,['build','--incremental','--jobs','2']),[],modules)
 output(exe,expected)
 # A record layout edit changes the common ABI even when caller body is unchanged.
 packet.write_text(prior.replace('delta:i16;}', 'delta:i16;marker:u8;}').replace('delta-1i16);','delta-1i16,255u8);'))
 keys(sh(graph,['build','--incremental']),modules,[])
 output(exe,expected)
 packet.write_text(prior)
 keys(sh(graph,['build','--incremental']),[],modules)
 output(exe,expected)
 say('graph: cold parallel 2, exact 2 reuse, body edit 1+1, ABI edit 2 rebuild, failure preserved, restoration reused')
 # Ordinary multi-module compiler lane (flat imports and legacy <entry> unit).
 ordinary=work/'ordinary';ordinary.mkdir()
 (ordinary/'counter.portal').write_text('fn roll(seq:u32)->u32{return wrap_add_u32(seq,9u32);} fn drift(v:i8)->i8{return v >> 1i8;}')
 src=ordinary/'main.portal'
 src.write_text('use "counter.portal"; fn main()->i64{print(concat(u32_text(roll(4294967293u32)),":"));print(i8_text(drift(-127i8)));return 0;}')
 o=ordinary/'ordinary';cache=ordinary/'cache'
 sh(ordinary,['compiler','build',src,'-o',o]);output(o,'6:-64')
 a=['compiler','build',src,'--incremental-dir',cache,'-o',o]
 legacy={'counter.portal','main.portal','<entry>'}
 keys(sh(ordinary,a),legacy,[]);output(o,'6:-64')
 b=digest(o);keys(sh(ordinary,a),[],legacy);assert digest(o)==b
 # Preserve legacy objects across compiler versions, not just within the candidate.
 if len(sys.argv)>2:
  baseline=pathlib.Path(sys.argv[2]).resolve()
  flat=work/'baseline';flat.mkdir()
  (flat/'math.portal').write_text('fn twice(x:i64)->i64{return x*2;}')
  (flat/'main.portal').write_text('use "math.portal";fn main()->i64{print_i64(twice(21));return 0;}')
  args=['compiler','build','main.portal','--incremental-dir','cache','-o','old']
  keys(sh(flat,args,p=baseline),{'math.portal','main.portal','<entry>'},[])
  args[-1]='new'
  keys(sh(flat,args),[],{'math.portal','main.portal','<entry>'})
  assert (flat/'old').read_bytes()==(flat/'new').read_bytes()
  output(flat/'new','42')
 # A width ABI declaration alone does not require helper emission.
 typeonly=ordinary/'typeonly.portal';typeonly.write_text('record Stamp{n:u64;} fn echo(x:Stamp)->Stamp{return x;} fn main()->i64{return 0;}')
 sh(ordinary,['compiler','build',typeonly,'--incremental-dir',ordinary/'typecache','-o',ordinary/'typeonly'])
 output(ordinary/'typeonly','')
 say('ordinary: multi-module signed shift and unsigned wrap match full build, type-only path qualified')
 # SDK snapshot under a disposable second copy. A trusted direct CLI does
 # not require a verified manifest, so its cache key must change when content
 # changes. Exact sessions and cached-build must continue refusing any drift.
 clone=pathlib.Path(td)/'sdk-drift';shutil.copytree(sdk,clone)
 q=clone/'bin/portal'
 header=clone/'lib/fixed_widths.h'
 original=header.read_bytes();mtime=header.stat()
 def altered_header():
  start=original.index(b'static inline uint16_t lt_width_u16_add')
  end=original.index(b'\n',start)
  row=original[start:end];new=row.replace(b'((uint64_t)a+(uint64_t)b)',b'((uint64_t)a-(uint64_t)b)')
  assert new!=row and len(new)==len(row)
  header.write_bytes(original[:start]+new+original[end:])
  os.utime(header,ns=(mtime.st_atime_ns,mtime.st_mtime_ns))
 # Seed fresh keys under the cloned SDK; same generated header, same old keys.
 keys(sh(graph,['build','--incremental'],p=q),[],modules)
 altered_header()
 if len(sys.argv)>2:
  # A header unused by a legacy program must not salt or invalidate its keys.
  keys(sh(flat,args,p=q),[],{'math.portal','main.portal','<entry>'})
  assert (flat/'old').read_bytes()==(flat/'new').read_bytes()
 keys(sh(graph,['build','--incremental'],p=q),modules,[])
 output(exe,'546:18446744073709551615:-21')
 drift_hash=digest(exe)
 keys(sh(graph,['build','--incremental'],p=q),[],modules)
 assert digest(exe)==drift_hash
 header.write_bytes(original+b'\n#error intentional width header failure\n')
 sh(graph,['build','--incremental'],False,p=q);assert digest(exe)==drift_hash
 output(exe,'546:18446744073709551615:-21')
 header.write_bytes(original)
 keys(sh(graph,['build','--incremental'],p=q),[],modules)
 output(exe,expected)
 say('header: same-size/same-mtime altered bytes rebuilt all units; failure kept old executable; restoration reused prior correct objects')
 # New graph session, verify exact reuse and selective module rebuild.
 def session(args):
  return subprocess.Popen([str(q),'build-session','--workspace',str(work),*args],cwd=work,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 def request(proc,data):
  global count
  proc.stdin.write(json.dumps(data)+'\n');proc.stdin.flush()
  line=proc.stdout.readline()
  assert line,(data,proc.poll(),proc.stderr.read())
  count+=1
  return json.loads(line)
 proc=session(['--graph-incremental'])
 try:
  def go(i):return request(proc,{'id':i,'project':'shipping'})
  r=go(1);assert r['status']=='ok',r;output(exe,expected)
  r=go(2);assert r['status']=='ok' and receipt(type('Output',(),{'stdout':r['stdout']})()).get('executable_reused',False),r
  packet.write_text(prior.replace('delta-1i16','delta-2i16'))
  r=go(3);assert r['status']=='ok' and not receipt(type('Output',(),{'stdout':r['stdout']})()).get('executable_reused',False),r
  keys(type('Output',(),{'stdout':r['stdout']})(),['src/packet.portal'],['src/main.portal'])
  output(exe,desired);oldhash=digest(exe)
  altered_header()
  r=go(4);assert r['status']!='ok' and 'SDK changed' in json.dumps(r),r
  assert digest(exe)==oldhash
 finally:
  proc.stdin.close();proc.wait(timeout=15);header.write_bytes(original)
 say('resident: exact executable hit, isolated module source miss, SDK drift refused preserving output')
 # Existing opt-in private shared object store receives the same width-aware
 # fingerprint. This mode uses a separate entry unit as before.
 store=pathlib.Path(td)/'object-store'
 for i in range(2):
  proc=session(['--graph-incremental','--object-dir',str(store)])
  try:
   rr=request(proc,{'id':1,'project':'shipping'})
   assert rr['status']=='ok',rr
   native=receipt(type('Output',(),{'stdout':rr['stdout']})())
   allunits=modules|{'<entry>'}
   assert set(native['compiled' if i==0 else 'reused'])==allunits,native
   output(exe,desired)
  finally:proc.stdin.close();proc.wait(timeout=15)
 say('shared store: separate resident session recovered every width-aware object')
 # One-shot cached-build continues refusing drift, unlike unverified direct builds.
 sh(graph,['cached-build'],p=q);oldhash=digest(exe)
 altered_header()
 sh(graph,['cached-build'],False,p=q);assert digest(exe)==oldhash
 header.write_bytes(original)
 # Retained test session, fresh stable SDK with explicit cases.
 cases=graph/'cases.json';cases.write_text(json.dumps({'version':1,'cases':[{'name':'shipping','args':[],'stdout':desired,'stderr':'','exit':0}]}))
 # Use manifest-only entry case if default scaffold test still passes.
 r=sh(graph,['test','--incremental','--keep-build','--cases',cases.name],p=q)
 output(exe,desired);retained=digest(exe)
 proc=session(['--graph-incremental','--keep-build'])
 try:
  r=request(proc,{'id':1,'project':'shipping','cases':'cases.json'});assert r['status']=='ok',r
  r=request(proc,{'id':2,'project':'shipping','cases':'cases.json'});assert r['status']=='ok',r
  output(exe,desired)
  cases.write_text(json.dumps({'version':1,'cases':[{'name':'shipping','args':[],'stdout':'wrong','stderr':'','exit':0}]}))
  prev=digest(exe)
  r=request(proc,{'id':3,'project':'shipping','cases':'cases.json'});assert r['status']!='ok',r
  assert digest(exe)==prev
  output(exe,desired)
 finally:proc.stdin.close();proc.wait(timeout=15)
 say('retained: one-shot and resident passing entry cases, failing case does not publish')
 say(f'{count} native/CLI controls passed')
