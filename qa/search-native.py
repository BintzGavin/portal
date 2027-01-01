"""Test projected sorted bounds against Python's independent bisect."""
import bisect,importlib.util,pathlib,random,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("native",ROOT/"qa/bitwise-native.py")
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
MODULE=ROOT/"kit/compiler/bundle/stdlib/search/lib/api.portal"
PROGRAM=r'''
use "search.portal" as s;
record Row { key:i64; payload:str; }
fn key(r:Row)->i64{return r.key;}
fn less(a:i64,b:i64)->bool{return a<b;}
fn greater(a:i64,b:i64)->bool{return a>b;}
fn main()->i64{
 let values:vec<str>=split_whitespace(value(try_read_file(arg(1))));
 let queries:vec<str>=split_whitespace(value(try_read_file(arg(2))));
 let rows:vec<Row>=vec_reuse<Row>();
 for i in range(0,length(values)){
  arena{push(rows,Row(value(parse_i64(get(values,i))),concat("café-",i64_text(i))));}
 }
 let descending:bool=eq(arg(3),"descending");
 for i in range(0,length(queries)){
  arena{
   let x:i64=value(parse_i64(get(queries,i)));
   var p:s::Span=s::Span(0,0);
   if descending{p=s::equal_range::<Row,i64>(rows,x,key,greater);}
   else{p=s::equal_range::<Row,i64>(rows,x,key,less);}
   print_i64(p.begin);print(" ");print_i64(p.end);print("\n");
  }
 }
 for i in range(0,length(rows)){
  if !eq(get(rows,i).payload,concat("café-",i64_text(i))){return 3;}
 }
 return 0;
}
'''
def cases():
 rng=random.Random(50133);lo=-(1<<63);hi=(1<<63)-1
 for count in (0,1,2,3,7,11,32,257,4096,16384):
  for same in (False,True):
   values=[0 if same else rng.choice([rng.randrange(-500,500),lo,hi]) for _ in range(count)]
   qs=[lo,hi,-1,0,1]+[rng.randrange(-700,700)for _ in range(250)]
   for descending in (False,True):
    rows=sorted(values,reverse=descending)
    # Python big integers permit exact negation of i64 minimum for the oracle.
    seq=[-x for x in rows] if descending else rows
    want=[f"{bisect.bisect_left(seq,-x if descending else x)} {bisect.bisect_right(seq,-x if descending else x)}"for x in qs]
    yield rows,qs,descending,want
def main():
 cases_=list(cases())
 with tempfile.TemporaryDirectory()as tmp:
  d=pathlib.Path(tmp);(d/"search.portal").write_bytes(MODULE.read_bytes())
  src=d/"main.portal";src.write_text(PROGRAM);exe=d/"app";f=d/"values";q=d/"queries"
  for mode in ("graph","typed"):
   r=n.build(src,exe,mode);assert r.returncode==0,(mode,r.stderr)
   for rows,qs,descending,want in cases_:
    f.write_text(" ".join(map(str,rows)));q.write_text(" ".join(map(str,qs)))
    r=n.run([exe,f,q,"descending"if descending else"ascending"])
    assert r.returncode==0 and r.stdout.splitlines()==want,(mode,r.stderr,len(rows))
   print(mode, len(cases_), "cohorts",sum(len(c[1])for c in cases_),"exact bound pairs")
  c=d/"san.c";r=n.run([n.P,"compiler","--edition","graph-v1","emit-c",src,"-o",c])
  assert r.returncode==0,r.stderr
  if r.stdout:c.write_text(r.stdout)
  r=n.run(["gcc","-std=c11","-D_GNU_SOURCE","-DLT_TRACK","-O2","-fsanitize=undefined","-fno-sanitize-recover=undefined","-I",n.P.resolve().parents[1]/"lib",c,"-o",exe])
  assert r.returncode==0,r.stderr
  for rows,qs,descending,want in cases_[-4:]:
   f.write_text(" ".join(map(str,rows)));q.write_text(" ".join(map(str,qs)))
   r=n.run([exe,f,q,"descending"if descending else"ascending"])
   assert r.returncode==0 and r.stdout.splitlines()==want and "tracked blocks=0 readers=0" in r.stderr,r.stderr
  print("four 16,384-row UBSan/tracked cohorts passed")
if __name__=="__main__":main()
