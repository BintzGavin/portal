"""Explicit, revision-bound authored native function-entry observations."""
from pathlib import Path
import hashlib, json
import portal_compiler as ordinary
import portal_core as typed
from portal_frontend import compiler_session, lower_callable_project
from portal_local_closure import LocalEmit
from source_locations import Located

def instrumenter(base, root, context):
    class Observe(base):
        def block(self, ss, new_scope=True):
            raw = super().block(ss,new_scope)
            # Exact body identity eliminates local_variant's second block emit
            # and every nested/non-authored block. Do not count generated thunks.
            if not new_scope and id(ss) in self.observe_bodies:
                if not raw.startswith('{\n'):
                    raise ValueError('unexpected native function body')
                i=self.observe_bodies[id(ss)]
                self.observe_emitted[i]+=1
                return raw[:2]+f'lt_observe_hit({i});\n'+raw[2:]
            return raw

        def compile(self, partition=False):
            if partition or self.foreign or self.policy_module:
                raise ValueError('observe requires ordinary monolithic no-native-binding program')
            self.observe_rows=[];self.observe_bodies={};self.observe_emitted=[]
            self.observe_omitted=0
            for f in self.fs:
                if not isinstance(f,Located) or not f.source or (context['mode'] != 'ordinary' and f[0].startswith('__pc_')):
                    self.observe_omitted+=1
                    continue
                p=Path(f.source).resolve()
                if not p.is_relative_to(root) or f.line is None or f.column is None:
                    raise ValueError('unbound authored function source')
                i=len(self.observe_rows)
                if i>=4096 or id(f[3]) in self.observe_bodies:
                    raise ValueError('observation function bound/alias')
                self.observe_bodies[id(f[3])]=i
                self.observe_emitted.append(0)
                self.observe_rows.append(dict(index=i,path=p.relative_to(root).as_posix(),line=f.line,column=f.column,identity=str(f[0])))
            # Same authored span can appear for different concrete generics;
            # identity is the checked concrete compiler name, not authored guess.
            plan={**context,'functions':self.observe_rows,'omittedGeneratedOrUnlocated':self.observe_omitted}
            self.observe_pin=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            out=super().compile(partition)
            if any(n!=1 for n in self.observe_emitted):
                raise ValueError('not exactly one instrumentation per authored body')
            # Insertion after runtime include preserves runtime_base feature macros.
            options=[h for h in ['#include "runtime.h"','#include "runtime_base.h"'] if h in out]
            if len(options)!=1:raise ValueError('unexpected native runtime preamble')
            h=options[0]
            if out.count(h)!=1:raise ValueError('unexpected native runtime multiplicity')
            out=out.replace(h,h+'\n'+runtime(len(self.observe_rows),self.observe_pin),1)
            start='lt_thread_init();lt_argc_=argc;lt_argv_=argv; I r=f_main();'
            end='lt_arena_end(&lt_root); lt_memory_audit(); return (int)r;}'
            if out.count(start)!=1 or out.count(end)!=1:
                raise ValueError('unexpected ordinary main wrapper')
            return out.replace(start,'lt_observe_start();'+start,1).replace(end,'lt_arena_end(&lt_root); lt_memory_audit(); lt_observe_flush(); return (int)r;}',1)

    return Observe

def emit(root,entry,mode,context):
    foreign={}
    with compiler_session():
        if mode=='ordinary':
            program=ordinary.load_project(entry,root,foreign)
            base=ordinary.Emit
        elif mode in ('typed','graph'):
            program=lower_callable_project(entry,root,None,foreign)
            base=typed.Emit if mode=='typed' else LocalEmit
        else:raise ValueError('unsupported observation mode')
        if foreign:raise ValueError('native bindings unavailable in observe')
        e=instrumenter(base,root,context)(program,foreign)
        source=e.compile()
        return e,source

