"""Independent older ABI behavior check for an existing native export directory."""
import ctypes as c,sys
from pathlib import Path
abi=int(sys.argv[1]);p=Path(sys.argv[2]).resolve();name='invoice' if abi==1 else 'sample'
class Sample(c.Structure):
 _fields_=[('m_channel',c.c_uint32),('m_value',c.c_int64),('m_valid',c.c_uint8)]
lib=c.CDLL(str(p/f'lib{name}.so'));abi_fn=getattr(lib,name+'_abi');abi_fn.restype=c.c_uint32;assert abi_fn()==abi
if abi==1:
 f=lib.invoice_total;f.argtypes=[c.c_int64,c.c_int64,c.POINTER(c.c_int64)];out=c.c_int64(7)
 assert f(12,75,c.byref(out))==0 and out.value==900
 out.value=7;assert f(2**63-1,2,c.byref(out))==1 and out.value==7
else:
 f=lib.sample_echo;f.argtypes=[c.POINTER(Sample),c.POINTER(Sample)];x=Sample(12,-17,1);out=Sample()
 assert c.sizeof(Sample)==24 and c.alignment(Sample)==8
 assert f(c.byref(x),c.byref(out))==0 and (out.m_channel,out.m_value,out.m_valid)==(12,-17,1)
 x.m_valid=2;assert f(c.byref(x),c.byref(out))==2 and (out.m_channel,out.m_value,out.m_valid)==(12,-17,1)
 if abi==3:
  f=lib.sample_many;f.argtypes=[c.POINTER(Sample),c.c_size_t,c.POINTER(Sample),c.c_size_t,c.POINTER(c.c_size_t)]
  inputs=(Sample*2)(Sample(1,2,1),Sample(3,4,0));written=c.c_size_t(9999)
  assert f(inputs,2,None,0,c.byref(written))==4 and written.value==2
  dest=(Sample*2)();assert f(inputs,2,dest,2,c.byref(written))==0 and written.value==2 and dest[1].m_value==4
print('PASS ABI',abi)
