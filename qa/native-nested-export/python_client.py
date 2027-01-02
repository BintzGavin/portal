import ctypes as c,sys,struct,json,os
from pathlib import Path
path=Path(__file__).resolve().parent
oracle=json.loads((path/'frozen-contract-v2.json').read_text()); count=0
def prove(ok):
 global count; count+=1
 assert ok,('assertion',count)
class Calibration(c.Structure):
 _fields_=[('m_valid',c.c_uint8),('m_offset',c.c_double),('m_scale',c.c_float)]
def run(v,so):
 global count
 count=0
 class Observation(c.Structure):
  _fields_=([('m_channel',c.c_uint16),('m_calibration',Calibration),('m_flags',c.c_uint8),('m_reading',c.c_float),('m_distance',c.c_double)] if v=='A' else [('m_channel',c.c_uint16),('m_calibration__valid',c.c_uint8),('m_calibration__offset',c.c_double),('m_calibration__scale',c.c_float),('m_flags',c.c_uint8),('m_reading',c.c_float),('m_distance',c.c_double)])
 O=Observation; L=c.CDLL(str(so));P=c.POINTER(O);N=c.c_size_t
 layout=oracle['layout'][v]; shifts=layout['Observation']['offsets']
 sizes={'channel':2,'valid':1,'offset':8,'scale':4,'flags':1,'reading':4,'distance':8}
 offsets={'channel':shifts['m_channel'],'valid':shifts['m_calibration.m_valid' if v=='A' else 'm_calibration__valid'],'offset':shifts['m_calibration.m_offset' if v=='A' else 'm_calibration__offset'],'scale':shifts['m_calibration.m_scale' if v=='A' else 'm_calibration__scale'],'flags':shifts['m_flags'],'reading':shifts['m_reading'],'distance':shifts['m_distance']}
 for klass,name in ((O,'Observation'),(Calibration,'Calibration')):
  prove(c.sizeof(klass)==layout[name]['size'] and c.alignment(klass)==layout[name]['alignment'])
  for field,off in layout[name]['offsets'].items():
   a,b=(field.split('.')+[None])[:2] if '.' in field else (field,None)
   actual=getattr(klass,a).offset+(getattr(Calibration,b).offset if b else 0)
   prove(actual==off)
 def setbits(x,k,n):c.memmove(c.addressof(x)+offsets[k],n.to_bytes(sizes[k],'little'),sizes[k])
 def getbits(x,k):return int.from_bytes(c.string_at(c.addressof(x)+offsets[k],sizes[k]),'little')
 def floatbits(x,k):return int.from_bytes(struct.pack('<f' if sizes[k]==4 else '<d',x),'little')
 def raw(x):return c.string_at(c.addressof(x),c.sizeof(x))
 def fill(x):c.memset(c.addressof(x),0xa5,c.sizeof(x))
 def same(x,y):return all(getbits(x,k)==getbits(y,k)for k in sizes)
 def make(data):
  x=O()
  for k in sizes:
   val=data[k];setbits(x,k,floatbits(val,k)if k in ('offset','scale','reading','distance') else val)
  return x
 normal=make(oracle['normal']['input']);truth=make({**oracle['normal']['input'],**oracle['normal']['calibrated']})
 def function(name,args):
  f=getattr(L,'observed_'+name);f.argtypes=args;f.restype=c.c_int;return f
 passing=function('pass_observation',[P,P]);cal=function('calibrate',[P,P])
 gain=function('signal_gain',[c.c_float,c.c_float,c.POINTER(c.c_float)])
 identity=function('distance_identity',[c.c_double,c.POINTER(c.c_double)])
 add=function('distance_sum',[c.c_double,c.c_double,c.POINTER(c.c_double)])
 batch=function('batch',[P,N,P,N,c.POINTER(N)]);bcal=function('batch_calibrate',[P,N,P,N,c.POINTER(N)])
 L.observed_abi.argtypes=[];L.observed_abi.restype=c.c_uint32;prove(L.observed_abi()==4)
 out=O();prove(passing(c.byref(normal),c.byref(out))==0 and same(normal,out));prove(cal(c.byref(normal),c.byref(out))==0 and same(truth,out))
 e32=[int(x,16)for x in oracle['edgeBits']['f32']];e64=[int(x,16)for x in oracle['edgeBits']['f64']]
 nf32=[int(x,16)for x in oracle['edgeBits']['nonfinite32']];nf64=[int(x,16)for x in oracle['edgeBits']['nonfinite64']]
 def scalar(T,n):
  x=T();c.memmove(c.addressof(x),n.to_bytes(c.sizeof(T),'little'),c.sizeof(T));return x
 f=c.c_float();d=c.c_double()
 for a,b in zip(e32,e64):
  x=O.from_buffer_copy(raw(normal));setbits(x,'scale',a);setbits(x,'reading',a);setbits(x,'offset',b);setbits(x,'distance',b)
  prove(passing(c.byref(x),c.byref(out))==0 and same(x,out))
  prove(gain(scalar(c.c_float,a),c.c_float(1),c.byref(f))==0 and int.from_bytes(raw(f),'little')==a)
  prove(identity(scalar(c.c_double,b),c.byref(d))==0 and int.from_bytes(raw(d),'little')==b)
 for a,b in zip(nf32,nf64):
  for k,val in [('scale',a),('reading',a),('offset',b),('distance',b)]:
   x=O.from_buffer_copy(raw(normal));setbits(x,k,val);fill(out);prove(passing(c.byref(x),c.byref(out))==2 and raw(out)==b'\xa5'*c.sizeof(out))
  fill(f);fill(d)
  for args in [(scalar(c.c_float,a),c.c_float(1)),(c.c_float(1),scalar(c.c_float,a))]:prove(gain(*args,c.byref(f))==2 and raw(f)==b'\xa5'*4)
  prove(identity(scalar(c.c_double,b),c.byref(d))==2 and raw(d)==b'\xa5'*8)
  for args in [(scalar(c.c_double,b),c.c_double(1)),(c.c_double(1),scalar(c.c_double,b))]:prove(add(*args,c.byref(d))==2 and raw(d)==b'\xa5'*8)
 x=O.from_buffer_copy(raw(normal));setbits(x,'valid',2);fill(out);prove(passing(c.byref(x),c.byref(out))==2 and raw(out)==b'\xa5'*c.sizeof(out));setbits(x,'valid',0);prove(cal(c.byref(x),c.byref(out))==1 and raw(out)==b'\xa5'*c.sizeof(out))
 fill(f);fill(d);prove(gain(scalar(c.c_float,0x7f7fffff),2,c.byref(f))==1 and raw(f)==b'\xa5'*4)
 mx=scalar(c.c_double,0x7fefffffffffffff);prove(add(mx,mx,c.byref(d))==3 and raw(d)==b'\xa5'*8);prove(cal(c.byref(normal),c.byref(out))==0 and same(truth,out))
 x=O.from_buffer_copy(raw(normal));setbits(x,'offset',0x7fefffffffffffff);setbits(x,'distance',0x7fefffffffffffff);fill(out);prove(cal(c.byref(x),c.byref(out))==3 and raw(out)==b'\xa5'*c.sizeof(out));prove(cal(c.byref(normal),c.byref(out))==0 and same(truth,out))
 written=N(9977);prove(batch(None,0,None,0,c.byref(written))==0 and written.value==0)
 def create(i,valid):return dict(channel=(i*17)%65536,flags=(i*13)%256,valid=valid,reading=(i%129-64)*0.125,scale=1.5,offset=-0.25,distance=1000+i*0.25)
 inp=(O*8193)();buf=(O*8193)();canary=b'\xa5'*c.sizeof(buf)
 for n in [1,3,8192]:
  for i in range(n):inp[i]=make(create(i,i%2))
  written.value=9977;prove(batch(inp,n,buf,n,c.byref(written))==0 and written.value==n)
  for i in range(n):prove(same(inp[i],buf[i]))
  for i in range(n):inp[i]=make(create(i,1))
  written.value=9977;prove(bcal(inp,n,buf,n,c.byref(written))==0 and written.value==n)
  for i in range(n):
   row=create(i,1);row['reading']*=row['scale'];row['distance']+=row['offset'];prove(same(make(row),buf[i]))
 fill(buf);written.value=9977;prove(batch(inp,8193,buf,8193,c.byref(written))==2 and written.value==9977 and raw(buf)==canary);prove(batch(inp,3,buf,8193,c.byref(written))==2 and written.value==9977 and raw(buf)==canary)
 prove(batch(inp,3,None,0,c.byref(written))==4 and written.value==3);written.value=9977;prove(batch(inp,3,buf,2,c.byref(written))==4 and written.value==3 and raw(buf)==canary)
 prove(batch(inp,3,buf,3,c.byref(written))==0 and written.value==3 and same(inp[2],buf[2]))
 fill(buf);written.value=9977
 setbits(inp[2],'valid',2);prove(batch(inp,3,buf,3,c.byref(written))==2 and written.value==9977 and raw(buf)==canary);inp[2]=make(create(2,1));setbits(inp[2],'distance',nf64[2]);prove(batch(inp,3,buf,3,c.byref(written))==2 and written.value==9977 and raw(buf)==canary)
 inp[2]=make(create(2,0));prove(bcal(inp,3,buf,3,c.byref(written))==1 and written.value==9977 and raw(buf)==canary);inp[2]=make(create(2,1));setbits(inp[2],'offset',0x7fefffffffffffff);setbits(inp[2],'distance',0x7fefffffffffffff);prove(bcal(inp,3,buf,3,c.byref(written))==3 and written.value==9977 and raw(buf)==canary)
 inp[2]=make(create(2,1));prove(bcal(inp,3,buf,3,c.byref(written))==0 and written.value==3)
 print(so.parent.name,'ctypes',count,'assertions',c.sizeof(O),'bytes align',c.alignment(O))
if __name__=='__main__':
 assert len(sys.argv)==2, 'supply the selected ABI4 shared library'
 run('A',Path(sys.argv[1]).resolve())
