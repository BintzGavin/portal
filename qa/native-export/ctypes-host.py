import ctypes as C, concurrent.futures,sys
lib=C.CDLL(sys.argv[1])
I=C.c_int64; U=C.c_uint8; Z=C.c_size_t; P=C.POINTER(U); IP=C.POINTER(I); ZP=C.POINTER(Z)
def bind(n,args,rt=C.c_int):
 f=getattr(lib,'portal_quote_'+n);f.argtypes=args;f.restype=rt;return f
abi=bind('abi',[],C.c_uint32)
err=bind('last_error',[],P);size=bind('error_size',[],Z)
ship=bind('shipment',[I,I,I,IP]);unit=bind('unit_price',[I,I,IP]);label=bind('pack_label',[P,Z,I,P,Z,ZP]);first=bind('first_byte',[P,Z,P])
def message():return C.string_at(err(),size())
def one():
 x=I(-9);assert ship(12,17,3,C.byref(x))==0 and x.value==207 and message()==b''
 x.value=-9;assert ship(-1,17,3,C.byref(x))==1 and x.value==-9 and message()==b'negative quote input'
 assert ship(2**63-1,2,0,C.byref(x))==1 and x.value==-9 and message()==b'i64 overflow'
 assert unit(7,0,C.byref(x))==3 and x.value==-9 and message()==b'invalid division'
 assert unit(7,2,C.byref(x))==0 and x.value==3 and message()==b''
 x.value=-9;assert unit(-2**63,-1,C.byref(x))==3 and x.value==-9
 assert ship(1,2,3,C.byref(x))==0 and x.value==5
 raw=(U*3)(65,0,255);out=(U*12)(*([204]*12));n=Z(999)
 assert label(raw,3,42,out,2,C.byref(n))==4 and n.value==6 and bytes(out)==bytes([204]*12)
 assert label(raw,3,42,None,0,C.byref(n))==4 and n.value==6
 assert label(raw,3,42,out,len(out),C.byref(n))==0 and n.value==6 and bytes(out[:6])==b'A\0\xff:42' and out[6]==204
 n.value=999;assert label(None,1,42,out,len(out),C.byref(n))==2 and n.value==999 and message()==b'invalid host argument'
 y=U(0);assert first((U*1)(255),1,C.byref(y))==0 and y.value==255
 y.value=55;assert first(None,0,C.byref(y))==1 and y.value==55 and message()==b'empty bytes'
 return 1
assert abi()==1
assert one()==1
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as p:
 assert sum(p.map(lambda _:one(),range(1000)))==1000
assert one()==1
print('Python ctypes checked failures, trap recovery, caller buffers and four host threads PASS')
