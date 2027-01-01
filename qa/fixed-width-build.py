import pathlib,subprocess,sys,shutil,tempfile,json,hashlib
bundle=pathlib.Path(sys.argv[1]).resolve().parent.parent
def run(argv,cwd=None):return subprocess.run(list(map(str,argv)),capture_output=True,text=True,timeout=90,cwd=cwd)
def ok(argv):
 r=run(argv);assert r.returncode==0,(r.args,r.stdout,r.stderr);return r
# Copy the exact installed bundle without regenerating any manifest.
with tempfile.TemporaryDirectory(prefix='portal-width-build-path-') as tmp:
 w=pathlib.Path(tmp);sdk=w/'sdk';shutil.copytree(bundle,sdk)
 p=sdk/'bin/portal';root=w/'app';root.mkdir()
 (root/'portal.json').write_text(json.dumps(dict(name='app',edition='graph-v1',entry='main.portal',tests=[])))
 src=root/'main.portal';sub=root/'calc.portal'
 sub.write_text('pub fn answer()->u64{return wrap_add_u64(18446744073709551615u64,42u64);}')
 src.write_text('use "calc.portal" as calc; fn main()->i64{print(u64_text(calc::answer()));return 0;}')
 out=root/'.portal/bin/app'
 # Existing width API in two modules and exact retained output case.
 cases=root/'cases.json';cases.write_text(json.dumps({'version':1,'cases':[{'name':'width-wrap','args':[],'stdout':'41','stderr':'','exit':0}]}))
 def check_out(expected):
  assert ok([out]).stdout==expected
 r=run([p,'test','--cases','cases.json','--keep-build'],cwd=root)
 print('retained full',r.returncode,r.stdout[-350:].replace('\n',' | '),r.stderr[-350:].replace('\n',' | '))
 assert r.returncode==0,(r.stdout,r.stderr);check_out('41')
 # Cached full build: bind new header to manifest, then prove no stale hit.
 a=run([p,'cached-build','--project',root]);print('cached initial',a.returncode,a.stdout[-300:].replace('\n',' | '),a.stderr[-350:].replace('\n',' | '))
 assert a.returncode==0,(a.stdout,a.stderr)
 if a.returncode==0:
  check_out('41');b=ok([p,'cached-build','--project',root]);check_out('41');assert 'Reused ' in b.stdout
  sub.write_text('pub fn answer()->u64{return wrap_add_u64(18446744073709551615u64,43u64);}')
  c=ok([p,'cached-build','--project',root]);check_out('42');assert 'Reused ' not in c.stdout
  assert 'Reused ' in ok([p,'cached-build','--project',root]).stdout
  header=sdk/'lib/fixed_widths.h';before=out.read_bytes();header.write_text(header.read_text()+'\n/* drift control */\n')
  bad=run([p,'cached-build','--project',root]);assert bad.returncode!=0 and 'Reused ' not in bad.stdout and out.read_bytes()==before
  print('cached exact hit, module edit/miss, second hit, width-header drift rejected with last good output intact')
  # Restore test SDK byte-for-byte before testing other paths.
  header.write_bytes((bundle/'lib/fixed_widths.h').read_bytes())
 # Incremental full width build and exact warm reuse.
 r=run([p,'build','--incremental'],cwd=root)
 assert r.returncode==0,(r.stdout,r.stderr);check_out('42')
 prior=out.read_bytes()
 r=run([p,'build','--incremental'],cwd=root)
 assert r.returncode==0 and out.read_bytes()==prior,(r.stdout,r.stderr);check_out('42')
 sub.write_text('pub fn answer()->u64{return wrap_add_u64(18446744073709551615u64,43u16);}')
 r=run([p,'build','--incremental'],cwd=root)
 assert r.returncode!=0 and out.read_bytes()==prior,(r.stdout,r.stderr)
 check_out('42');print('incremental width build and exact warm reuse passed; invalid edit preserves executable')
 # Confirm the existing i64-only incremental route still runs.
 src.write_text('use "calc.portal" as calc; fn main()->i64{print_i64(calc::answer());return 0;}');sub.write_text('pub fn answer()->i64{return 44;}')
 r=run([p,'build','--incremental'],cwd=root);assert r.returncode==0,(r.stdout,r.stderr);check_out('44');print('legacy i64 two-module incremental path remains functional')
 # Exact native prepare spec with width signature. No external dependencies.
 spec=root/'prepare.json';(root/'native.h').write_text('#include <stdint.h>\nint advance(uint64_t x, uint64_t *out);\n')
 (root/'native.c').write_text('#include "native.h"\nint advance(uint64_t x,uint64_t *out){*out=x;return 0;}\n')
 spec.write_text(json.dumps({'format':1,'bindings':[{'scope':'project','package_sha256':None,'source':'native.c','header':'native.h','pkg_config':[],'objects':[],'defines':[],'symbols':{'advance':{'parameters':['u64'],'result':'result<u64>'}}}]}))
 r=run([p,'native','prepare','--project',root,'--spec','prepare.json','--out','prep'])
 assert r.returncode!=0 and 'unsupported declared type: advance' in r.stderr and not (root/'prep').exists(),(r.returncode,r.stderr)
 print('native prepare width spec rejected before destination publication')
