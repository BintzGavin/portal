import gzip,random,struct,zlib
def binary(n,kind):
    if kind=='repeated':
        p=b'route:47|station:HQ|reading:23\n';return (p*(n//len(p)+1))[:n]
    return random.Random(607317).randbytes(n)
def telemetry(n,final_lf=True):
    rows=[(b'A' if i%7 in (0,2,3) else b'R')+b'\tstation-'+str(i%97).encode()+b'\t'+str((i*23)%1800-900).encode()+b'\n' for i in range(n)]
    if rows and not final_lf:rows[-1]=rows[-1][:-1]
    return b''.join(rows)
def export(src):
    return b'station\tvalue\n'+b''.join(line[2:] for line in src.splitlines(keepends=True) if line.startswith(b'A\t'))
def verify(gz,expected):
    decoder=zlib.decompressobj(wbits=16+zlib.MAX_WBITS)
    data=decoder.decompress(gz)+decoder.flush()
    assert decoder.eof and not decoder.unused_data and data==expected
    assert gzip.decompress(gz)==expected
    assert gz[:3]==b'\x1f\x8b\x08' and gz[3]==0 and gz[4:8]==b'\0'*4 and gz[9]==255
    assert struct.unpack('<II',gz[-8:])==(zlib.crc32(expected),len(expected)&0xffffffff)
# Frozen A sizes 0,1,32767,32768,32769,1048579,8388613, alternatives random/repeated;
# chunk counts 1 (small inputs only), 16384,32768,1048576, levels -1,0,1,6,9.
# B telemetry 0,1,200,4096,200000 rows; optional final LF. Test malformed oversized line.
# Verify exact independent decompression and single-member CRC/size; no mandate same
# compressed bytes across zlib versions/fragmentation. Existing destination sentinel,
# missing input, invalid level and invalid chunk -> no new partial destination.
