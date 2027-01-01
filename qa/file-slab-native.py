"""Lifecycle regression for immutable whole-file input storage."""
import argparse,os,pathlib,random,shutil,subprocess,sys,tempfile,threading
ROOT=pathlib.Path(__file__).resolve().parents[1]
FIX=ROOT/'qa/file-slab-fixtures'
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('portal',nargs='?',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal')
    p.add_argument('--cc',default='gcc')
    a=p.parse_args();portal=a.portal.resolve();lib=portal.parent.parent/'lib'
    def run(cmd,check=True):
        r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=90)
        if check:assert r.returncode==0,(cmd,r.returncode,r.stdout[:1000],r.stderr)
        return r
    with tempfile.TemporaryDirectory(prefix='portal-file-slab-') as tmp:
        w=pathlib.Path(tmp);r=random.Random(44017)
        sizes=[0,1,255,256,257,65535,65536,65537,131071,131072,131073,262144,262145,1048576,1048577,2097153]
        files=[]
        for i,n in enumerate(sizes):
            f=w/f'asset-{i:02}.bin';f.write_bytes(r.randbytes(n));files.append(f)
        # Default qualified immutable sharing and explicit portable-copy
        # fallback. Actual libc close then injected EOF exercises failure cleanup.
        for fallback in [False,True]:
            flags=['-DPORTAL_COPY_VALUES'] if fallback else []
            exe=w/('storage-copy' if fallback else 'storage')
            run([a.cc,'-std=c11','-O2','-I'+str(lib),'-DEXPECT_SHARED_READ='+str(int(not fallback)),*flags,FIX/'storage-control.c','-o',exe])
            short=w/('short-copy.bin' if fallback else 'short.bin');shutil.copyfile(files[7],short)
            result=run([exe,files[-1],files[0],w/'missing',w,short,*files])
            assert b'cleanup PASS' in result.stdout,result
        sample=files[13];data=sample.read_bytes()
        modes=[('ordinary',[portal,'compiler']),('graph',[portal,'compiler','--edition','graph-v1']),('typed',[sys.executable,'-B',lib/'portal.py','--callables'])]
        for mode,cmd in modes:
            src=w/'ownership.portal';shutil.copyfile(FIX/'ownership.portal',src)
            exe=w/('ownership-'+mode)
            run([*cmd,'build',src,'--cc',a.cc,'-o',exe]);assert run([exe,sample]).stdout==data+data[1:-1]
        # Direct trusted C borrowed span, after the input's arena unwinds.
        for name in ('span.c','span.h','span.portal'):shutil.copyfile(FIX/name,w/name)
        obj=w/'span.o';exe=w/'span'
        run([a.cc,'-c',w/'span.c','-o',obj])
        run([portal,'compiler','build',w/'span.portal','--cc',a.cc,'--local-header',w/'span.h','--local-object',obj,'-o',exe])
        assert run([exe,sample]).stdout==f'{sum(data)} {sum(data[1:-1])}'.encode()
        src=w/'read.portal';shutil.copyfile(FIX/'read.portal',src);exe=w/'read'
        run([portal,'compiler','build',src,'--cc',a.cc,'-o',exe])
        fifo=w/'pipe';os.mkfifo(fifo);payload=files[7].read_bytes()
        def feed():
            with fifo.open('wb',buffering=0) as f:
                for off in range(0,len(payload),1777):f.write(payload[off:off+1777])
        worker=threading.Thread(target=feed,daemon=True);worker.start()
        try:assert run([exe,fifo]).stdout==payload
        finally:worker.join(timeout=15);fifo.unlink();assert not worker.is_alive()
        assert run([exe,files[0]]).stdout==b''
        missing=run([exe,w/'not-present'],False);assert missing.returncode==1 and missing.stdout==b'cannot open input'
    print('immutable file slab: exact default/fallback ownership, 16 boundaries, close/read errors, snapshots, three frontends, trusted C span and FIFO PASS')
if __name__=='__main__':main()
