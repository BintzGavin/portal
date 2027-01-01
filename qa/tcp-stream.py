"""Run the source-only TCP adapter against independent Python loopback peers."""
import argparse, pathlib, random, shutil, socket, subprocess, tempfile, threading, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
EX=ROOT/"examples/tcp-stream"
def checked(argv,**kw):
    p=subprocess.run(argv,capture_output=True,timeout=15,**kw)
    assert p.returncode==0,(argv,p.stdout,p.stderr)
    return p
def read_exact(s,n):
    out=bytearray()
    while len(out)<n:
        got=s.recv(min(8192,n-len(out)))
        if not got:raise AssertionError("premature EOF")
        out.extend(got)
    return bytes(out)
def listener(host,rcvbuf=None):
    s=socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET,socket.SOCK_STREAM)
    if rcvbuf is not None:s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,rcvbuf)
    s.bind((host,0));s.listen(8);s.settimeout(6)
    return s
def peers(s,fun):
    errors=[]
    def task():
        try:fun(s)
        except BaseException as e:errors.append(e)
        finally:s.close()
    t=threading.Thread(target=task,daemon=True);t.start()
    def join():
        t.join(8);assert not t.is_alive(),"peer stalled";assert not errors,errors
    return join
def popen(argv):
    return subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
def finish(p,timeout=8):
    out,err=p.communicate(timeout=timeout);assert p.returncode==0,(out,err);return out
