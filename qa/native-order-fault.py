"""Native emitted-C checks of finite validation and stable scratch failure."""
import argparse,pathlib,re,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('portal',type=pathlib.Path);p.add_argument('--cc',required=True);a=p.parse_args();P=a.portal.resolve()
def run(*args):
 r=subprocess.run(list(map(str,args)),capture_output=True,timeout=120);assert r.returncode==0,(args,r.stderr);return r.stdout
with tempfile.TemporaryDirectory() as td:
 w=pathlib.Path(td);s=w/'fixture.portal'
 s.write_text('record Row{key:f32;label:str;}fn main()->i64{let a:vec<Row>=vec_reuse<Row>();sort(a,"key");let b:vec<f32>=vec_new<f32>();sort(b);return 0;}')
 c=run(P,'compiler','--edition','graph-v1','emit-c',s).decode()
 name=re.search(r'static void (lt_order_field_[0-9a-f]+)\(',c)[1]
 # Keep the exact emitted helpers. Only fault allocation calls inside the
 # record helper and replace generated application entry with a test driver.
 i=c.index('static void '+name+'(');j=c.index('\n}',i)+2
 injection='static int fault,ncalls;static void *sort_test_malloc(size_t n){if(++ncalls==fault)return NULL;return malloc(n);}\n#define malloc sort_test_malloc\n'
 c=c[:i]+injection+c[i:j]+'\n#undef malloc\n'+c[j:]
 start=c.index('int main(int argc,char **argv)')
 driver=r'''
static R_Row rows[3], prior[3];
static LTCell a,b,cells_unused;
static LTCell *cells[3],*prior_cells[3];
static float numbers[3],before_numbers[3];
static void observed(void){
 if(memcmp(rows,prior,sizeof rows)||memcmp(cells,prior_cells,sizeof cells)||memcmp(numbers,before_numbers,sizeof numbers))_Exit(92);
 puts("unchanged");
}
int main(int argc,char **argv){
 if(argc!=2)return 3;
 rows[0].m_key=2.0f;rows[1].m_key=1.0f;rows[2].m_key=3.0f;
 cells[0]=&a;cells[1]=&b;cells[2]=&cells_unused;
 numbers[0]=2;numbers[1]=1;numbers[2]=3;
 if(argv[1][0]=='n')numbers[2]=NAN;
 if(argv[1][0]=='f')rows[2].m_key=NAN;
 memcpy(prior,rows,sizeof rows);memcpy(prior_cells,cells,sizeof cells);memcpy(before_numbers,numbers,sizeof numbers);
 atexit(observed);
 if(argv[1][0]=='n')lt_order_f32(numbers,3);
 else {if(argv[1][0]=='1'||argv[1][0]=='2')fault=argv[1][0]-'0';FIELD(rows,3,false,cells);}
 return 99;
}
'''.replace('FIELD',name)
 target=w/'fault.c';target.write_text(c[:start]+driver);exe=w/'fault'
 run(a.cc,'-std=c11','-I',P.parent.parent/'lib',target,'-lm','-o',exe)
 for mode,err in [('n',b'nonfinite f32 sort input'),('f',b'nonfinite record sort key'),('1',b'stable record sort scratch allocation failed'),('2',b'stable record sort scratch allocation failed')]:
  r=subprocess.run([exe,mode],capture_output=True);assert r.returncode==1 and r.stdout==b'unchanged\n' and err in r.stderr,(mode,r.returncode,r.stdout,r.stderr)
 print('Four native emitted-C faults: nonfinite scalar/record key, first/second scratch allocation fail before any record/cell mutation PASS')
