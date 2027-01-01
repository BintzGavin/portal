"""Region-pool storage for constructed immutable text: native lifecycle controls."""
import argparse,pathlib,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=r'''
fn transform(data:str)->str{
 arena{
  let parts:vec<str>=split(concat(concat("<",data),">"),"::");
  let joined:str=join(parts,"/");
  set(parts,0,"changed");
  let changed:str=replace_all(joined,"aa","bb");
  return concat(concat("(",changed),")");
 }
}
fn main()->i64{
 let data:str=read_file(arg(1));let saved:vec<str>=vec_new<str>();
 arena{
  let b:buffer=buffer_new();buffer_append(b,data);let stable:str=buffer_value(b);
  push(saved,transform(stable));push(saved,concat("",stable));
  buffer_clear(b);buffer_append(b,"new");
  if !eq(buffer_value(b),"new"){return 2;}
 }
 print(get(saved,0));print(get(saved,1));return 0;
}
'''
CONTROL=r'''
#include "runtime.h"
#include <assert.h>
int main(void){
 lt_thread_init();
 S root=lt_concat(lt_s("a",1),lt_s("b",1));
 assert(!lt_region->head && lt_region->strings && root.n==2 && !memcmp(root.p,"ab",2));
 StringChunk *outer=lt_root.strings;
 Region nested;lt_arena_begin(&nested);
 S direct=lt_concat(lt_s("c",1),lt_s("d",1));
 assert(nested.head && !nested.strings && !memcmp(direct.p,"cd",2));
 S copied=lt_copy_in(&nested,lt_s("a\0b",3));
 assert(nested.strings && copied.n==3);
 StringChunk *slab=nested.strings;
 S more=lt_concat(copied,direct);
 assert(nested.strings==slab && more.n==5 && !memcmp(more.p,"a\0bcd",5));
 S spans[]={copied,more,lt_s("",0)};
 S fused=lt_concat_many(spans,3,8);
 assert(nested.strings==slab && fused.n==8 && !memcmp(fused.p,"a\0ba\0bcd",8));
 unsigned char *big=lt_immutable_space(16385);
 assert(nested.strings==slab && nested.head && big);
 memset(big,0xa5,16385);
 assert(!memcmp(root.p,"ab",2) && !memcmp(direct.p,"cd",2));
 lt_arena_end(&nested);
 assert(lt_region==&lt_root && lt_root.strings==outer && !memcmp(root.p,"ab",2));
 lt_arena_end(&lt_root);lt_memory_audit();return 0;
}
'''
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('portal',nargs='?',type=pathlib.Path,default=ROOT/'kit/compiler/bundle/bin/portal');p.add_argument('--cc',default='gcc');a=p.parse_args()
 portal=a.portal.resolve();lib=portal.parent.parent/'lib'
 def run(cmd):
  r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=90)
  assert r.returncode==0,(cmd,r.returncode,r.stdout[:120],r.stderr)
  return r
 modes=[('ordinary',[portal,'compiler']),('graph',[portal,'compiler','--edition','graph-v1']),('typed',[sys.executable,'-B',lib/'portal.py','--callables'])]
 with tempfile.TemporaryDirectory(prefix='portal-immutable-span-') as tmp:
  w=pathlib.Path(tmp);src=w/'text.portal';src.write_text(SOURCE);control=w/'pool.c';control.write_text(CONTROL)
  run([a.cc,'-std=c11','-O2','-DLT_TRACK','-I'+str(lib),control,'-o',w/'pool'])
  assert b'tracked blocks=0 readers=0' in run([w/'pool']).stderr
  for mode,cmd in modes:
   exe=w/mode;run([*cmd,'build',src,'--cc',a.cc,'-o',exe])
   for n in (0,1,255,256,257,16380,16381,16382,16383,16384,16385,32769):
    payload=(b'aa::\x00::\xe6\x9d\xb1'*(n//9+1))[:n];data=w/'input';data.write_bytes(payload)
    expected=b'('+b'/'.join((b'<'+payload+b'>').split(b'::')).replace(b'aa',b'bb')+b')'+payload
    assert run([exe,data]).stdout==expected,(mode,n)
  for fallback in (False,True):
   c=w/'emitted.c';c.write_bytes(run([*modes[0][1],'emit-c',src]).stdout)
   exe=w/('copy' if fallback else 'share')
   run([a.cc,'-std=c11','-O2','-DLT_TRACK',*(['-DPORTAL_COPY_VALUES'] if fallback else []),'-I'+str(lib),c,'-o',exe,'-lm'])
   r=run([exe,data]);assert r.stdout==expected and b'tracked blocks=0 readers=0' in r.stderr
 print('immutable constructed text: actual pool control, native ordinary/typed/graph, 12 byte boundaries, copy fallback, region audit PASS')
if __name__=='__main__':main()
