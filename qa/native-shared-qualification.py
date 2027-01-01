"""Real installed GNU prepared shared route; explicit unsupported CC guard."""
import argparse,ctypes,importlib.util,json,os,pathlib,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("native_fixture",ROOT/"qa/native-shared-prepared.py")
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
OVERRIDES=('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT','LIBRARY_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("portal",type=pathlib.Path);p.add_argument("--cc",required=True);a=p.parse_args();portal=a.portal.resolve()
 # This capability only supports the real installed GNU driver. The outer
 # general Clang profile may need loader overrides for its private driver.
 # Use a clean child environment for this explicit GNU-only test, and
 # independently prove that a nonempty override is rejected by the SDK.
 env={k:v for k,v in os.environ.items() if k not in OVERRIDES}
 def call(argv,cwd=None,ok=True,extra=None):
  r=subprocess.run([str(x) for x in argv],cwd=cwd,env=env if extra is None else {**env,**extra},capture_output=True,timeout=180)
  assert (r.returncode==0)==ok,(argv,r.returncode,r.stdout[:1000],r.stderr[:1000]);return r
 def prepared(d,package,shared):
  d.mkdir();fixture.fixture(d,package,shared)
  call([portal,"native","prepare","--project",d,"--spec","spec.json","--out","prepared"],d)
  call([portal,"native","verify","--project",d,"--receipt","prepared/receipt.json"],d)
  return json.loads((d/"prepared/native-lock.json").read_text())
 def cmd(d,op="build",cc="/usr/bin/gcc"):
  return [portal,"compiler","--edition","graph-v1",op,d/"main.portal","--source-root",d,"--native-receipt","prepared/receipt.json","--cc",cc]+(["-o",d/"app"] if op=="build" else [])
 with tempfile.TemporaryDirectory(prefix="portal-native-shared-qualification-") as tmp:
  w=pathlib.Path(tmp);d=w/"curl"
  m=prepared(d,"libcurl",True);assert m["format"]==3
  entries=m["bindings"][0]["shared"];receipt=json.loads((d/"prepared/receipt.json").read_text())
  assert len(entries)>1 and receipt["bindings"][0]["shared"]==entries and not receipt["bindings"][0]["static_archives"]
  pins={r["path"]:r["sha256"] for r in receipt["bindings"][0]["input_files"] if r["scope"]=="system"}
  for x in entries:assert pins[x["path"]]==x["sha256"]==fixture.digest(pathlib.Path(x["path"]))
  call(cmd(d,"check"),d);call(cmd(d),d)
  cl=ctypes.CDLL("libcurl.so.4");cl.curl_version.restype=ctypes.c_char_p
  assert call([d/"app"],d).stdout==cl.curl_version()+b"\n"
  dyn=call(["readelf","-d",d/"app"]).stdout;assert b"libcurl.so.4" in dyn and b"RPATH" not in dyn and b"RUNPATH" not in dyn
  old=fixture.digest(d/"app")
  r=call(cmd(d)+["--incremental-dir",d/"objects"],d,False);assert b"prepared shared supports monolithic" in r.stderr and fixture.digest(d/"app")==old
  r=call(cmd(d),d,False,extra={"CPATH":str(w/"absent")});assert b"reject linker/compiler/loader override environment" in r.stderr and fixture.digest(d/"app")==old
  if pathlib.Path(a.cc).name not in ("gcc","x86_64-linux-gnu-gcc-14"):
   r=call(cmd(d,cc=a.cc),d,False)
   assert b"shared native pilot supports installed GCC" in r.stderr and fixture.digest(d/"app")==old
   print("general profile non-GCC prepared shared build explicitly refused; previous ELF intact",flush=True)
  for f in (d/"version.c",d/"prepared/native-lock.json"):
   original=f.read_bytes();f.write_bytes(original+b"\n")
   if original.endswith(b"\n"):f.write_bytes(original+b"\n ")
   r=call(cmd(d),d,False);assert b"dependency drift" in r.stderr and fixture.digest(d/"app")==old,(f,r.stderr)
   f.write_bytes(original)
  call(cmd(d),d);assert call([d/"app"],d).stdout==cl.curl_version()+b"\n"
  z=w/"zlib";m=prepared(z,"zlib",False);assert m["format"]==1 and "shared" not in m["bindings"][0]
  call(cmd(z),z);zl=ctypes.CDLL("libz.so.1");zl.zlibVersion.restype=ctypes.c_char_p
  assert call([z/"app"],z).stdout==zl.zlibVersion()+b"\n"
  assert b"libz.so" not in call(["readelf","-d",z/"app"]).stdout
  print("GNU prepared shared curl receipt/closure/native output, source and lock drift, override/refusal, static zlib PASS",flush=True)
 for script,args in [(ROOT/"qa/shared-mixed.py",["--portal",portal]),(ROOT/"qa/prepared-graph-https.py",[portal,ROOT/"examples/https-client"])]:
  r=call([sys.executable,"-B",script,*args]);print(r.stdout.decode(),end="",flush=True)
 print("GNU-only prepared shared qualification PASS",flush=True)
if __name__=="__main__":main()
