"""Freeze two independent ordinary integer wire application contracts.
Create fresh fixture directory before materializing/benchmarking candidate.
No compiler logic depends on these data, counts, headers or names.
"""
from pathlib import Path
import hashlib,json,random,struct,sys
root=Path(sys.argv[1]);root.mkdir(exist_ok=False,parents=True)
def sha(b):return hashlib.sha256(b).hexdigest()
source_samples='''fn main()->i64 {
 if argc()!=2{return 1;}
 let input:result<str>=try_read_file(arg(1));
 if !is_ok(input){return 3;}
 let data:str=value(input);
 if len(data)<7{return 2;}
 if !eq(slice(data,0,3),"S16"){return 2;}
 let count:i64=value(read_u32_le(data,3));
 if len(data)!=7+count*2{return 2;}
 DECODE
 var sum:i64=0;var i:i64=0;
 while i<length(values){sum=sum+value(try_i16_i64(get(values,i)));i=i+1;}
 let out:buffer=buffer_new();
 buffer_append(out,"X16");
 if !is_ok(buffer_write_int(out,sum,8,true,true)){return 4;}
 ENCODE
 if !is_ok(buffer_stdout_write(out)){return 4;}
 return 0;
}
'''
source_ids='''fn main()->i64 {
 if argc()!=2{return 1;}
 let input:result<str>=try_read_file(arg(1));
 if !is_ok(input){return 3;}
 let data:str=value(input);
 if len(data)<9{return 2;}
 if !eq(slice(data,0,4),"EV64")||byte(data,8)!=167{return 2;}
 let count:i64=value(read_u32_be(data,4));
 if len(data)!=9+count*8{return 2;}
 DECODE
 var digest:u64=0u64;var i:i64=0;
 while i<length(values){digest=digest^get(values,i);i=i+1;}
 let out:buffer=buffer_new();
 buffer_append(out,"ID64");
 if !is_ok(buffer_write_u64(out,digest,8,false)){return 4;}
 ENCODE
 if !is_ok(buffer_stdout_write(out)){return 4;}
 return 0;
}
'''
def programs(name,src,t,offset,be,decode,encode):
 # Strong ordinary baseline uses the existing pre-sized vector/result API,
 # rather than deliberately paying repeated capacity growth on every load.
 bulk=f'let r:result<vec<{t}>>=read_vector<{t}>(data,{offset},count,{be});if !is_ok(r){{return 2;}}let values:vec<{t}>=value(r);'
 bulk_enc=f'let written:result<i64>=buffer_write_vector<{t}>(out,values,{"true"if be=="false"else"false"});if !is_ok(written)||value(written)!=count*{2 if t=="i16"else 8}{{return 4;}}'
 (root/f'{name}-bulk.portal').write_text(src.replace('DECODE',bulk).replace('ENCODE',bulk_enc))
 (root/f'{name}-scalar.portal').write_text(src.replace('DECODE',decode).replace('ENCODE',encode))
programs('samples',source_samples,'i16',7,'false','''let allocated:result<vec<i16>>=vec_filled<i16>(count,0i16);if !is_ok(allocated){return 2;}
 let values:vec<i16>=value(allocated);var j:i64=0;
 while j<count {
  let w:result<i64>=read_u16_le(data,7+j*2);if !is_ok(w){return 2;}
  var raw:i64=value(w);if raw>32767{raw=raw-65536;}
  let x:result<i16>=try_i16(raw);if !is_ok(x){return 2;}
  set(values,j,value(x));j=j+1;
 }''','''j=0;while j<count {if !is_ok(buffer_write_int(out,value(try_i16_i64(get(values,j))),2,true,true)){return 4;}j=j+1;}''')
programs('ids',source_ids,'u64',9,'true','''let allocated:result<vec<u64>>=vec_filled<u64>(count,0u64);if !is_ok(allocated){return 2;}
 let values:vec<u64>=value(allocated);var j:i64=0;
 while j<count {let r:result<u64>=read_u64_be(data,9+j*8);if !is_ok(r){return 2;}set(values,j,value(r));j=j+1;}''','''j=0;while j<count{if !is_ok(buffer_write_u64(out,get(values,j),8,false)){return 4;}j=j+1;}''')
cases=[]
def add(name,label,data,expected,rc=0):
 fn=name+'-'+label+'.bin';oracle=name+'-'+label+'.out'
 (root/fn).write_bytes(data);(root/oracle).write_bytes(expected)
 cases.append(dict(workload=name,case=label,input=fn,expected=oracle,exit=rc,input_bytes=len(data),output_bytes=len(expected),input_sha256=sha(data),output_sha256=sha(expected)))
