import pathlib,sys,subprocess,tempfile,json,os,importlib.util,ssl,threading,time
P=pathlib.Path
a=P(sys.argv[1]).resolve();direct=P(sys.argv[2]).resolve()
spec=importlib.util.spec_from_file_location('fixture',direct.parent.parent/'qa/https-client.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
cmd=mod.cmd
with tempfile.TemporaryDirectory(prefix='portal-graph-https-') as td:
 w=P(td)
 (w/'https.h').write_text((direct/'https.h').read_text()+'''
struct graph_reply;
int graph_request(const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,const unsigned char *,size_t,int64_t,int64_t,struct graph_reply **);
void graph_drop(struct graph_reply *);
int graph_status(struct graph_reply *,int64_t *);
int graph_code(struct graph_reply *,int64_t *);
int graph_headers(struct graph_reply *,int64_t *);
int graph_body(struct graph_reply *,int64_t *);
int graph_limited(struct graph_reply *,bool *);
int graph_wire(struct graph_reply *,unsigned char *,size_t,size_t *);
''')
 (w/'https.c').write_text((direct/'https.c').read_text()+'''
struct graph_reply {struct HttpsReply meta;size_t n;unsigned char wire[65536];};
int graph_request(const unsigned char*m,size_t mn,const unsigned char*u,size_t un,const unsigned char*h,size_t hn,const unsigned char*b,size_t bn,const unsigned char*ca,size_t cn,int64_t timeout,int64_t cap,struct graph_reply**out){
  *out=NULL;struct graph_reply*r=calloc(1,sizeof *r);if(!r)return 1;
  if(https_request(m,mn,u,un,h,hn,b,bn,ca,cn,timeout,cap,r->wire,sizeof r->wire,&r->n,&r->meta)){free(r);return 1;}*out=r;return 0;
}
void graph_drop(struct graph_reply*r){free(r);}
int graph_status(struct graph_reply*r,int64_t*out){*out=r->meta.status;return 0;}
int graph_code(struct graph_reply*r,int64_t*out){*out=r->meta.transport_code;return 0;}
int graph_headers(struct graph_reply*r,int64_t*out){*out=r->meta.header_bytes;return 0;}
int graph_body(struct graph_reply*r,int64_t*out){*out=r->meta.body_bytes;return 0;}
int graph_limited(struct graph_reply*r,bool*out){*out=r->meta.output_limited;return 0;}
int graph_wire(struct graph_reply*r,unsigned char*out,size_t cap,size_t*written){if(r->n>cap)return 1;memcpy(out,r->wire,r->n);*written=r->n;return 0;}
''')
 (w/'main.portal').write_text('''
extern "local" fn graph_request(method:str,url:str,headers:str,body:str,ca:str,timeout_ms:i64,max_body:i64)->result<NativeHttps>;
extern "local" fn graph_status(h:NativeHttps)->result<i64>;
extern "local" fn graph_code(h:NativeHttps)->result<i64>;
extern "local" fn graph_headers(h:NativeHttps)->result<i64>;
extern "local" fn graph_body(h:NativeHttps)->result<i64>;
extern "local" fn graph_limited(h:NativeHttps)->result<bool>;
extern "local" fn graph_wire(h:NativeHttps)->result<str>;
fn execute()->result<i64>{
 arena{
  let h:NativeHttps=graph_request(arg(1),arg(2),try_read_file(arg(3))?,try_read_file(arg(4))?,arg(5),parse_i64(arg(6))?,parse_i64(arg(7))?)?;
  print_i64(graph_status(h)?);print(" ");let code:i64=graph_code(h)?;print_i64(code);print(" ");
  print_i64(graph_headers(h)?);print(" ");print_i64(graph_body(h)?);print(" ");
  if graph_limited(h)?{print("1\\n");}else{print("0\\n");}
  print(graph_wire(h)?);if code!=0{return ok<i64>(3);}
 }
 return ok<i64>(0);
}
fn main()->i64{let r:result<i64>=execute();if !is_ok(r){print(error(r));print("\\n");return 2;}return value(r);}
''')
 syms={'graph_request':{'parameters':['str']*5+['i64']*2,'result':'result<NativeHttps>'}}
 for n,t in [('status','i64'),('code','i64'),('headers','i64'),('body','i64'),('limited','bool'),('wire','str')]:syms['graph_'+n]={'parameters':['NativeHttps'],'result':'result<'+t+'>'}
 (w/'spec.json').write_text(json.dumps({'format':1,'linkage':'shared','bindings':[{'scope':'project','package_sha256':None,'source':'https.c','header':'https.h','pkg_config':[{'name':'libcurl','version':cmd(['pkg-config','--modversion','libcurl']).stdout.decode().strip()}],'objects':[],'defines':[],'resources':{'NativeHttps':{'tag':'graph_reply','drop':'graph_drop'}},'symbols':syms}]}))
 cmd([a,'native','prepare','--project',w,'--spec','spec.json','--out','prepared'])
 cmd([a,'native','verify','--project',w,'--receipt','prepared/receipt.json'])
 cmd([a,'compiler','--edition','graph-v1','build',w/'main.portal','--source-root',w,'--native-receipt','prepared/receipt.json','-o',w/'app'])
 cmd(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Portal disposable CA','-keyout',w/'ca.key','-out',w/'ca.pem','-addext','basicConstraints=critical,CA:TRUE'])
 cmd(['openssl','req','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout',w/'leaf.key','-out',w/'leaf.csr'])
 (w/'leaf.ext').write_text('subjectAltName=DNS:localhost\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n')
 cmd(['openssl','x509','-req','-in',w/'leaf.csr','-CA',w/'ca.pem','-CAkey',w/'ca.key','-CAcreateserial','-days','1','-extfile',w/'leaf.ext','-out',w/'leaf.pem'])
 peer=mod.http.server.ThreadingHTTPServer(('127.0.0.1',0),mod.Peer);peer.paths=[];peer.posts=[]
 tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_2;tls.load_cert_chain(w/'leaf.pem',w/'leaf.key');peer.socket=tls.wrap_socket(peer.socket,server_side=True)
 worker=threading.Thread(target=peer.serve_forever,daemon=True);worker.start();base=f'https://localhost:{peer.server_port}'
 env={**os.environ,'HTTPS_PROXY':'http://127.0.0.1:1','https_proxy':'http://127.0.0.1:1','ALL_PROXY':'http://127.0.0.1:1','all_proxy':'http://127.0.0.1:1','NO_PROXY':'','no_proxy':''}
 def call(path,method='GET',headers=b'',body=b'',ca=None,timeout=2000,cap=4096,expect=0,url=None):
  (w/'headers').write_bytes(headers);(w/'body').write_bytes(body);start=time.monotonic()
  z=subprocess.run([w/'app',method,url or base+path,w/'headers',w/'body',str(w/'ca.pem') if ca is None else ca,str(timeout),str(cap)],capture_output=True,env=env,timeout=8)
  assert z.returncode==expect,(path,z.returncode,z.stdout,z.stderr)
  if expect==2:return z.stdout
  meta,wire=z.stdout.split(b'\n',1);status,code,hn,bn,limit=map(int,meta.split());assert len(wire)==hn+bn
  if code:assert status==hn==bn==0 and wire==b''
  return status,code,wire[:hn],wire[hn:],limit,(time.monotonic()-start)*1000
 try:
  r=call('/json');assert r[:2]==(200,0) and r[3]==b'{"rows":[3,7]}'
  sample=b'a\x00\xffb\r\n';r=call('/upload','POST',b'Authorization: Bearer disposable-test\nContent-Type: application/octet-stream',sample)
  assert r[:2]==(201,0) and r[3]==sample and peer.posts==[('/upload','Bearer disposable-test','application/octet-stream',sample)]
  r=call('/status');assert r[:2]==(404,0) and r[3]==b'not found'
  r=call('/chunked');assert r[:2]==(200,0) and r[3]==b'A\x00B\xffC'
  r=call('/redirect');assert r[:2]==(302,0) and '/target' not in peer.paths
  assert call('/oversize',cap=128,expect=3)[4]==1
  assert call('/header-limit',expect=3)[4]==1
  r=call('/slow',timeout=80,expect=3);assert r[1]==28 and 45<=r[5]<2000
  assert call('/json',ca='',expect=3)[1]==60
  assert call('/json',url=f'https://127.0.0.1:{peer.server_port}/json',expect=3)[1]==60
  before=list(peer.paths)
  for kwargs in [dict(url=f'http://localhost:{peer.server_port}/json'),dict(headers=b'Host: other'),dict(method='get')]:
   assert b'native open failed' in call('/json',expect=2,**kwargs)
  assert peer.paths==before
  print('actual graph-v1 prepared shared opaque lexical HTTPS: TLS GET/POST binary, 404, chunked, redirect/proxy disabled, output caps, deadline, unknown CA and hostname refusal, three predispatch controls PASS; app bytes',(w/'app').stat().st_size,flush=True)
 finally:peer.shutdown();peer.server_close();worker.join(5)
