"""Native generic FIFO conformance against independent Python deque."""
import collections
import importlib.util
import pathlib
import random
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("native", ROOT / "qa/bitwise-native.py")
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)
MODULE = ROOT / "kit/compiler/bundle/stdlib/fifo/lib/api.portal"
PROGRAM = r'''
use "fifo.portal" as fifo;
fn main()->i64{
 let a:vec<i64>=vec_new<i64>();
 let b:vec<i64>=vec_new<i64>();
 let input:vec<str>=split_whitespace(value(try_read_file(arg(1))));
 for i in range(0,length(input)/2){
  arena{
   let op:i64=value(parse_i64(get(input,i*2)));
   let x:i64=value(parse_i64(get(input,i*2+1)));
   if op==0{
    if !is_ok(fifo::offer::<i64>(a,b,x)){return 2;}
   }else if op==1 || op==2{
    var r:result<i64>=err<i64>("unset");
    if op==1{r=fifo::poll::<i64>(a,b);}
    else{r=fifo::peek::<i64>(a,b);}
    if is_ok(r){print_i64(value(r));print("\n");}
    else{print(error(r));print("\n");}
   }else{print_i64(value(fifo::count::<i64>(a,b)));print("\n");}
  }
 }
 if is_ok(fifo::offer::<i64>(a,a,99)) || is_ok(fifo::poll::<i64>(a,a)) ||
    is_ok(fifo::peek::<i64>(a,a)) || is_ok(fifo::count::<i64>(a,a)){return 3;}
 return 0;
}
'''
RECORD = r'''
use "fifo.portal" as fifo;
record Item { id:i64; title:str; }
fn main()->i64{
 let a:vec<Item>=vec_reuse<Item>();
 let b:vec<Item>=vec_reuse<Item>();
 arena{
  let sample:Item=Item(1,concat("a","b"));
  if !is_ok(fifo::offer::<Item>(a,b,sample)){return 1;}
 }
 let first:Item=value(fifo::peek::<Item>(a,b));
 let popped:Item=value(fifo::poll::<Item>(a,b));
 for i in range(0,1500){
  arena{
   let x:Item=Item(i,concat("café-",i64_text(i)));
   if !is_ok(fifo::offer::<Item>(a,b,x)){return 2;}
   let y:Item=value(fifo::poll::<Item>(a,b));
   if y.id!=i || !eq(y.title,concat("café-",i64_text(i))){return 3;}
  }
 }
 if !eq(first.title,"ab") || !eq(popped.title,"ab"){return 4;}
 return 0;
}
'''
def cohort(seed):
    rng = random.Random(seed)
    operations = [(1,0),(2,0),(3,0)]
    operations.extend((0,i) for i in range(4096))
    operations.extend((1,0) for _ in range(2048))
    operations.extend((rng.choices(range(4), weights=(40,35,15,10))[0],
                       rng.randrange(-(1<<63),1<<63)) for _ in range(20000))
    operations.extend((1,0) for _ in range(8000))
    operations.extend((i,0) for i in (2,3))
    q = collections.deque()
    want = []
    for op,x in operations:
        if op==0: q.append(x)
        elif op==1: want.append(str(q.popleft()) if q else "empty FIFO")
        elif op==2: want.append(str(q[0]) if q else "empty FIFO")
        else: want.append(str(len(q)))
    return operations, want

def main():
    cases=[cohort(s) for s in (3011,60917,100003)]
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td)
        (root/"fifo.portal").write_bytes(MODULE.read_bytes())
        src=root/"main.portal";exe=root/"app";data=root/"data"
        for mode in ("ordinary","graph","typed"):
            src.write_text(PROGRAM)
            r=n.build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
            for ops,want in cases:
                data.write_text(" ".join(str(v) for pair in ops for v in pair))
                result=n.run([exe,data])
                assert result.returncode==0 and result.stdout.splitlines()==want,(mode,result.stderr)
            src.write_text(RECORD)
            r=n.build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
            r=n.run([exe]);assert r.returncode==0,(mode,r.stderr)
            print(mode,sum(len(x) for x,_ in cases),"operations;",sum(len(y) for _,y in cases),
                  "oracle outputs; alias rejection and 1500 Unicode-record cycles passed")
        c=root/"san.c";src.write_text(RECORD)
        r=n.run([n.P,"compiler","emit-c",src,"-o",c]);assert r.returncode==0,r.stderr
        if r.stdout:c.write_text(r.stdout)
        r=n.run(["gcc","-std=c11","-D_GNU_SOURCE","-DLT_TRACK","-O2","-fsanitize=undefined",
                 "-fno-sanitize-recover=undefined","-I",n.P.resolve().parents[1]/"lib",c,"-o",exe])
        assert r.returncode==0,r.stderr
        r=n.run([exe]);assert r.returncode==0 and "tracked blocks=0 readers=0" in r.stderr,r.stderr
        print("Unicode record reuse: UBSan and tracked arena cleanup passed")
if __name__=="__main__":
    main()
