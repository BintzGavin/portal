#!/usr/bin/env python3
"""Run a temporary native debug build and resolve actual stack PCs with GNU addr2line."""
import portal_layout as layout_names
import argparse,base64,json,pathlib,re,shutil,subprocess,sys,tempfile
import portal_project as pp,portal_workspace
def decode(b):return b.decode('utf8',errors='replace')
def stream(b):return {'text':decode(b),'bytes':len(b),'base64':base64.b64encode(b).decode('ascii')}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--callables',action='store_true');p.add_argument('--source-root',type=pathlib.Path)
 p.add_argument('--cc',help='explicit trusted C driver for the native debug build (default gcc)')
 p.add_argument('--timeout-ms',type=int,default=10000);p.add_argument('--stdin',type=pathlib.Path)
 p.add_argument('source',type=pathlib.Path);p.add_argument('args',nargs=argparse.REMAINDER);a=p.parse_args()
 source=a.source.resolve();root=a.source_root.resolve() if a.source_root else source.parent
 if not source.is_relative_to(root) or not source.is_file():p.error('source must be a file inside source root')
 if not 1<=a.timeout_ms<=30000:p.error('timeout must be 1..30000ms')
 args=a.args[1:] if a.args and a.args[0]=='--' else a.args
 if len(args)>128 or sum(len(z.encode()) for z in args)>65536:p.error('arguments too large')
 stdin=b''
 if a.stdin:
  with a.stdin.open('rb') as f:stdin=f.read(pp.CASE_LIMIT+1)
  if len(stdin)>pp.CASE_LIMIT:p.error('stdin exceeds 1 MiB')
 cc=portal_workspace.select_cc(a.cc)
 tool=shutil.which('addr2line')
 if not tool:p.error('GNU addr2line is required')
 with tempfile.TemporaryDirectory(prefix='portal-diagnose-') as tmp:
  exe=pathlib.Path(tmp)/'debug'
  cmd=[sys.executable,'-B',str(pp.ROOT/'portal.py'),*(['--callables'] if a.callables else []),'build',str(source),'--source-root',str(root),'--debug','-o',str(exe)]
  if cc is not None:cmd+=['--cc',cc]
  build=subprocess.run(cmd,cwd=root,capture_output=True,timeout=120)
  if build.returncode:
   print(json.dumps({'status':'compile_failed','exit':build.returncode,'stdout':stream(build.stdout),'stderr':stream(build.stderr)},indent=2));return 1
  r=pp.run_case(root,exe,('diagnose',args,0,a.timeout_ms,stdin,b'',b''),capture=True)
  pcs=re.findall(rb'^portal debug frame: (0x[0-9a-fA-F]+)$',r['stderr'],flags=re.M)[:32]
  frames=[]
  if pcs:
   z=subprocess.run([tool,'-f','-e',str(exe),*[x.decode() for x in pcs]],capture_output=True,text=True,timeout=10)
   lines=z.stdout.splitlines()
   if z.returncode==0 and len(lines)==2*len(pcs):
    for i,pc in enumerate(pcs):
     fn,location=lines[2*i:2*i+2];frame={'pc':pc.decode(),'native_symbol':fn,'location':location,'source':False}
     match=re.match(r'^(.*):(\d+)(?: \(discriminator \d+\))?$',location)
     if match and fn.startswith('f_') and (not fn.startswith('f___pc_') or fn.startswith('f___pc_body_')):
      file=pathlib.Path(match[1]);line=int(match[2])
      if file.is_absolute() and file.is_relative_to(root) and file.suffix in layout_names.SOURCES and file.is_file():
       source_lines=file.read_text(encoding='utf8').splitlines()
       if 1<=line<=len(source_lines):
        frame.update(source=True,file=file.relative_to(root).as_posix(),line=line,statement=source_lines[line-1].strip())
     frames.append(frame)
  source_frames=[x for x in frames if x['source']]
  status='supervisor_failed' if r['problem'] else 'ok' if r['exit']==0 else 'runtime_failed'
  print(json.dumps({'status':status,'exit':r['exit'],'problem':r['problem'],'debug_profile':'O0/non-PIE','stdout':stream(r['stdout']),'stderr':stream(r['stderr']),'source_frames':source_frames,'native_frames':frames},indent=2))
  return 0 if status=='ok' else 1
if __name__=='__main__':
 try:sys.exit(main())
 except (OSError,ValueError,portal_workspace.ProjectError,subprocess.SubprocessError) as e:
  print(json.dumps({'status':'diagnostic_failed','error':str(e)}));sys.exit(1)
