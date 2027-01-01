"""Integer-key map native randomized dictionary parity and arena checks."""
import pathlib,random,subprocess,sys,tempfile,importlib.util
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('native',ROOT/'qa/bitwise-native.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
PROGRAM=r'''
fn show(v:bool)->void{if v{print("1");}else{print("0");}print("\n");}
fn seen(log:vec<i64>,v:i64)->i64{push(log,v);return v;}
fn main()->i64{
 let input:result<str>=try_read_file(arg(1));
 if !is_ok(input){return 2;}
 let fields:vec<str>=split_whitespace(value(input));
 let m:map_i64_i64=map_i64_i64();
 let log:vec<i64>=vec_new<i64>();
 imap_store(m,seen(log,7),seen(log,12));
 if length(log)!=2 || get(log,0)!=7 || get(log,1)!=12{return 3;}
 if !imap_erase(m,7){return 4;}
 var i:i64=0;
 while i<length(fields){
  arena{
   let op:i64=value(parse_i64(get(fields,i)));
   let k:i64=value(parse_i64(get(fields,i+1)));
   let n:i64=value(parse_i64(get(fields,i+2)));
   i=i+3;
   if op==0{imap_store(m,k,n);}
   else if op==1{show(imap_add(m,k,n));}
   else if op==2{
    let r:result<i64>=imap_find(m,k);
    if is_ok(r){print_i64(value(r));print("\n");}else{print(error(r));print("\n");}
   }
   else if op==3{show(imap_erase(m,k));}
   else if op==4{print_i64(imap_get(m,k,n));print("\n");}
   else if op==5{print_i64(imap_length(m));print("\n");}
   else if op==6{
    let keys:vec_i64=imap_keys(m);
    for j in range(0,length(keys)){print_i64(get(keys,j));print(" ");}
    print("\n");
   }else{return 5;}
  }
 }
 return 0;
}
'''
def corpus(seed):
 rng=random.Random(seed);lo=-2**63;hi=2**63-1
 keys=[lo,hi,0,-1,1,-2,2,*range(-1250,1250),*[rng.randrange(lo,hi+1)for _ in range(500)]]
 ops=[(2,0,0),(3,0,0),(5,0,0)]
 # Growth, every key bit pattern, deletion after collision, backwards probes.
 ops += [(0,k,rng.randrange(lo,hi+1))for k in keys]
 ops += [(6,0,0),(5,0,0)]
 ops += [(1,k,777)for k in keys]
 for k in keys[::2]:ops.extend([(3,k,0),(2,k,0),(4,k,hi),(3,k,0)])
 for _ in range(8000):
  op=rng.randrange(6);k=rng.choice(keys);v=rng.randrange(lo,hi+1)
  ops.append((op,k,v))
 ops.extend([(6,0,0),(5,0,0)])
 ops += [(3,k,0)for k in keys]
 ops += [(6,0,0),(5,0,0)]
 d={};answers=[]
 for op,k,n in ops:
  if op==0:d[k]=n
  elif op==1:
   new=k not in d;answers.append(str(int(new)))
   if new:d[k]=n
  elif op==2:answers.append(str(d[k])if k in d else 'map key missing')
  elif op==3:
   old=k in d;answers.append(str(int(old)));d.pop(k,None)
  elif op==4:answers.append(str(d.get(k,n)))
  elif op==5:answers.append(str(len(d)))
  elif op==6:answers.append(''.join(str(x)+' 'for x in sorted(d)))
 return ops,answers
def main():
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);src=d/'test.portal';exe=d/'app';f=d/'ops';cases=[]
  for seed in (717208,51923,92801):
   ops,want=corpus(seed);cases.append((ops,want))
  for mode in ('ordinary','graph','typed'):
   src.write_text(PROGRAM);r=b.build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
   for ops,want in cases:
    f.write_text(' '.join(str(v)for x in ops for v in x))
    r=b.run([exe,f]);assert r.returncode==0 and r.stdout.splitlines()==want,(mode,r.stderr)
   for exp in ('imap_store(m,true,1)','imap_add(m,1,1.5)','imap_find(m,"x")','imap_keys(m,1)','imap_get(m,1)','imap_erase(m,1,2)'):
    src.write_text('fn main()->i64{let m:map_i64_i64=map_i64_i64();'+exp+';return 0;}')
    r=b.build(src,exe,mode,True);assert r.returncode!=0 and 'Traceback'not in r.stderr,(mode,exp,r)
   src.write_text('fn main()->i64{var a:map_i64_i64=map_i64_i64();arena{a=map_i64_i64();}return 0;}')
   r=b.build(src,exe,mode,True);assert r.returncode!=0 and 'arena reference escape'in r.stderr,(mode,r)
   r=b.build(ROOT/'examples/numeric-counters/main.portal',exe,mode);assert r.returncode==0,(mode,r.stderr)
   rng=random.Random(58129);lo=-2**63;hi=2**63-1
   for count in (0,31,1000,10000):
    pairs=[(rng.choice([lo,hi,0,-1,*range(-50,51)]),rng.choice([lo,hi,0,-3,13,'bad']))for _ in range(count)]
    model={};rejected=0
    for k,v in pairs:
     if type(v)is not int or not lo<=model.get(k,0)+v<=hi:rejected+=1
     else:model[k]=model.get(k,0)+v
    f.write_text(' '.join(str(v)for x in pairs for v in x))
    r=b.run([exe,f]);assert r.returncode==0 and r.stdout.splitlines()==[f'{k} {model[k]}'for k in sorted(model)]+[f'rejected {rejected}'],(mode,r)
   print(mode,sum(len(x)for x,_ in cases),'map operations;',sum(len(y)for _,y in cases),'oracle outputs; seven controls')
  src.write_text(PROGRAM);c=d/'san.c';r=b.run([b.P,'compiler','emit-c',src,'-o',c]);assert r.returncode==0,r.stderr
  if r.stdout:c.write_text(r.stdout)
  r=b.run(['gcc','-std=c11','-D_GNU_SOURCE','-DLT_TRACK','-O2','-fsanitize=undefined','-fno-sanitize-recover=undefined','-I',b.P.resolve().parents[1]/'lib',c,'-o',exe]);assert r.returncode==0,r.stderr
  ops,want=cases[0];f.write_text(' '.join(str(v)for x in ops for v in x))
  r=b.run([exe,f]);assert r.returncode==0 and r.stdout.splitlines()==want and 'tracked blocks=0 readers=0'in r.stderr,r.stderr
  print('UBSan and tracked arena cleanup:',len(ops),'operations, no remaining blocks/readers')
if __name__=='__main__':main()
