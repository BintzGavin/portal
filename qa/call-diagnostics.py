#!/usr/bin/env python3
"""Compiler-call diagnostic controls, isolated from package and generated state."""
import json,pathlib,subprocess,sys,tempfile,hashlib
p=pathlib.Path(sys.argv[1]).resolve()/'bin/portal'
count=0
with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp)
    def run(args,status=0,cwd=root):
        global count
        r=subprocess.run([str(p),*map(str,args)],cwd=cwd,text=True,capture_output=True)
        assert r.returncode==status,(args,r.returncode,r.stdout,r.stderr)
        count+=1
        return r
    def probe(name,s,call,index,params,returns,expected,actual,mode=(),full=False,code='type.mismatch'):
        f=root/name
        f.write_text(s)
        before=f.read_bytes()
        args=['assist',*mode,*([] if full else ['--compact']),f]
        r=json.loads(run(args,1).stdout)
        d=r['diagnostics'][0] if full else r['error']
        assert not r['ok'] and (not full or r['repair'] is None)
        want={'name':call,'parameterTypes':params,'returnType':returns}
        if index is not None:want['argument']=index
        assert d['code']==code and d['call']==want and d['expected']==expected and d['actual']==actual,(d,want)
        span=[d['startByte'],d['endByte']] if full else d['span']
        assert before[slice(*span)].decode()==call.split('::')[-1]
        assert f.read_bytes()==before
        assert not full or d['precision']=='token'
        return r
    inv='fn inventory(path:str,mode:str)->result<database>{return db_open_mode(path,mode);}\nfn main()->i64{let db:result<database>=inventory(":memory:",1);if !is_ok(db){return 1;}return 0;}'
    writer='fn main()->i64{let b:buffer=buffer_new();buffer_append(b, concat("Répört: ", 7));print(buffer_value(b));return 0;}'
    for mode in ((),('--callables',),('--edition','graph-v1')):
        probe('inventory.portal',inv,'inventory',2,['str','str'],'result<database>','str','i64',mode)
        probe('writer.portal',writer,'concat',2,['str','str'],'str','str','i64',mode)
        probe('inventory.portal',inv,'inventory',2,['str','str'],'result<database>','str','i64',mode,True)
        probe('writer.portal',writer,'concat',2,['str','str'],'str','str','i64',mode,True)
        probe('arity.portal','fn main()->i64{print();return 0;}','print',None,['str'],'void',1,0,mode,code='call.arity')
        probe('view.portal','fn main()->i64{print(i64_text("wrong"));return 0;}','i64_text',1,['i64'],'str','i64','str',mode)
        probe('snapshot.portal','fn main()->i64{let b:buffer=buffer_new();buffer_append(b,buffer_value("wrong"));return 0;}','buffer_value',1,['buffer'],'str','buffer','str',mode)
        probe('snapshot-dst.portal','fn main()->i64{let b:buffer=buffer_new();buffer_append("wrong",buffer_value(b));return 0;}','buffer_append',1,['buffer','str'],'void','buffer','str',mode)
    # A callee-scoped mismatch is never misattributed to an enclosing call.
    for mode in ((),('--callables',)):
        (root/'calc.portal').write_text('pub fn amount(quantity:i64,unit_price:i64)->i64{return quantity*unit_price;}')
        probe('alias.portal','use "calc.portal" as calc;fn main()->i64{print_i64(calc::amount(3,"7"));return 0;}','calc::amount',2,['i64','i64'],'i64','i64','str',mode)
    # Ordinary non-call mismatch retains existing precision and shape.
    f=root/'assignment.portal'; f.write_text('fn main()->i64{let a:i64="x"; return a;}')
    d=json.loads(run(['assist','--compact',f],1).stdout)['error']
    assert d['code']=='type.mismatch' and 'call' not in d
    # Typo assistance still produces the existing verified patch.
    f=root/'typo.portal'; f.write_text('fn main()->i64{pritn("ok");return 0;}')
    d=json.loads(run(['assist','--compact',f],1).stdout)
    assert d['verified']=='check' and d['patch']['typo.portal']['edits'][0]['new']=='print'
    # Native success in both distinct apps after a correction using the proven signature.
    f=root/'inventory.portal'
    f.write_text(inv.replace('":memory:",1','":memory:","create"').replace('return 0;}','if !is_ok(db_close(value(db))){return 2;}print("ready");return 0;}'))
    run(['compiler','build',f,'-o',root/'inv'])
    r=subprocess.run([root/'inv'],capture_output=True,text=True);assert (r.returncode,r.stdout)==(0,'ready')
    f=root/'writer.portal';f.write_text(writer.replace('", 7','", i64_text(7)'))
    run(['compiler','build',f,'-o',root/'writer'])
    r=subprocess.run([root/'writer'],capture_output=True,text=True);assert (r.returncode,r.stdout)==(0,'Répört: 7')
    # A pinned package is resolved through the normal graph verifier. Diagnostics
    # must identify the consumer's authored alias, not a compiler mangled symbol.
    project=root/'consumer'
    run(['--edition','graph-v1','new',project])
    run(['add-stdlib','text'],cwd=project)
    run(['package-check'],cwd=project)
    manifest=json.loads((project/'portal.json').read_text())
    f=project/manifest['entry']
    f.write_text('use "pkg:text" as txt;fn main()->i64{print(txt::lower_ascii(12));return 0;}')
    look=json.loads(run(['assist','--edition','graph-v1','--source-root',project,'--compact',f],1).stdout)
    assert look['error']['call']=={'name':'txt::lower_ascii','argument':1,'parameterTypes':['str'],'returnType':'str'},look
    assert f.read_bytes()[slice(*look['error']['span'])]==b'lower_ascii'
    assert 'patch' not in look
    f.write_text('use "pkg:text" as txt;fn main()->i64{print(txt::lower_ascii("OK"));return 0;}')
    run(['package-check'],cwd=project)
    run(['build'],cwd=project)
    r=subprocess.run([project/'.portal/bin/consumer'],capture_output=True,text=True);assert (r.returncode,r.stdout)==(0,'ok')
    # Existing api catalog and builtin discovery are unchanged.
    assert json.loads(run(['api','--builtin','--format','compact','db_open_mode']).stdout)['matches'][0]['parameters']==['str','str']
    assert json.loads(run(['api','--stdlib','text','--format','compact']).stdout)['status']=='ok'
    print(count,'CLI controls passed; 2 corrected native applications passed')