def cases(app,probe,cprobe,w,host):
    rng=random.Random(6328)
    payloads=[b"", b"alpha\x00\xff\r\n",rng.randbytes(393217)]
    # Portal server consumes independent Python request frames, including multi-chunk bytes.
    p=popen([app,"server",host,"0",str(len(payloads))])
    try:
        port=int(p.stdout.readline())
        for payload in payloads:
            with socket.create_connection((host,port),timeout=4) as c:
                for pos in range(0,len(payload),32771):
                    segment=payload[pos:pos+32771]
                    c.sendall(segment);assert read_exact(c,len(segment))==segment
                c.shutdown(socket.SHUT_WR);assert c.recv(1)==b""
        assert finish(p)==b""
    finally:
        if p.poll() is None:p.kill();p.communicate()
    # Portal client talks to a deliberately fragmented independent Python echo server.
    for i,payload in enumerate(payloads):
        data=w/f"data-{i}";data.write_bytes(payload);s=listener(host);port=s.getsockname()[1]
        def echo(s):
            with s.accept()[0] as c:
                c.settimeout(5)
                observed=bytearray()
                while True:
                    part=c.recv(317)
                    if not part:break
                    observed.extend(part)
                    for j in range(0,len(part),43):c.sendall(part[j:j+43])
                assert bytes(observed)==payload
        join=peers(s,echo)
        r=checked([app,"client",host,str(port),data]);assert r.stdout==payload,(len(r.stdout),len(payload))
        join()
    # A controlled single-byte read followed by a silent peer. Validate error and EOF distinction.
    s=listener(host);port=s.getsockname()[1];data=w/"large";data.write_bytes(b"x"*65537)
    def quiet(s):
        with s.accept()[0] as c:
            c.settimeout(4);c.sendall(b"X");assert c.recv(1)==b""
    join=peers(s,quiet);start=time.monotonic()
    r=checked([probe,"bad",host,str(port),data]);elapsed=(time.monotonic()-start)*1000
    assert r.stdout==b"1\ntimeout\n" and 65<=elapsed<2000,(r.stdout,elapsed)
    join()
    # Timeout on accept, busy accept refusal, EOF, explicit idempotent peer close, accept again.
    p=popen([probe,"listener",host])
    try:
        port=int(p.stdout.readline());start=time.monotonic()
        assert p.stdout.readline()==b"timeout\n"; accept_ms=(time.monotonic()-start)*1000
        with socket.create_connection((host,port),timeout=4) as first:
            first.shutdown(socket.SHUT_WR);assert first.recv(1)==b""
        assert p.stdout.readline()==b"peer closed\n"
        with socket.create_connection((host,port),timeout=4) as second:
            second.sendall(b"Z");assert p.stdout.readline()==b"arena ended\n";assert second.recv(1)==b""
        assert finish(p)==b""
    finally:
        if p.poll() is None:p.kill();p.communicate()
    # Every arena exits before the next connection, so peer receives EOF eight times
    # before process exit. This demonstrates lexical destructor, not just kernel exit cleanup.
    s=listener(host);port=s.getsockname()[1]
    p=subprocess.Popen([probe,"drop",host,str(port)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for _ in range(8):
            with s.accept()[0] as c:
                c.settimeout(4);assert read_exact(c,1)==b"X";assert c.recv(1)==b""
                assert p.poll() is None
            p.stdin.write(b"x\n");p.stdin.flush()
        assert finish(p)==b""
    finally:
        if p.poll() is None:p.kill();p.communicate()
        s.close()
    # Force genuine backpressure without reading. Native write returns partial counts when
    # kernel accepts less than 65536; no exact count is portable across kernel configurations.
    s=listener(host,4096);port=s.getsockname()[1];data=w/"pressure";data.write_bytes(b"X"*65536)
    p=popen([probe,"pressure",host,str(port),data]);c=None
    try:
        c=s.accept()[0];start=time.monotonic();output=finish(p);pressure_ms=(time.monotonic()-start)*1000
        count,partials,stop=output.decode().split()
        assert int(count)>0 and stop=="timeout" and int(count)<=16777216,output
    finally:
        if p.poll() is None:p.kill();p.communicate()
        if c:c.close()
        s.close()
    # Test-only direct C adapter call lowers SO_SNDBUF to force a real short
    # write; verify independently that exactly the reported prefix arrives.
    s=listener(host,4096);port=s.getsockname()[1]
    p=popen([cprobe,host,str(port)]);c=None
    try:
        c=s.accept()[0];count_short=int(finish(p))
        assert 0<count_short<65536
        assert read_exact(c,count_short)==b"\xa5"*count_short and c.recv(1)==b""
    finally:
        if p.poll() is None:p.kill();p.communicate()
        if c:c.close()
        s.close()
    # Invalid addresses, ports and deadlines do not open an external route.
    for mode,addr,port,arg in [
      ("invalid","localhost",1234,100),("invalid","127.0.0.1bad",1234,100),
      ("invalid",host,0,100),("invalid",host,-1,100),("invalid",host,65536,100),
      ("invalid",host,1234,0),("invalid",host,1234,60001),
      ("invalid-listen",host,-1,10),("invalid-listen",host,65536,10),
      ("invalid-listen",host,0,0),("invalid-listen",host,0,129),
      ("invalid-listen","localhost",0,10)]:
        r=subprocess.run([probe,mode,addr,str(port),str(arg)],capture_output=True,timeout=3)
        assert r.returncode==1 and b"native open failed" in r.stdout,(mode,addr,port,arg,r.stdout,r.stderr)
    # Reserved local address with no listening socket: native connection is refused
    # by the OS, independently of parser/domain validation.
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET,socket.SOCK_STREAM) as held:
        held.bind((host,0));held_port=held.getsockname()[1]
        failed=subprocess.run([app,"client",host,str(held_port),data],capture_output=True,timeout=3)
        assert failed.returncode==1 and failed.stdout==b"" and b"native open failed" in failed.stderr,(failed.stdout,failed.stderr)
        for mode in ("invalid","invalid-listen"):
            r=subprocess.run([probe,mode,host,str(held_port),"100"],capture_output=True,timeout=3)
            assert r.returncode==1 and b"native open failed" in r.stdout,(mode,r.stdout,r.stderr)
    print(host, "six cross-peer exact transfers",sum(map(len,payloads))*2,"bytes; read partial=1; read timeout wall_ms=",round(elapsed,1),"accept timeout wall_ms=",round(accept_ms,1),"pressure bytes=",count,"partial writes=",partials,"direct C forced short write bytes=",count_short,"pressure wall_ms=",round(pressure_ms,1),"; close/EOF/8 arena drops/12 invalid inputs/2 OS refusals PASS",flush=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--portal",type=pathlib.Path,default=ROOT/"kit/compiler/bundle/bin/portal");a=ap.parse_args();p=a.portal.resolve()
    print(checked([p,"--version","--json"]).stdout.decode().strip(),flush=True)
    with tempfile.TemporaryDirectory(prefix="portal-tcp-") as td:
        w=pathlib.Path(td)
        for n in ("tcp.c","tcp.h","tcp.portal","app.portal","probe.portal","probe-c.c","native-spec.json"):shutil.copyfile(EX/n,w/n)
        for n in ("app","probe"):
            (w/f"{n}.main.portal").write_bytes((w/"tcp.portal").read_bytes()+(w/f"{n}.portal").read_bytes())
        checked([p,"native","prepare","--project",w,"--spec","native-spec.json","--out","prepared"],cwd=w)
        for n in ("app","probe"):
            checked([p,"compiler","--edition","graph-v1","build",w/f"{n}.main.portal","--source-root",w,"--native-receipt","prepared/receipt.json","-o",w/n],cwd=w)
        checked(["gcc","-std=c11","-Wall","-Wextra","-Werror","-O2",w/"probe-c.c","-o",w/"cprobe"],cwd=w)
        print("native graph binaries bytes:",(w/"app").stat().st_size,(w/"probe").stat().st_size,flush=True)
        cases(w/"app",w/"probe",w/"cprobe",w,"127.0.0.1")
        try: s=listener("::1")
        except OSError as exc: print("IPv6 loopback unavailable:",exc)
        else: s.close();cases(w/"app",w/"probe",w/"cprobe",w,"::1")
        # ABI scope: ordinary function cannot return the opaque owner, even with exact constructor.
        (w/"rejected.portal").write_bytes((w/"tcp.portal").read_bytes()+b'fn leak()->result<NativeTcp>{arena{let c:NativeTcp=tcp_connect("127.0.0.1",1,100)?;return ok<NativeTcp>(c);}} fn main()->i64{return 0;}')
        r=subprocess.run([p,"compiler","--edition","graph-v1","check",w/"rejected.portal","--source-root",w,"--native-receipt","prepared/receipt.json"],cwd=w,capture_output=True,timeout=8)
        assert r.returncode!=0 and b"opaque resource" in r.stderr,(r.stdout,r.stderr)
        print("opaque escape compile refusal PASS",flush=True)
if __name__=="__main__":main()
