import random,struct
def binary(n):
    return random.Random(915772).randbytes(n)
def block_archive(src,block):
    pieces=[src[i:i+block] for i in range(0,len(src),block)]
    return b'BLK1'+b''.join(struct.pack('<I',len(p))+p for p in pieces)+struct.pack('<Q',len(pieces))
def inventory(n):
    rows=[(b'A' if i%7 in (0,2,3) else b'R')+b'\tSKU-'+str(i%401).encode()+b'\t'+str((i*23)%1800-900).encode()+b'\n' for i in range(n)]
    src=b''.join(rows)
    accepted=[b'entry '+x[2:] for x in rows if x.startswith(b'A\t')]
    return src,b'inventory-v1\n'+b''.join(accepted)+b'count='+str(len(accepted)).encode()+b'\n',f'{len(accepted)}\n'.encode()
# Frozen A inputs 0,1,32767,32768,32769,1048579,8388613; block 4096/32768/1048576;
# B 0,1,200,4096,200000 rows (exact output and stdout), prior destination sentinel.
# All outputs byte identical. Whole-process timing, file I/O/fsync and memory
# include real work; record LT_TRACK allocation count and RSS separately.
# Negative invalid block, missing input, destination exists (stage no clobber),
# oversized inventory record (prior transaction file unchanged), write failure.
