"""Local C source handoff for verified GNU static preparations.

No compiler subprocesses here. Rebuild the original object in recipient scratch.
Only tightly restricted tokens may enter generated shell and make syntax.
"""
import portal_layout as layout_names
import re
from pathlib import Path
import portal_native_prepare as prep
from portal_prepared import Prepared
from portal_frontend import PackageContext

def require(condition, message):
    if not condition:
        raise ValueError('native distribution: '+message)

def safe_path(path):
    p = Path(path)
    require(str(p)==path and p.anchor=='/' and len(p.parts)>1 and p.parts[1] in ('usr','lib','lib64')
            and all(prep.SAFE_COMPONENT.fullmatch(c) and c!='..' for c in p.parts[1:]),
            'unsupported installed path')
    return path

def flags_ok(flags):
    return isinstance(flags,list) and all(
        flag=='-pthread' or (flag.startswith('-D') and prep.DEFINE.fullmatch(flag[2:]))
        for flag in flags)

def local_notices(archives):
    """Informational Debian ownership hints. Never infer permissions or run package scripts."""
    import subprocess
    def query(*args):
        return subprocess.run(['/usr/bin/dpkg-query',*args],capture_output=True,
                              env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},text=True,
                              timeout=5,check=True).stdout.strip()
    result = {}
    for archive in sorted(set(archives)):
        record = result[archive] = {'status':'unresolved'}
        try:
            owner,sep,path = query('-S',archive).partition(': ')
            name = owner.split(':')[0]
            if path!=archive or not re.fullmatch(r'[a-z0-9][a-z0-9+.-]+(?::[a-z0-9-]+)?',owner):
                continue
            version = query('-W','-f=${Version}',owner)
            record.update(package=owner,version=version,status='notice unavailable')
            notice = Path('/usr/share/doc')/name/'copyright'
            data = prep.read(prep.system_path(notice),2*1024*1024)
            record.update(status='manual review required',notice=str(notice),
                          notice_sha256=prep.sha(data))
        except (OSError,ValueError,subprocess.SubprocessError):
            continue
    return result

class SourceBindings:
    def __init__(self,root,rel):
        self.root,self.rel = root,rel
        self.lock = PackageContext().verify(root)
        self.prepared = Prepared(root,rel,self.lock)
        require(self.prepared.shared is None,"shared preparations cannot be exported as static source")
        receipt = prep.verified_receipt(root,prep.project_path(root,rel,'.json'))
        require(prep.sha(prep.json_bytes(receipt))==self.prepared.original[2],'receipt changed')
        spec = prep.json_file(prep.project_path(root,receipt['project_spec'],'.json'))
        gcc = str(prep.system_path(prep.GCC))
        require(receipt['inputs'][1]['path']==gcc,'expected installed GNU driver')
        self.files,self.system,self.bindings = {},{},[]
        self.observe(receipt['inputs'][1:])
        for index,(src,item) in enumerate(zip(spec['bindings'],receipt['bindings'])):
            self.add(index,src,item)
        require(len(self.system)<=4096,'too many installed inputs')
        self.files['system.sha256'] = ''.join(
            pin+'  '+path+'\n' for path,(pin,_) in sorted(self.system.items())).encode()
        self.info = dict(format=1,mode='rebuild-static-relocatable',
            toolchain=receipt['toolchain'],driver=gcc,
            receipt_sha256=self.prepared.original[2],
            native_lock_sha256=self.prepared.original[1],
            spec_sha256=receipt['inputs'][0]['sha256'],
            inputs='system.sha256',bindings=self.bindings,
            archives=local_notices(lib for b in self.bindings for lib in b['static_archives']),
            license_review='required for generated code, runtime headers, adapters and linked libraries')
        self.header = b'\n'.join(self.prepared.entries[s][1]
                                  for s in sorted(self.prepared.entries))+b'\n'

    def observe(self,rows):
        for row in rows:
            if row['scope']=='system':
                path = safe_path(row['path'])
                value = row['sha256'],safe_path(row['resolved'])
                require(self.system.setdefault(path,value)==value,'inconsistent system input')

    def add(self,i,src,item):
        require(src['objects']==[],'cannot export prebuilt objects')
        files = item['input_files']
        project = {r['path']:r['sha256'] for r in files if r['scope']=='project'}
        allowed = {src['source'],src['header']}
        if src['scope']!='project':
            allowed.add(layout_names.lock(self.root))
        require(set(project)==allowed,'adapter needs extra project files')
        self.observe(files)
        require(flags_ok(item['compile_flags']) and item['link_flags'] in ([],['-pthread']),
                'unsupported build flags')
        require(item['pkg_config']==src['pkg_config'],'dependency list mismatch')
        for lib in item['static_archives']:
            require(safe_path(lib) in self.system and lib.endswith('.a'),'unverified archive')
        row = {k:item[k] for k in ('scope','compile_flags','link_flags','pkg_config','static_archives')}
        row.update(symbols=src['symbols'],package_sha256=src['package_sha256'],
                   resources=src.get('resources',{}),object_sha256=item['object']['sha256'],
                   object='binding-'+str(i)+'.o')
        require(Path(src['source']).parent==Path(src['header']).parent,
                'adapter and public header must be adjacent')
        for kind,ext in [('source','.c'),('header','.h')]:
            path = prep.project_path(self.root,src[kind],ext)
            require(prep.IDENT.fullmatch(path.stem) and len(path.name)<=64,
                    'unsupported adapter filename')
            data = prep.read(path)
            require(prep.sha(data)==project[src[kind]],'adapter changed')
            row[kind] = 'bridge'+str(i)+'/'+path.name
            self.files[row[kind]] = data
        self.bindings.append(row)

    def bundle(self):
        bundle = Prepared(self.root,self.rel,self.lock)
        require(bundle.original==self.prepared.original,'preparation changed across roots')
        return bundle

    def check(self):
        return ['(cd "$$d" && sha256sum --strict --quiet -c system.sha256)'] + [
            'test "$$(/usr/bin/realpath '+path+')" = '+target
            for path,(_,target) in sorted(self.system.items()) if path!=target]

    def commands(self):
        gcc = '/usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C SOURCE_DATE_EPOCH=0 '+self.info['driver']
        commands = self.check()
        for i,row in enumerate(self.bindings):
            src = '"$$d/'+row['source']+'"'
            obj = '"$$d/binding-'+str(i)+'-bridge.o"'
            target = '"$$d/'+row['object']+'"'
            commands += [
                ' '.join([gcc,'-std=c11 -Wall -Wextra -Werror -O2',*row['compile_flags'],
                          '-c',src,'-o',obj]),
                ' '.join([gcc,'-r',*row['link_flags'],obj,*row['static_archives'],'-o',target]),
                '(cd "$$d" && echo "'+row['object_sha256']+'  '+row['object']+
                '" | sha256sum --strict --quiet -c -)']
        return commands+self.check()

    def objects(self):
        return ['"$$d/'+b['object']+'"' for b in sorted(self.bindings,key=lambda b:b['scope'])]
