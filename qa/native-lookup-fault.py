"""Native emitted-C finite bound key/encountered-value and no-mutation checks."""
import argparse,pathlib,re,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(*args):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==0,(args,r.stderr);return r.stdout
with tempfile.TemporaryDirectory()as td:
 w=pathlib.Path(td);s=w/'fixture.portal'
 s.write_text('record Row{key:f32;label:str;}fn main()->i64{let a:vec<Row>=vec_new<Row>();let p:i64=lower_bound(a,"key",1f32);let b:vec<f32>=vec_new<f32>();return upper_bound(b,1f32);}')
 c=run(P,'compiler','--edition','graph-v1','emit-c',s).decode()
 names=re.findall(r'static I (lt_bound_[0-9a-f]+)\(const ([^ ]+) \*p',c)
 assert len(names)==2,names
 record=next(n for n,t in names if t=='R_Row');scalar=next(n for n,t in names if t=='float')
 i=c.index('int main(int argc,char **argv)')
 body=r'''
static float values[3], prior[3];
static R_Row rows[3], prior_rows[3];
static void observed(void){if(memcmp(values,prior,sizeof values)||memcmp(rows,prior_rows,sizeof rows))_Exit(92);puts("unchanged");}
int main(int argc,char **argv){
 if(argc!=2)return 3;values[0]=0;values[1]=1;values[2]=2;
 rows[0].m_key=0;rows[1].m_key=1;rows[2].m_key=2;
 if(argv[1][0]=='2')values[1]=NAN;
 if(argv[1][0]=='4')rows[1].m_key=INFINITY;
 memcpy(prior,values,sizeof values);memcpy(prior_rows,rows,sizeof rows);atexit(observed);
 switch(argv[1][0]){
 case '1':SCALAR(values,3,NAN,false,true);break;
 case '2':SCALAR(values,3,1,false,true);break;
 case '3':RECORD(rows,3,INFINITY,false,false);break;
 case '4':RECORD(rows,3,1,false,false);break;
 }
 return 99;
}
'''.replace('SCALAR',scalar).replace('RECORD',record)
 src=w/'fault.c';src.write_text(c[:i]+body);exe=w/'out';run(a.cc,'-std=c11','-I',P.parent.parent/'lib',src,'-lm','-o',exe)
 for mode,err in [('1',b'nonfinite bound key'),('2',b'nonfinite bound element'),('3',b'nonfinite bound key'),('4',b'nonfinite bound element')]:
  r=subprocess.run([exe,mode],capture_output=True);assert r.returncode==1 and r.stdout==b'unchanged\n' and err in r.stderr,(mode,r.returncode,r.stdout,r.stderr)
 print('Four actual emitted-C nonfinite bound key/encountered element faults, unchanged input PASS')
