"""Native condition lowering must preserve semantics without spurious Clang warnings."""
import argparse
from pathlib import Path
import subprocess
import tempfile

SOURCE = r'''
fn f(v:vec<i64>,tag:i64)->i64{push(v,tag);return tag;}
fn main()->i64{
 let marks:vec<i64>=vec_new<i64>();
 if f(marks,1)==f(marks,2){return 31;}else{print("distinct\n");}
 if f(marks,3)!=f(marks,3){return 32;}else{print("same\n");}
 if -0f32==0f32{print("zero\n");}else{return 33;}
 if 255u8==255u8{print("byte\n");}else{return 34;}
 if false&&f(marks,9)==0{return 35;}
 if true||f(marks,10)==0{print("short\n");}
 if length(marks)!=4{return 36;}
 print(format("{} {} {} {}\n",get(marks,0),get(marks,1),get(marks,2),get(marks,3)));
 return 0;
}
'''
EXPECTED=b'distinct\nsame\nzero\nbyte\nshort\n1 2 3 3\n'
def run(args,cwd):
    p=subprocess.run([str(a) for a in args],cwd=cwd,capture_output=True,timeout=180)
    assert p.returncode==0,(args,p.returncode,p.stdout,p.stderr)
    assert b'parentheses-equality' not in p.stderr,p.stderr
    return p.stdout
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('portal',type=Path);p.add_argument('--cc',required=True)
    a=p.parse_args();portal=a.portal.resolve()
    with tempfile.TemporaryDirectory(prefix='portal-condition-') as t:
        root=Path(t);src=root/'condition.portal';src.write_text(SOURCE)
        for idx,mode in enumerate(((),('--edition','graph-v1'),('--callables',))):
            exe=root/f'condition-{idx}'
            run([portal,'compiler',*mode,'build',src,'--cc',a.cc,'-o',exe],root)
            assert run([exe],root)==EXPECTED
    print('3 native condition modes passed: exact side-effect ordering, no equality warning')
if __name__=='__main__':main()
