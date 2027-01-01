"""Independent compile-local package memo bounds and exact diagnostics."""
import sys,pathlib
R=pathlib.Path(__file__).resolve().parents[1];lib=pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0,str(lib))
import portal_frontend as f,source_locations as h,portal_packages as p
ctx=f.CompilationPackageContext();base=f.PackageContext()
text='use "lib.portal" as x; pub fn go()->i64{return x::f();}'
a=ctx.parse(text,'one/src/main.portal');assert a==base.parse(text,'one/src/main.portal');a.append(('oops','bad'));assert ctx.parse(text,'two/main.portal')==base.parse(text,'two/main.portal')==[('lib.portal','x')]
assert len(ctx.parsed)==1 and ctx.characters==len(text)
h.enabled=True;assert ctx.parse(text,'other/main.portal')==base.parse(text,'other/main.portal');h.enabled=False
for rel in ('one/main.portal','two/main.portal'):
 try:ctx.parse('use "lib.portal" as x; fn broken(',rel)
 except ValueError as e:assert rel in str(e),(rel,e);print('uncached diagnostic',rel,str(e))
 else:raise AssertionError('accepted broken source')
assert len(ctx.parsed)==1
for n in range(133):ctx.parse('fn f()->i64{return '+str(n)+';}','x.portal')
assert len(ctx.parsed)==128 and ctx.characters<=1048576
large=f.CompilationPackageContext();large.parse('//'+('x'*1048576)+'\nfn f()->i64{return 0;}','big.portal');assert len(large.parsed)==0 and large.characters==0
for n in range(2):large.parse('//'+('A'*530000)+str(n)+'\nfn f()->i64{return 0;}','sum.portal')
assert len(large.parsed)==1 and large.characters<=1048576
for name in ('routing','time-window'):
 root=R/'examples'/name;actual=f.CompilationPackageContext();fresh=f.PackageContext();lock=fresh.verify(root);fresh.verify_imports(root,lock,[root/'main.portal'])
 for n in range(2):
  a=actual.verify(root);actual.verify_imports(root,a,[root/'main.portal']);assert a==lock
 print(name,'repeated actual package verify/import closure exact','cache items',len(actual.parsed),'chars',actual.characters)
print('GO direct success/path/diagnostic/boundary controls')
