#!/usr/bin/env python3
"""Standalone prototype regression controls; argument is source-bundle root."""
import json, pathlib, subprocess, tempfile, sys, hashlib
root=pathlib.Path(sys.argv[1]).resolve()
cli=root/'bin/portal'
count=0
with tempfile.TemporaryDirectory() as tmp:
    cwd=pathlib.Path(tmp)
    def run(args, code=0):
        global count
        p=subprocess.run([str(cli),*args],cwd=cwd,text=True,capture_output=True)
        assert p.returncode==code,(args,p.returncode,p.stderr,p.stdout[:1000])
        count+=1
        return p
    def lookup(*args,code=0):
        return json.loads(run(['api','--builtin','--format','compact',*args],code).stdout)
    def row(name,*args):
        return lookup(*args,name)['matches'][0]
    r=row('db_open_mode')
    assert r['parameters']==['str','str'] and r['returns']=='result<database>'
    assert r['effect_categories']==['sqlite']
    assert r['argument_values'][0]['values']==['read-only','read-write','create']
    assert row('db_open_mode','--callables')['source']['path']=='lib/portal_core.py'
    assert len(lookup('--contains','stmt_')['matches'])==15
    sqlite=lookup('--contains','SQLite')['matches']
    assert len(sqlite)==21 and all(r['effect_categories']==['sqlite'] for r in sqlite)
    assert row('builtin::db_changes')['parameters']==['database']
    assert row('try_round')['returns']=='result<i64>'
    assert row('try_sqrt')['parameters']==['f64']
    assert row('reader_seek')['parameters']==['reader','i64']
    assert row('jdoc_put')['returns']=='result<i64>'
    assert row('process_communicate')['parameters']==['str','vec_str','str','i64','i64']
    assert row('parse_i64')['effect_classification']=='no-category'
    assert row('process_run')['effect_categories']==['local_process']
    assert 'no-category' in row('parse_i64')['effect_classification']
    assert row('print')['effect_categories']==['stdio']
    for name in ['not_a_real_builtin','__g_time_tick','__m_intrinsic_db_changes']:
        assert lookup(name,code=2)['status']=='not-found'
    for name in ['vec_new','format']:
        symbolic=lookup(name);assert symbolic['version']==2 and symbolic['matches'][0]['kind']=='intrinsic-form'
    for flag in ['--effects','--module','--from']:
        args=[flag] if flag=='--effects' else [flag,'main.portal']
        run(['api','--builtin',*args],1)
    for flag in ['--project','--stdlib']:
        run(['api','--builtin',flag,'meter'],2)
    run(['api','--builtin','--contains'],1)
    text=run(['api','--builtin','--format','text','db_open_mode']).stdout
    assert 'Argument 2: read-only, read-write, create' in text
    assert 'Effects: sqlite' in text
    listed=lookup()
    assert listed['matches']==sorted(listed['matches'],key=lambda r:r['id'])
    assert len(set(r['id'] for r in listed['matches']))==len(listed['matches'])
    for r in listed['matches']:
        assert not r['name'].startswith('__')
        assert r['source']['sha256']==hashlib.sha256((root/r['source']['path']).read_bytes()).hexdigest()
    for mode in ([],['--callables']):
        rows=lookup(*mode)['matches']
        # Check every listed call in a standalone real compiler program. Functions
        # are never invoked; this is type-check evidence, not runtime evidence.
        lines=['fn main()->i64{return 0;}']
        for i,r in enumerate(rows):
            params=', '.join('a'+str(j)+':'+t for j,t in enumerate(r['parameters']))
            args=', '.join('a'+str(j) for j,t in enumerate(r['parameters']))
            call=r['name']+'('+args+')'
            body=call+';' if r['returns']=='void' else 'return '+call+';'
            if r['name'] in ('read_line_view','read_chunk_view'):
                lines.append('fn probe_'+str(i)+'('+params+')->i64{arena {let borrowed:result<str>='+call+';if is_ok(borrowed){return len(value(borrowed));}}return 0;}')
            else:
                lines.append('fn probe_'+str(i)+'('+params+')->'+r['returns']+'{'+body+'}')
        src=cwd/'inventory.portal'
        src.write_text('\n'.join(lines))
        p=subprocess.run([str(cli),'compiler',*mode,'check',str(src)],cwd=cwd,text=True,capture_output=True)
        assert p.returncode==0,(mode,p.stderr,p.stdout)
        count+=1
        print('Compiler check passed',mode,len(rows),'call sites')
    # ordinary source export discovery still requires a project and retains its
    # behavior; package catalog matching must not silently include builtins.
    run(['new',str(cwd/'project')])
    manifest=cwd/'project'/'portal.json'
    desc=json.loads(manifest.read_text()); source=manifest.parent/desc['entry']
    source.write_text('pub fn double(n:i64)->i64{return n*2;} fn main()->i64{return 0;}')
    p=json.loads(run(['api','--project',str(manifest.parent),'double']).stdout)
    assert p['status']=='ok' and p['matches'][0]['name']=='double' and p['matches'][0]['provenance']['kind']=='project'
    p=json.loads(run(['api','--project',str(manifest.parent),'db_open_mode'],2).stdout)
    assert p['status']=='not-found'
    print(count,'CLI controls passed; inventory',len(listed['matches']))
