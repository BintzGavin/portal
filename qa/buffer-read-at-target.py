import sys,pathlib,contextlib,inspect
bundle=pathlib.Path(sys.argv[1]).resolve();sys.path.insert(0,str(bundle/'lib'))
import portal_compiler as o,portal_core as c,portal_frontend as f,target_profile as tp
from portal_local_closure import LocalEmit
for m in (o,c):
 assert "if getattr(emitter,'position_buffer_read',False):features.add('regular-read')" in inspect.getsource(m.main)
root=bundle;entry=root/'held.portal';lib=root/'lib.portal'
base='fn main()->i64{let b:buffer=buffer_new();let r:reader=value(try_open(arg(1)));return value(buffer_read_at(b,r,0,2));}'
cases={'bare':(base,{},True),'alias':('use "lib.portal" as l; fn main()->i64{let b:buffer=buffer_new();let r:reader=value(try_open(arg(1)));return value(l::take(b,r));}',{lib:'pub fn take(b:buffer,r:reader)->result<i64>{return buffer_read_at(b,r,0,2);}'},True),'shadow':('fn buffer_read_at(x:i64)->i64{return x+1;}fn main()->i64{return buffer_read_at(41);}',{},False),'record':('record buffer_read_at{value:i64;}fn main()->i64{let r:buffer_read_at=buffer_read_at(42);return r.value;}',{},False)}
for mode in ('ordinary','typed','graph'):
 for name,(body,extras,want) in cases.items():
  if mode=='typed':body=body.replace('fn main()', 'fn identity(k:i64)->fn(i64)->i64{return lambda(k)(x:i64)->i64{return x+k;};}fn main()',1)
  files={entry:body,**extras};foreign={};snapshot_o=o.TYPES.copy();snapshot_c=c.TYPES.copy()
  try:
   with (contextlib.nullcontext() if mode=='ordinary' else f.compiler_session()):
    if mode=='ordinary':em=o.Emit(o.load_project(entry,root,foreign,read_source=lambda p:files[p]),foreign)
    else:em=(c.Emit if mode=='typed' else LocalEmit)(f.lower_callable_project(entry,root,lambda p:files[p],foreign),foreign)
    text=em.compile();selected=getattr(em,'position_buffer_read',False);assert selected==want,(mode,name,selected)
    features=tp.features(em.fs);assert 'regular-read' not in features,(mode,name,features)
    if selected:features.add('regular-read')
    try:tp.profile('arm64-apple-darwin24').validate(features);rejected=False
    except tp.TargetError:rejected=True
    assert rejected==want,(mode,name,features)
    assert ('static bool lt_buffer_read_at(' in text)==want
    print(mode,name,'selected',selected,'Darwin rejected',rejected)
  finally:
   o.TYPES.clear();o.TYPES.update(snapshot_o);c.TYPES.clear();c.TYPES.update(snapshot_c)