def runtime(n,pin):
    assert 0<=n<=4096 and len(pin)==64 and all(c in '0123456789abcdef' for c in pin)
    return r'''
#include <stdatomic.h>
#include <unistd.h>
#include <fcntl.h>
#include <limits.h>
static _Atomic uint64_t lt_observe_counts[OBS_STORAGE];
static int lt_observe_fd=-1;
static void lt_observe_start(void){
 const char *s=getenv("PORTAL_OBSERVE_FD");
 if(!s||!*s)return;
 errno=0;char *end=NULL;long fd=strtol(s,&end,10);
 if(errno||!end||*end||fd<3||fd>INT_MAX)return;
 int flags=fcntl((int)fd,F_GETFD);
 if(flags<0||fcntl((int)fd,F_SETFD,flags|FD_CLOEXEC)<0)return;
 lt_observe_fd=(int)fd;
}
static void lt_observe_hit(unsigned i){
 uint64_t old=atomic_load_explicit(&lt_observe_counts[i],memory_order_relaxed);
 while(old!=UINT64_MAX&&!atomic_compare_exchange_weak_explicit(&lt_observe_counts[i],&old,old+1,memory_order_relaxed,memory_order_relaxed)){}
}
static bool lt_observe_write(const void *raw,size_t len){
 const unsigned char *p=raw;
 while(len){
  ssize_t n=write(lt_observe_fd,p,len);
  if(n<0&&errno==EINTR)continue;
  if(n<=0)return false;
  p+=(size_t)n;len-=(size_t)n;
 }
 return true;
}
static void lt_observe_flush(void){
 if(lt_observe_fd<0)return;
 static const char magic[8]={'P','T','O','B','S','1','\n','\0'};
 if(!lt_observe_write(magic,sizeof magic)||!lt_observe_write("OBS_PIN",64))return;
 for(unsigned i=0;i<OBS_N;i++){
  uint64_t v=atomic_load_explicit(&lt_observe_counts[i],memory_order_relaxed);
  unsigned char b[8];for(unsigned j=0;j<8;j++){b[j]=(unsigned char)v;v>>=8;}
  if(!lt_observe_write(b,sizeof b))return;
 }
}
'''.replace('OBS_STORAGE',str(max(1,n))).replace('OBS_PIN',pin).replace('OBS_N',str(n))

import argparse, os, subprocess, sys, tempfile, struct
from portal_frontend import PackageContext
import portal_workspace as workspace
import portal_project as project
from portal_impact import snapshot, capture_cases, sha, fingerprint
import portal_packages as packages
from portal_receipts import parse_inventory
from portal_build_session import verified_inventory

def build_observed(root,entry,mode,context,cc,opt,out):
    e,source=emit(root,entry,mode,context)
    if e.foreign or getattr(e,'policy_used',False) or getattr(e,'policy_module',False):
        raise ValueError('observe supports trusted monolithic programs without native bindings or live policies')
    target=typed.detect_target(cc)
    if target.triple not in ('x86_64-linux-gnu','x86_64-pc-linux-gnu'):
        raise ValueError('observe requires qualified Linux x86_64 GNU target')
    features=typed.target_features(e.fs)
    if getattr(e,'position_buffer_read',False):features.add('regular-read')
    target.validate(features)
    c=out.with_suffix('.c');c.write_text(source,encoding='utf8')
    args=[cc,*typed.REQUIRED_C11,'-I',str(Path(__file__).resolve().parent),*target.compiler_flags,str(c)]
    if source.startswith('#define LT_PARALLEL 1'):args.append('-pthread')
    subprocess.run(args+['-'+opt,*target.link_flags,'-o',str(out),*typed.system_links(e,{},False)],
                   check=True,timeout=120,cwd=root,stdout=sys.stderr)
    return e,sha(c.read_bytes()),sha(out.read_bytes())

def observe_case(exe,case,plan_pin,count):
    with tempfile.TemporaryDirectory(prefix='observe-case-') as cwd, tempfile.TemporaryFile() as trace:
        env=os.environ.copy();env['PORTAL_OBSERVE_FD']=str(trace.fileno())
        r=project.run_case(Path(cwd),exe,case,capture=True,env=env,pass_fds=(trace.fileno(),))
        trace.seek(0);expected=72+8*count;body=trace.read(expected+1)
    oracle=r['problem'] is None and r['exit']==case[2] and r['stdout']==case[5] and r['stderr']==case[6]
    complete=(r['problem'] is None and r['exit'] is not None and r['exit']>=0 and
              len(body)==expected and body[:8]==b'PTOBS1\n\0' and body[8:72]==plan_pin.encode('ascii'))
    return dict(name=case[0],exit=r['exit'],problem=r['problem'],oracleMatch=oracle,
                stdoutBytes=len(r['stdout']),stdoutSHA256=sha(r['stdout']),
                stderrBytes=len(r['stderr']),stderrSHA256=sha(r['stderr']),
                evidence='complete' if complete else 'incomplete',
                counts=list(struct.unpack('<'+'Q'*count,body[72:])) if complete else None)

