"""Ordinary local fixed-width grouping and actual direct native nested-wrapper refusal."""
import argparse,pathlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve();cc=a.cc
def run(args,ok=True):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert (r.returncode==0)==ok,(args,r.returncode,r.stdout,r.stderr);return r
with tempfile.TemporaryDirectory(prefix='width-values-grouping-')as td:
 w=pathlib.Path(td);src=w/'group.portal';exe=w/'out'
 src.write_text('fn main()->i64{let k:vec<i64>=vec_new<i64>();let v:vec<u64>=vec_new<u64>();push(k,1);push(v,18446744073709551615u64);push(k,0);push(v,9223372036854775808u64);push(k,1);push(v,9007199254740993u64);let g:u64[][]=value(group_dense<u64>(3,k,v));if count_of<u64[]>(g)!=3{return 1;}let a:u64[]=value(item_at<u64[]>(g,0));let b:u64[]=value(item_at<u64[]>(g,1));let c:u64[]=value(item_at<u64[]>(g,2));if count_of<u64>(a)!=1||count_of<u64>(b)!=2||count_of<u64>(c)!=0{return 2;}if value(item_at<u64>(a,0))!=9223372036854775808u64||value(item_at<u64>(b,0))!=18446744073709551615u64||value(item_at<u64>(b,1))!=9007199254740993u64{return 3;}print(value(json_encode<u64[][]>(g)));return 0;}')
 for mode in ((),('--callables',),('--edition','graph-v1')):
  run([P,'compiler',*mode,'build',src,'--cc',cc,'-o',exe]);assert run([exe]).stdout==b'[[9223372036854775808],[18446744073709551615,9007199254740993],[]]'
 print('local group_dense<u64> nominal arrays stable order and exact nested JSON 3 modes PASS')
 h=w/'native.h';h.write_text('#include <stdint.h>\nstruct Wrapper{int64_t __g_state;uint16_t __g_payload;};struct Box{struct Wrapper value;};int probe(const struct Box*,uint16_t*);\n')
 c=w/'native.c';c.write_text('#include "native.h"\nint probe(const struct Box*x,uint16_t*out){*out=x->value.__g_payload;return 0;}\n')
 obj=w/'native.o';run([cc,'-c',c,'-o',obj]);src.write_text('extern "local" fn probe(x:Box)->result<u16>;record Box{value:u16?;}fn main()->i64{let x:Box=Box(present<u16>(7u16));let r:result<u16>=probe(x);return 0;}')
 r=run([P,'compiler','build',src,'--cc',cc,'--local-header',h,'--local-object',obj,'-o',exe],False)
 assert b'local C binding requires flat scalar POD record' in r.stderr,r.stderr
 print('actual C bridge rejects nominal record containing newly admitted wrapper')
