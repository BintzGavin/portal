"""Native non-retaining fixed-width text boundaries (no baseline copy needed)."""
import argparse,pathlib,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE = r'''
fn record_u(log:vec<i64>,mark:i64)->u64{push(log,mark);return 18446744073709551615u64;}
fn record_text(log:vec<i64>,mark:i64)->str{push(log,mark);return "18446744073709551615";}
fn echo(x:str)->str{return x;}
fn owned(x:u64)->str{arena{return u64_text(x);}}
fn main()->i64{
 let log:vec<i64>=vec_new<i64>();
 if !eq(u64_text(record_u(log,1)),record_text(log,2)){return 1;}
 if cmp(u64_text(record_u(log,3)),u64_text(record_u(log,4)))!=0{return 2;}
 if length(log)!=4||get(log,0)!=1||get(log,1)!=2||get(log,2)!=3||get(log,3)!=4{return 3;}
 if !eq(u8_text(255u8),"255")||!eq(i8_text(-128i8),"-128"){return 4;}
 if !eq(u16_text(65535u16),"65535")||!eq(i16_text(-32768i16),"-32768"){return 5;}
 if !eq(u32_text(4294967295u32),"4294967295")||!eq(i32_text(-2147483648i32),"-2147483648"){return 6;}
 if len(u64_text(18446744073709551615u64))!=20{return 7;}
 if byte(u64_text(18446744073709551615u64),19)!=53{return 8;}
 if find_byte(i32_text(-2147483648i32),0,11,45)!=0{return 9;}
 if !valid_utf8(u64_text(18446744073709551615u64)){return 10;}
 if value(parse_i64(i32_text(-2147483648i32)))!=-2147483648{return 11;}
 if is_ok(parse_i64(u64_text(18446744073709551615u64))){return 12;}
 if value(parse_f64(i8_text(-128i8)))!=-128.0{return 13;}
 if value(read_u16_le(u16_text(65535u16),0))!=13622{return 14;}
 if !eq(echo(u64_text(18446744073709551615u64)),"18446744073709551615"){return 15;}
 let saved:str=owned(18446744073709551615u64);
 let v:vec<str>=vec_new<str>();push(v,u32_text(4294967295u32));
 let b:buffer=buffer_new();
 for i in range(0,128){buffer_append(b,u8_text(value(try_u8(i))));buffer_clear(b);}
 if !eq(saved,"18446744073709551615")||!eq(get(v,0),"4294967295"){return 16;}
 buffer_append(b,i8_text(-128i8));buffer_append(b,u64_text(18446744073709551615u64));
 if !eq(buffer_value(b),"-12818446744073709551615"){return 17;}
 print(u64_text(18446744073709551615u64));eprint(i32_text(-2147483648i32));return 0;
}
'''
# Independently require the generic path for each width: four full-range
# unsigned and three signed extrema. A saved string, user call, vector store,
# slice or return must still allocate through the owning producer.
VALUES=[("u8","255u8","255"),("u16","65535u16","65535"),
        ("u32","4294967295u32","4294967295"),
        ("u64","18446744073709551615u64","18446744073709551615"),
        ("i8","-128i8","-128"),("i16","-32768i16","-32768"),
        ("i32","-2147483648i32","-2147483648")]
WANT="|".join(v for _,_,v in VALUES).encode()+b"|"
DIRECT="fn main()->i64{"+"".join(f'print({t}_text({x}));print("|");' for t,x,_ in VALUES)+"return 0;}"
OWNED="fn pass(s:str)->str{return s;}fn main()->i64{let v:vec<str>=vec_new<str>();"+"".join(
    f'push(v,pass({t}_text({x})));' for t,x,_ in VALUES)+\
    'for i in range(0,length(v)){print(get(v,i));print("|");}return 0;}'
def main():
    p=argparse.ArgumentParser()
    p.add_argument("portal",nargs="?",type=pathlib.Path,default=ROOT/"kit/compiler/bundle/bin/portal")
    p.add_argument("--cc",default="gcc")
    a=p.parse_args();portal=a.portal.resolve();lib=portal.parent.parent/"lib"
    modes=[("ordinary",[portal,"compiler"]),
           ("graph",[portal,"compiler","--edition","graph-v1"]),
           ("typed",[sys.executable,"-B",lib/"portal.py","--callables"])]
    def run(cmd,check=True):
        r=subprocess.run([str(x) for x in cmd],capture_output=True,timeout=120)
        if check:assert r.returncode==0,(cmd,r.returncode,r.stdout,r.stderr)
        return r
    with tempfile.TemporaryDirectory(prefix="portal-width-text-") as tmp:
        work=pathlib.Path(tmp);src=work/"main.portal";out=work/"app";src.write_text(SOURCE)
        for name,cmd in modes:
            c=run([*cmd,"emit-c",src]).stdout
            assert b"lt_unsigned_decimal_span(" in c and b"lt_decimal_span(" in c
            # Saved, returned, passed to user code and inserted strings still
            # use the owning producer. No borrowed scratch crosses a user call.
            assert c.count(b"lt_width_text_u(")>=3,(name,c)
            run([*cmd,"build",src,"--cc",a.cc,"-o",out])
            got=run([out]);assert got.stdout==b"18446744073709551615" and got.stderr==b"-2147483648",(name,got)
            for case,syntax in [("direct",DIRECT),("owned",OWNED)]:
                src.write_text(syntax)
                code=run([*cmd,"emit-c",src]).stdout
                if case=="direct":
                    assert b"lt_width_text_u(" not in code and b"lt_width_text_i(" not in code,(name,code)
                    # Four calls plus the unsigned span definition; three
                    # signed calls, whose helper is already in runtime_base.
                    assert code.count(b"lt_unsigned_decimal_span(")==5,(name,code)
                    assert code.count(b"lt_decimal_span(")==3,(name,code)
                else:
                    assert code.count(b"lt_width_text_u(")==4,(name,code)
                    assert code.count(b"lt_width_text_i(")==3,(name,code)
                    assert b"lt_unsigned_decimal_span(" not in code,(name,code)
                run([*cmd,"build",src,"--cc",a.cc,"-o",out]);actual=run([out])
                assert actual.stdout==WANT and actual.stderr==b"",(name,case,actual)
            src.write_text(SOURCE)
            print(name,"17 boundary groups and all seven direct/owned decimal paths passed")
if __name__=="__main__":main()