def main(argv=None):
    p=argparse.ArgumentParser(prog='portal observe',description=__doc__)
    p.add_argument('--project',type=Path,default=Path.cwd())
    p.add_argument('--mode',choices=('ordinary','typed','graph'),required=True)
    p.add_argument('--cases',required=True,help='existing project-relative bounded entry case manifest')
    p.add_argument('--cc',default='gcc')
    p.add_argument('--opt',choices=('O0','O1','O2','O3','Os'),default='O2')
    a=p.parse_args(argv)
    try:
        root=workspace.locate(a.project)
        _,entry,_,native=workspace.read_manifest(root,with_native=True,graph=a.mode=='graph')
        if native is not None:raise ValueError('native project dependencies unavailable in observe')
        entry=entry.relative_to(root).as_posix()
        cc=workspace.select_cc(a.cc);driver=sha(Path(cc).read_bytes())
        sdk=Path(__file__).resolve().parents[1];manifest=(sdk/'SHA256SUMS').read_bytes();sdk_hash=sha(manifest)
        inventory=parse_inventory(sdk,manifest);verified_inventory(sdk,inventory,sdk_hash)
        with tempfile.TemporaryDirectory(prefix='portal-observe-') as td:
            temp=Path(td).resolve()
            if temp.is_relative_to(root):raise ValueError('place TMPDIR outside project')
            stage=temp/'source';files=snapshot(root,stage)
            case_path,case_bytes=capture_cases(root,a.cases)
            case_dir=temp/'cases';case_dir.mkdir();(case_dir/'manifest.json').write_bytes(case_bytes)
            cases=project.read_cases(case_dir,'manifest.json')
            context=dict(schema='portal-native-function-observation/1',entry=entry,mode=a.mode,
                         sourceSHA256=fingerprint(files),files=files,casePath=case_path,caseSHA256=sha(case_bytes),
                         sdkManifestSHA256=sdk_hash,driverSHA256=driver,opt=a.opt)
            def stable():
                PackageContext().verify(root)
                if snapshot(root)!=files or snapshot(stage)!=files or capture_cases(root,a.cases)!=(case_path,case_bytes):
                    raise ValueError('source or case manifest changed during observe; discard results')
                verified_inventory(sdk,inventory,sdk_hash)
                if sha(Path(cc).read_bytes())!=driver:
                    raise ValueError('toolchain identity changed during observe; discard results')
            stable()
            exe=temp/'observed-native'
            e,c_sha,binary_sha=build_observed(stage,stage/entry,a.mode,context,cc,a.opt,exe)
            stable()
            rows=[observe_case(exe,case,e.observe_pin,len(e.observe_rows)) for case in cases]
            stable()
            if sha(exe.read_bytes())!=binary_sha:raise ValueError('observed executable changed; discard results')
            result={**context,'planSHA256':e.observe_pin,'functions':e.observe_rows,
                    'omittedGeneratedOrUnlocated':e.observe_omitted,'cSHA256':c_sha,'binarySHA256':binary_sha,
                    'cases':rows}
            result['digest']=fingerprint(result)
            print(json.dumps(result,sort_keys=True,separators=(',',':')))
            return int(any(not x['oracleMatch'] or x['evidence']!='complete' for x in rows))
    except (OSError,ValueError,RuntimeError,ordinary.Error,typed.Error,workspace.ProjectError,packages.PackageError,
            subprocess.SubprocessError,KeyError,TypeError,AttributeError) as exc:
        print('portal observe: '+str(exc),file=sys.stderr)
        return 1

if __name__=='__main__':sys.exit(main())
