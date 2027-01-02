import struct
def input_bytes(n):
    return bytes((i*37+(i>>5)*11+9)%256 for i in range(n))
def archive(src):
    return b'PAR1'+struct.pack('<QQ',len(src),sum(src)%2147483647)+src+b'END!'
def raster(src):
    assert len(src)>0 and len(src)%4==0
    pixels=bytes(y for x in src for y in (x,x,x))
    return struct.pack('<2sIHHI',b'BM',54+len(pixels),0,0,54)+struct.pack('<IiiHHIIiiII',40,4,len(src)//4,1,24,0,len(pixels),2835,2835,0,0)+pixels
# A input sizes 0,1,32767,32768,32769,1048583,8388611; verify exact bytes and digest.
# B input sizes 4,8,4096,32768,1048576; exact pixel and header bytes.
# B invalid 0,1,3,5,4097 must exit3 and no destination.
# Both missing input, destination exists with sentinel bytes -> no overwrite,
# output directory unsupported -> clean fail, no claim beyond Linux O_TMPFILE.
