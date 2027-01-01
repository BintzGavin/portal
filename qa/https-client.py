"""Native direct C bridge HTTPS regression, disposable local CA only."""
import argparse,http.server,os,pathlib,shutil,ssl,subprocess,tempfile,threading,time
ROOT=pathlib.Path(__file__).resolve().parents[1];EX=ROOT/'examples/https-client'
def cmd(args,**kw):
 p=subprocess.run(args,capture_output=True,timeout=30,**kw)
 assert p.returncode==0,(args,p.stdout,p.stderr);return p
class Peer(http.server.BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*args):pass
 def fixed(self,status,body,headers=()):
  self.send_response(status)
  for k,v in headers:self.send_header(k,v)
  self.send_header('Content-Length',str(len(body)));self.end_headers()
  try:self.wfile.write(body)
  except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass
 def do_GET(self):
  self.server.paths.append(self.path)
  if self.path=='/json':self.fixed(200,b'{"rows":[3,7]}',(('X-Result','ok'),))
  elif self.path=='/status':self.fixed(404,b'not found')
  elif self.path=='/chunked':
   self.send_response(200);self.send_header('Transfer-Encoding','chunked');self.end_headers()
   self.wfile.write(b'3\r\nA\x00B\r\n2\r\n\xffC\r\n0\r\nX-Trailer: done\r\n\r\n')
  elif self.path=='/oversize':self.fixed(200,b'x'*4096)
  elif self.path=='/header-limit':self.fixed(200,b'x',(('X-Large','x'*17000),))
  elif self.path=='/slow':time.sleep(.30);self.fixed(200,b'late')
  elif self.path=='/redirect':self.fixed(302,b'redirect',(('Location','/target'),))
  elif self.path=='/target':self.fixed(200,b'wrongly redirected')
  else:self.fixed(400,b'unknown')
 def do_POST(self):
  self.server.paths.append(self.path)
  data=self.rfile.read(int(self.headers['Content-Length']))
  self.server.posts.append((self.path,self.headers.get('Authorization'),self.headers.get('Content-Type'),data))
  self.fixed(201,data,(('X-Receipt','local-only'),))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--portal',type=pathlib.Path,required=True);p=ap.parse_args().portal.resolve()
 with tempfile.TemporaryDirectory(prefix='portal-https-') as td:
  w=pathlib.Path(td)
  for x in ('https.h','https.c','main.portal'):shutil.copyfile(EX/x,w/x)
  cmd(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror','-c',w/'https.c','-o',w/'https.o'])
  cmd([p,'compiler','build',w/'main.portal','--source-root',w,'--local-header',w/'https.h','--local-object',w/'https.o','--local-library','curl','-o',w/'app'])
  print(cmd([p,'--version','--json']).stdout.decode().strip(),flush=True)
  cmd(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Portal disposable CA','-keyout',w/'ca.key','-out',w/'ca.pem','-addext','basicConstraints=critical,CA:TRUE'])
  cmd(['openssl','req','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout',w/'leaf.key','-out',w/'leaf.csr'])
  (w/'leaf.ext').write_text('subjectAltName=DNS:localhost\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n')
  cmd(['openssl','x509','-req','-in',w/'leaf.csr','-CA',w/'ca.pem','-CAkey',w/'ca.key','-CAcreateserial','-days','1','-extfile',w/'leaf.ext','-out',w/'leaf.pem'])
  peer=http.server.ThreadingHTTPServer(('127.0.0.1',0),Peer);peer.paths=[];peer.posts=[]
  tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_2;tls.load_cert_chain(w/'leaf.pem',w/'leaf.key');peer.socket=tls.wrap_socket(peer.socket,server_side=True)
  worker=threading.Thread(target=peer.serve_forever,daemon=True);worker.start();base=f'https://localhost:{peer.server_port}'
  env={**os.environ,'HTTPS_PROXY':'http://127.0.0.1:1','https_proxy':'http://127.0.0.1:1','ALL_PROXY':'http://127.0.0.1:1','all_proxy':'http://127.0.0.1:1','NO_PROXY':'','no_proxy':''}
  def call(path,method='GET',headers=b'',body=b'',ca=None,timeout=2000,cap=4096,expect=0,url=None):
   (w/'headers').write_bytes(headers);(w/'body').write_bytes(body);start=time.monotonic()
   args=[w/'app',method,url or base+path,w/'headers',w/'body',str(w/'ca.pem') if ca is None else ca,str(timeout),str(cap)]
   p=subprocess.run(args,capture_output=True,env=env,timeout=8);elapsed=(time.monotonic()-start)*1000
   assert p.returncode==expect,(path,p.returncode,p.stdout,p.stderr)
   if expect==2:return p.stdout
   meta,wire=p.stdout.split(b'\n',1);status,code,hn,bn,limit=map(int,meta.split());assert len(wire)==hn+bn
   if code:assert status==hn==bn==0 and wire==b''
   return status,code,wire[:hn],wire[hn:],limit,elapsed
  try:
   r=call('/json');assert r[:2]==(200,0) and r[3]==b'{"rows":[3,7]}' and b'X-Result: ok' in r[2]
   sample=b'a\x00\xffb\r\n'
   r=call('/upload','POST',b'Authorization: Bearer disposable-test\nContent-Type: application/octet-stream',sample)
   assert r[:2]==(201,0) and r[3]==sample and b'X-Receipt: local-only' in r[2]
   assert peer.posts==[('/upload','Bearer disposable-test','application/octet-stream',sample)]
   r=call('/status');assert r[:2]==(404,0) and r[3]==b'not found'
   r=call('/chunked');assert r[:2]==(200,0) and r[3]==b'A\x00B\xffC' and b'Transfer-Encoding: chunked' in r[2]
   r=call('/redirect');assert r[:2]==(302,0) and r[3]==b'redirect' and '/target' not in peer.paths
   r=call('/oversize',cap=128,expect=3);assert r[1]==23 and r[4]==1
   r=call('/header-limit',expect=3);assert r[1]==23 and r[4]==1
   r=call('/slow',timeout=80,expect=3);assert r[1]==28 and r[4]==0 and 45<=r[5]<2000;print('deadline wall_ms',round(r[5],1),flush=True)
   r=call('/json',ca='',expect=3);assert r[1]==60 and r[4]==0
   r=call('/json',url=f'https://127.0.0.1:{peer.server_port}/json',expect=3);assert r[1]==60 and r[4]==0
   before=list(peer.paths)
   for kw in [dict(url=f'http://localhost:{peer.server_port}/json'),dict(url=f'https://user@localhost:{peer.server_port}/json'),dict(headers=b'Host: other'),dict(headers=b'Content-Length: 7'),dict(headers=b'X-Bad: a\r\nInjected: yes'),dict(method='get'),dict(timeout=0),dict(cap=49153),dict(ca='relative.pem')]:
    assert b'local C call failed' in call('/json',expect=2,**kw)
   assert peer.paths==before
   print('native actual HTTPS GET/POST, binary, 404, chunked, no redirect/proxy, TLS unknown CA+host refused, caps/deadline, nine pre-dispatch refusals PASS; app bytes',(w/'app').stat().st_size,flush=True)
  finally:peer.shutdown();peer.server_close();worker.join(5)
if __name__=='__main__':main()
