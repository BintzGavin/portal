#!/usr/bin/env python3
"""Recovered intrinsic/batch API controls and native queue usage."""
import hashlib,json,pathlib,subprocess,sys,tempfile,time
P=pathlib.Path(sys.argv[1]).resolve()
BASE=pathlib.Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
def call(p,args):
    t=time.perf_counter_ns()
    x=subprocess.run([str(p),*args],capture_output=True)
    return x,(time.perf_counter_ns()-t)/1e6
def require(p,args,status=0):
    x,_=call(p,args)
    assert x.returncode==status,(args,x)
    return x
def api(args,status=0):return json.loads(require(P,['api','--builtin','--format','compact',*args],status).stdout)
for mode in ([],['--callables']):
    fixed=api(mode);assert fixed['version']==1
    if BASE:
        prior=json.loads(require(BASE,['api','--builtin','--format','compact',*mode]).stdout)
        old={r['id']:r for r in prior['matches']};current={r['id']:r for r in fixed['matches']}
        # A combined env recovery adds one legitimate fixed row and changes
        # compiler provenance hashes, not previously supported signatures.
        if 'builtin::env_get' in current and 'builtin::env_get' not in old:
            assert set(current)==set(old)|{'builtin::env_get'}
            env=current['builtin::env_get']
            assert env['parameters']==['str'] and env['returns']=='result<str>' and env['effect_categories']==['environment']
            for name,before in old.items():
                after=current[name]
                if before['source']['path'] in ('lib/portal_compiler.py','lib/portal_core.py'):
                    after={**after,'source':{**after['source'],'sha256':before['source']['sha256']}}
                assert after==before,name
            e=api([*mode,'--batch','env_get','format'])
            assert [r['status'] for r in e['results']]==['ok','ok']
        else:
            assert fixed['matches']==prior['matches']
    for row in fixed['matches']:
        src=row['source'];assert hashlib.sha256((P.parent.parent/src['path']).read_bytes()).hexdigest()==src['sha256']
    forms=api([*mode,'--intrinsics']);assert forms['version']==2 and len(forms['matches'])==41
    indexed={r['id']:r for r in forms['matches']};assert len(indexed)==41
    ordered=indexed['builtin::map_range_keys']
    assert ordered['forms']==[{'syntax':'map_range_keys(m: map<T>, low: str, high: str) -> vec<str>','arity':[3,3]}]
    assert ordered['effect_categories']==['mutable_collection']
    for row in forms['matches']:
        for s in [row['source'],*row.get('additional_sources',[])]:
            assert hashlib.sha256((P.parent.parent/s['path']).read_bytes()).hexdigest()==s['sha256']
    assert api([*mode,'format'])['version']==2
    assert api([*mode,'unknown'],2)['status']=='not-found'
    a=api([*mode,'--batch','format','sort_str','parse_i64','unknown','parallel_try_map','builtin::ok'],2)
    assert a['version']==3 and a['status']=='partial'
    assert [e['status'] for e in a['results']]==['ok','overloaded','ok','not-found','overloaded','ok']
    assert [f['arity'] for f in a['results'][4]['matches'][0]['forms']]==[[5,5],[6,6],[6,6]]
    z=api([*mode,'--batch','db_open_mode'])
    assert z['results'][0]['matches'][0]['argument_values'][0]['source']['sha256']
    s=require(P,['api','--builtin',*mode,'--batch','format','ok','err','--format','agent']).stdout.decode()
    assert s.count('Explicit <T> syntax, not ::<T>')==1 and 'arity 1..65' in s and 'Full source provenance: --format compact.' in s
for opts in (['--batch','format','format'],['--batch','format','--contains'],['--format','agent','format']):
    require(P,['api','--builtin',*opts],1)
require(P,['api','--batch','format'],1)
# Guard row boundaries in the agent-oriented plain-text report. Valid unknown
# identifiers remain partial/not-found, whereas non-identifier input is rejected.
for bad in ('unknown\nformat: ok','bad\tname','bad\x1b[31m','other::format','naïve','bad-name'):
    r=require(P,['api','--builtin','--batch',bad,'--format','agent'],1)
    assert not r.stdout and b'ASCII identifiers' in r.stderr
valid=api(['--batch','builtin::sort_str','builtin::format','unknown_123'],2)
assert [e['status'] for e in valid['results']]==['overloaded','ok','not-found']
assert 'builtin::sort_str: overloaded' in require(P,['api','--builtin','--batch','builtin::sort_str','--format','agent']).stdout.decode()

names=['parse_i64','vec_new','push','length','sort','try_get','try_pop','is_ok','format']
old=[call(P,['api','--builtin',n,'--format','text']) for n in names]
new,elapsed=call(P,['api','--builtin','--batch',*names,'--format','agent'])
assert new.returncode==0 and all(x.returncode==0 for x,t in old)
print('queue discovery:',len(old),'calls',sum(len(x.stdout)for x,t in old),'bytes',round(sum(t for x,t in old),2),'ms vs 1 call',len(new.stdout),'bytes',round(elapsed,2),'ms')
with tempfile.TemporaryDirectory(prefix='portal-recovered-discovery-') as d:
    root=pathlib.Path(d);f=root/'queue.portal'
    f.write_text('''
fn main()->i64{
 let jobs:vec<i64>=vec_new<i64>();var i:i64=1;
 while i<argc(){let n:result<i64>=parse_i64(arg(i));if !is_ok(n){return 2;}if value(n)<0{return 2;}push(jobs,value(n));i=i+1;}
 let count:i64=length(jobs);if count==0{print("empty\\n");return 0;}
 sort(jobs);let first:result<i64>=try_get(jobs,0);let last:result<i64>=try_pop(jobs);
 if !is_ok(first)||!is_ok(last){return 3;}
 print(format("count={} min={} max={}\\n",count,value(first),value(last)));return 0;
}
''')
    for mode in ([],['--callables'],['--edition','graph-v1']):
        out=root/'runner';require(P,['compiler',*mode,'build',str(f),'-o',str(out)])
        for args,code,want in [([],0,'empty\n'),(['12','5','1','12'],0,'count=4 min=1 max=12\n'),(['0'],0,'count=1 min=0 max=0\n'),(['-1'],2,''),(['4','bad'],2,''),(['9007199254740993','5'],0,'count=2 min=5 max=9007199254740993\n')]:
            x=require(out,args,code);assert x.stdout.decode()==want and not x.stderr
print('Recovered intrinsic/batch controls and native queue PASS')