for name,small,large in [('samples',517,1500113),('ids',379,750019)]:
 for label,count in [('empty',0),('small',small),('large',large)]:
  rng=random.Random(723191 if name=='samples'else 913717)
  if name=='samples':
   edge=[-32768,-1,0,1,32767,256,-256,0x1234]
   vals=[edge[i]if i<len(edge)else rng.randrange(-32768,32768)for i in range(count)]
   data=b'S16'+struct.pack('<I',count)+struct.pack('<'+'h'*count,*vals)
   expected=b'X16'+struct.pack('>q',sum(vals))+struct.pack('>'+'h'*count,*vals)
  else:
   edge=[0,2**64-1,2**63,2**63-1,0x0102030405060708,1]
   vals=[edge[i]if i<len(edge)else rng.getrandbits(64)for i in range(count)]
   x=0
   for v in vals:x^=v
   data=b'EV64'+struct.pack('>I',count)+bytes([167])+struct.pack('>'+'Q'*count,*vals)
   expected=b'ID64'+struct.pack('<Q',x)+struct.pack('<'+'Q'*count,*vals)
  add(name,label,data,expected)
  if label=='small':
   add(name,'truncated',data[:-1],b'',2)
   add(name,'wrong-magic',b'Z'+data[1:],b'',2)
   add(name,'extra-byte',data+b'\x00',b'',2)
   add(name,'bad-header',data[:2],b'',2)
 # Missing input is expected IO error; do not create file.
 cases.append(dict(workload=name,case='missing',input=name+'-missing.bin',expected=None,exit=3))
# Independent all-width bit/order/range/ownership source controls.
def lit(t,x):
 return str(x) if t=='i64'else str(x)+t
def bytes_to_buffer(var,data):return ''.join(f'buffer_byte({var},{x});'for x in data)
tests=[]
for t in ('i8','u8','i16','u16','i32','u32','i64','u64'):
 bits=int(t[1:]);n=bits//8;signed=t[0]=='i'
 lo=-(1<<(bits-1))if signed else 0;hi=(1<<(bits-1))-1 if signed else(1<<bits)-1
 vals=[lo,hi,0,1,(-1 if signed else min(0x1234,hi))]
 for big in (False,True):
  order='big'if big else'little';bo='true'if big else'false';packed=b''.join(x.to_bytes(n,order,signed=signed)for x in vals)
  code='arena{let b:buffer=buffer_new();'+bytes_to_buffer('b',b'\x11'+packed)+f'let original:str=buffer_value(b);let r:result<vec<{t}>>=read_vector<{t}>(original,1,{len(vals)},{bo});if !is_ok(r){{return 1;}}let v:vec<{t}>=value(r);if length(v)!={len(vals)}{{return 2;}}'
  for i,x in enumerate(vals):code+=f'if get(v,{i})!={lit(t,x)}{{return 3;}}'
  code+='buffer_clear(b);buffer_byte(b,99);let out:buffer=buffer_new();buffer_byte(out,11);let prior:str=buffer_value(out);'
  code+=f'let written:result<i64>=buffer_write_vector<{t}>(out,v,{bo});if !is_ok(written)||value(written)!={len(packed)}{{return 4;}}if !eq(prior,"\\u000b")||!eq(slice(buffer_value(out),1,{len(packed)+1}),slice(original,1,{len(packed)+1})){{return 5;}}'
  code+=f'let empty:result<vec<{t}>>=read_vector<{t}>(original,len(original),0,{bo});if !is_ok(empty)||length(value(empty))!=0{{return 6;}}if value(buffer_write_vector<{t}>(out,value(empty),{bo}))!=0{{return 7;}}'
  code+='}'
  tests.append(code)
owned='''fn own()->result<vec<i16>>{
 arena {let b:buffer=buffer_new();buffer_byte(b,255);buffer_byte(b,255);return read_vector<i16>(buffer_take(b),0,1,false);}
}
'''
bounds='''let empty:result<vec<u16>>=read_vector<u16>("",0,0,false);if !is_ok(empty)||length(value(empty))!=0{return 10;}
 if is_ok(read_vector<u16>("abcd",-1,1,false))||is_ok(read_vector<u16>("abcd",0,-1,false))||is_ok(read_vector<u16>("abcd",5,0,false))||is_ok(read_vector<u16>("abcd",1,2,false))||is_ok(read_vector<u64>("abcd",0,9223372036854775807,true)){return 11;}
 let owned:result<vec<i16>>=own();if !is_ok(owned)||get(value(owned),0)!=-1i16{return 12;}
'''
(root/'controls.portal').write_text(owned+'fn main()->i64{'+''.join(tests)+bounds+'print("OK");return 0;}\n')
(root/'kernel.portal').write_text('fn main()->i64{let b:buffer=buffer_new();let x:result<vec<u16>>=read_vector<u16>("ab",0,1,false);if !is_ok(x){return 1;}if !is_ok(buffer_write_vector<u16>(b,value(x),true)){return 2;}let y:result<vec<u64>>=read_vector<u64>("abcdefgh",0,1,true);if !is_ok(y){return 3;}if !is_ok(buffer_write_vector<u64>(b,value(y),false)){return 4;}return 0;}\n')
manifest=[dict(path=f.name,bytes=f.stat().st_size,sha256=sha(f.read_bytes()))for f in sorted(root.iterdir())if f.is_file()]
(root/'frozen.json').write_text(json.dumps(dict(contracts=cases,files=manifest),indent=2)+'\n')
print('frozen two independent ordinary contracts',len(cases),'cases')

