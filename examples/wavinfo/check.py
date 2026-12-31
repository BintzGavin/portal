"""Independent stdlib wave oracle and binary-container rejection tests."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import wave

EXE = Path(sys.argv[1] if len(sys.argv)>1 else ".portal/bin/wavinfo").resolve()
def chunk(tag, content):
    return tag + struct.pack("<I", len(content)) + content + b"\0" * (len(content)%2)
def container(*parts):
    body = b"WAVE" + b"".join(parts)
    return b"RIFF" + struct.pack("<I",len(body)) + body
def pcm(channels=2, rate=44100, width=2, code=1, align=None, byte_rate=None):
    align = channels*width if align is None else align
    return chunk(b"fmt ",struct.pack("<HHIIHH",code,channels,rate,rate*align if byte_rate is None else byte_rate,align,width*8))
def run(path, valid=True):
    before=time.perf_counter()
    p=subprocess.run([EXE,path],capture_output=True,timeout=10)
    elapsed=(time.perf_counter()-before)*1000
    assert p.returncode==(0 if valid else 2),(path.name,p.returncode,p.stdout,p.stderr)
    if valid:return json.loads(p.stdout),elapsed
def expected(path, count):
    with wave.open(str(path),"rb") as f:
        return dict(channels=f.getnchannels(),sample_rate=f.getframerate(),
                    bits_per_sample=8*f.getsampwidth(),frames=f.getnframes(),
                    data_bytes=f.getnframes()*f.getnchannels()*f.getsampwidth(),chunks=count)
def main():
    checks=0
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        for ch in (1,2,6):
            for width in (1,2,3,4):
                for frames in (0,17,1000):
                    path=root/f"pcm-{ch}-{width}-{frames}.wav"
                    with wave.open(str(path),"wb") as f:
                        f.setnchannels(ch);f.setsampwidth(width);f.setframerate(48000)
                        f.writeframes(bytes(ch*width*frames))
                    # Python wave omits the RIFF pad for an odd data size; strict RIFF requires it.
                    b=path.read_bytes()
                    if len(b)%2:
                        path.write_bytes(b[:4]+struct.pack("<I",len(b)-7)+b[8:]+b"\0")
                    actual,_=run(path);assert actual==expected(path,2),(path,actual,expected(path,2));checks+=1
        valid=root/"unknown-chunks.wav"
        valid.write_bytes(container(chunk(b"JUNK",b"abc"),pcm(),chunk(b"LIST",b"INFO"),chunk(b"data",b"\0"*32),chunk(b"JUNK",b"x")))
        actual,_=run(valid);assert actual==expected(valid,5);checks+=1
        base=container(pcm(),chunk(b"data",b"\0"*32))
        bad={
            "wrong-magic":b"RF64"+base[4:],"short-header":base[:10],"truncated":base[:-1],
            "trailing":base+b"x","missing-fmt":container(chunk(b"data",b"\0"*8)),
            "missing-data":container(pcm()),"duplicate-fmt":container(pcm(),pcm(),chunk(b"data",b"")),
            "duplicate-data":container(pcm(),chunk(b"data",b""),chunk(b"data",b"")),
            "data-before-fmt":container(chunk(b"data",b""),pcm()),
            "invalid-format":container(pcm(code=3),chunk(b"data",b"")),
            "zero-channels":container(pcm(channels=0),chunk(b"data",b"")),
            "zero-rate":container(pcm(rate=0),chunk(b"data",b"")),
            "bad-bits":container(pcm(width=5),chunk(b"data",b"")),
            "alignment":container(pcm(align=3),chunk(b"data",b"")),
            "bad-rate":container(pcm(byte_rate=1),chunk(b"data",b"")),
            "partial-frame":container(pcm(),chunk(b"data",b"abc")),
            "chunk-overrun":base[:40]+struct.pack("<I",0xffffffff)+base[44:],
            "missing-pad":container(pcm(channels=1,width=1),chunk(b"data",b"1"))[:-1],
            "incomplete-chunk":container(pcm(),b"AB"),
        }
        for name,b in bad.items():
            p=root/(name+".wav");p.write_bytes(b);run(p,False);checks+=1
        run(root/"missing.wav",False);checks+=1
        # The payload is a sparse hole; inspect metadata without reading a 1 GiB PCM payload.
        size=1<<30; p=root/"sparse-1g.wav"
        with p.open("wb") as f:
            f.write(b"RIFF"+struct.pack("<I",36+size)+b"WAVE"+pcm()+b"data"+struct.pack("<I",size))
            f.truncate(44+size)
        actual,ms=run(p)
        assert actual==expected(p,2)
        assert actual["data_bytes"]==size
        checks+=1
        print(f"{checks} checks passed; 1 GiB sparse PCM metadata {ms:.2f} ms (process-inclusive).")
if __name__=="__main__":main()
