import http.server,ssl,threading,time,sys
class Handler(http.server.BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*a):pass
 def send(self,status,body,extra=(),head=False):
  self.send_response(status)
  self.send_header('Content-Length',str(len(body)))
  for k,v in extra:self.send_header(k,v)
  self.end_headers()
  if not head:
   try:self.wfile.write(body)
   except (BrokenPipeError,ConnectionResetError):pass
 def do_HEAD(self):self.send(200,b'ready',head=True)
 def do_POST(self):
  body=self.rfile.read(int(self.headers['Content-Length']))
  ok=self.path=='/echo' and self.headers.get('Authorization')=='Bearer synthetic-local' and self.headers.get('Content-Type')=='application/octet-stream' and body==b'A\0B\n'
  self.send(200 if ok else 400,body)
 def do_GET(self):
  if self.path=='/health':self.send(200,b'ready',[('X-Trace','local')])
  elif self.path=='/error':self.send(429,b'later',[('Retry-After','1')])
  elif self.path=='/redirect':self.send(302,b'redirect',[('Location','/health')])
  elif self.path=='/chunked':
   self.send_response(200);self.send_header('Transfer-Encoding','chunked');self.end_headers()
   self.wfile.write(b'5\r\nchunk\r\n5\r\n-data\r\n0\r\n\r\n')
  elif self.path=='/large':self.send(200,b'x'*32)
  elif self.path=='/slow':time.sleep(.2);self.send(200,b'slow')
  elif self.path=='/drop':
   self.send_response(200);self.send_header('Content-Length','20');self.end_headers();self.wfile.write(b'partial');self.close_connection=True
  else:self.send(404,b'unknown')
def main():
 plain=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
 tls=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
 context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(sys.argv[1],sys.argv[2]);tls.socket=context.wrap_socket(tls.socket,server_side=True)
 for s in (plain,tls):threading.Thread(target=s.serve_forever,daemon=True).start()
 print(plain.server_port,tls.server_port,flush=True)
 threading.Event().wait()
if __name__=='__main__':main()
