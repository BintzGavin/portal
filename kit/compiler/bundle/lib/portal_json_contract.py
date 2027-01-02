"""Structural JSON contracts of actual checked Portal codec instances.

The compiler, not source spelling or a projected parser, decides which concrete
types/operations exist. No application is executed and no data sample is read.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

import frozen_arrays as arrays
import presence
import fixed_widths as fw
from portal_frontend import compiler_session, lower_callable_project, PackageContext
from portal_local_closure import LocalEmit
from portal_impact import snapshot, fingerprint, encode
import portal_workspace as workspace

SCHEMA='https://json-schema.org/draft/2020-12/schema'
MAX_ROOTS=128
MAX_CONTRACTS=128
MAX_REPORT_BYTES=2*1024*1024
MAX_VALUES=1024
MAX_DEPTH=64
BATCH_LIMIT=262144

class Shape:
    def __init__(self,em,root_name,inputs):
        self.em=em;self.root_name=root_name;self.values=0
        self.modules={}
        for path in inputs:
            key=sha256(path.encode()).hexdigest()[:24]
            self.modules.setdefault(key,[]).append(path)

    def nominal(self,t):
        result={'x-portal-typeIdentity':t}
        match=re.fullmatch(r'__m_([0-9a-f]{24})_([A-Za-z_][A-Za-z0-9_]*)',t)
        if match:
            candidates=self.modules.get(match.group(1),())
            if len(candidates)==1:result['x-portal-declaration']={'module':candidates[0],'name':match.group(2)}
        elif re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',t) and not t.startswith(('__g_','__pc_','__m_')):
            result['x-portal-declaration']={'module':self.root_name,'name':t}
        return result

    def of(self,t,depth=0):
        self.values+=1
        if depth>MAX_DEPTH or self.values>MAX_VALUES:raise ValueError('checked JSON shape exceeds contract expansion bound')
        identity={'x-portal-typeIdentity':t}
        if arrays.is_array(t):
            return {'type':'array','items':self.of(arrays.inner(t),depth+1),'maxItems':BATCH_LIMIT,
                    'x-portal-storage':'frozen-array',**identity}
        if presence.optional(t):
            return {'anyOf':[{'type':'null'},self.of(presence.inner(t),depth)],'x-portal-presence':'absent only as an omitted record member',**identity}
        if t=='i64' or t in fw.WIDTHS:
            signed=t[0]=='i';lo,hi=fw.limits(t)
            return {'type':'integer','minimum':lo,'maximum':hi,'x-portal-integerToken':{
                    'minimumDecimal':str(lo),'maximumDecimal':str(hi),'negativeZero':'accepted as zero' if signed else 'rejected',
                    'syntax':'unquoted decimal integer token; no fraction or exponent'},**identity}
        if t in ('f32','f64'):
            return {'type':'number','x-portal-float':{'representation':'binary32' if t=='f32' else 'binary64','finite':True,'conversion':'native floating-point conversion'},**identity}
        if t=='bool':return {'type':'boolean',**identity}
        if t=='str':return {'type':'string',**identity}
        if t in self.em.payload_enums:raise ValueError('checked payload enum has no typed JSON contract')
        if t in self.em.enums:
            return {'type':'string','enum':list(self.em.enums[t]),**self.nominal(t)}
        if t not in self.em.records or t in self.em.native_records or t.startswith('__pc_sig_'):
            raise ValueError('unrecognized checked JSON payload type '+t)
        fields=self.em.records[t]
        return {'type':'object','properties':{n:self.of(ft,depth+1) for n,ft in fields.items()},
                'required':[n for n,ft in fields.items() if not presence.optional(ft)],
                'additionalProperties':False,**self.nominal(t)}

def contracts(em,root_name,inputs):
    grouped={}
    for op,t in sorted(em.json_ops):
        if op not in ('json_decode','json_encode','json_append','json_encode_array'):
            raise ValueError('unrecognized checked JSON codec operation '+op)
        batch=op in ('json_append','json_encode_array')
        key=('batch' if batch else 'value',t)
        grouped.setdefault(key,[]).append({'name':op,'document':'input' if op in ('json_decode','json_append') else 'output'})
    if len(grouped)>MAX_CONTRACTS:raise ValueError('checked root exceeds 128 distinct JSON contracts')
    result=[];size=0
    for (kind,t),operations in sorted(grouped.items()):
        shape=Shape(em,root_name,inputs).of(t)
        if kind=='batch':
            shape={'type':'array','items':shape,'maxItems':BATCH_LIMIT,'x-portal-storage':'vector-batch'}
        schema={'$schema':SCHEMA,**shape}
        item={'wireKind':kind,'typeIdentity':t,'operations':operations,
              'schemaDigest':fingerprint(schema),'schema':schema}
        size+=len(encode(item).encode())
        if size>MAX_REPORT_BYTES:raise ValueError('checked JSON contract shapes exceed 2 MiB')
        result.append(item)
    return result

def collect(root,entry,read_source=None):
    used=set()
    def read(path):
        path=path.resolve();used.add(path.relative_to(root).as_posix())
        return read_source(path) if read_source is not None else path.read_text(encoding='utf8')
    with compiler_session():
        foreign={}
        program=lower_callable_project(entry,root,read,foreign)
        emitter=LocalEmit(program,foreign)
        emitter.compile()
        # The original checked emitter includes concrete bodies even when the
        # final native link view prunes them. This is checked, not live reachability.
        result=contracts(emitter,entry.relative_to(root).as_posix(),used)
    return sorted(used),result

def analyze(root,module=None):
    sdk=Path(__file__).resolve().parents[1]
    # These structural bounds correspond to the actual current codec runtime.
    # A future runtime limit change must deliberately review this projection.
    dom=(sdk/'lib/json_dom_runtime.h').read_text().splitlines()
    frozen=(sdk/'lib/frozen_arrays.py').read_text().splitlines()
    if '#define JD_MAX_BYTES ((size_t)16777216)' not in dom or '#define JD_MAX_NODES ((size_t)262144)' not in dom or '#define FA_COUNT ((size_t)262144)' not in frozen:
        raise ValueError('native JSON runtime limits changed; review contract projection')
    with tempfile.TemporaryDirectory(prefix='portal-json-contracts-') as temp:
        stage=Path(temp).resolve()/'inputs'
        if stage.is_relative_to(root):raise ValueError('place temporary storage outside the project')
        files=snapshot(root,stage)
        desc=workspace.manifest_data(stage)
        if not isinstance(desc,dict) or desc.get('edition')!='graph-v1' or 'native' in desc:
            raise ValueError('JSON contracts requires a graph-v1 project without native bindings')
        _,entry,tests=workspace.read_manifest(stage,graph=True)
        candidates=[entry,*tests]
        if module is not None:
            candidates=[p for p in candidates if p.relative_to(stage).as_posix()==module]
            if not candidates:raise ValueError('--module must name an exact manifest entry or test root')
        if len(candidates)>MAX_ROOTS:raise ValueError('too many roots; select one exact --module')
        PackageContext().verify(root)
        rows=[];count=0;report_bytes=0
        for source in candidates:
            name=source.relative_to(stage).as_posix()
            used,shapes=collect(stage,source)
            count+=len(shapes)
            if count>MAX_CONTRACTS:raise ValueError('too many checked JSON contracts; select one exact --module')
            row={'root':name,'sha256':files[name],'inputs':[{'path':p,'sha256':files[p]} for p in used],'contracts':shapes}
            report_bytes+=len(encode(row).encode())
            if report_bytes>MAX_REPORT_BYTES:raise ValueError('JSON contract report exceeds 2 MiB; select one exact --module')
            rows.append(row)
        if snapshot(root)!=files or snapshot(stage)!=files:raise ValueError('project changed during JSON contract lookup')
        report={'schema':'portal-json-contracts-1','mode':'graph-v1','revision':fingerprint(files),
                'sdkManifestSha256':sha256((sdk/'SHA256SUMS').read_bytes()).hexdigest(),
                'scope':'checked concrete typed JSON codec instances in selected roots; not a runtime reachability or endpoint inventory',
                'validation':'Schema objects are standalone structural projections, not sufficient for native validation. x-portal-* fields are descriptive annotations, not standard validation assertions.',
                'nativeConstraints':[
                    'Native decoder accepts a single UTF-8 JSON document of at most 16 MiB, rejects invalid escapes, duplicate/unknown/missing required record fields and trailing data.',
                    'Integer fields require decimal integer tokens, not fractions or exponents; unsigned fields reject a negative sign including -0. Decimal bound strings preserve exact identity for clients whose JSON numbers cannot hold 64-bit integers.',
                    'Floating values undergo native finite binary32 or binary64 conversion. Schema number is a structural constraint, not an exact rounding/overflow oracle.',
                    'Frozen arrays and vector-batch documents have item bounds; native storage, nesting, allocation and output-byte bounds can additionally reject a structurally valid document.',
                    'Absent optional fields are omitted in record encoding; null and present are distinct. Missing outside a record member is not a JSON value.'
                ],'roots':rows}
        if len(encode(report).encode())>MAX_REPORT_BYTES:raise ValueError('JSON contract report exceeds 2 MiB; select one exact --module')
        return report

def pack_agent(report):
    """Lossless table representation for agent context, not a standalone schema.

    Numeric references address only this packet's tables. Each schema can be
    reconstructed exactly before being handed to a standard validator.
    """
    if report.get('schema')!='portal-json-contracts-1':
        raise ValueError('unsupported JSON contract report schema')
    file_ids={};files=[]
    node_ids={};nodes=[]
    contract_ids={};packed_contracts=[]

    def file_id(path,sha):
        if path in file_ids:
            i=file_ids[path]
            if files[i]['sha256']!=sha:raise ValueError('inconsistent JSON contract source identity')
            return i
        i=len(files);file_ids[path]=i;files.append({'path':path,'sha256':sha});return i

    def schema_id(schema):
        key=encode(schema)
        if key in node_ids:return node_ids[key]
        row=dict(schema)
        if 'properties' in row:row['properties']={n:schema_id(s) for n,s in row['properties'].items()}
        if 'items' in row:row['items']=schema_id(row['items'])
        if 'anyOf' in row:row['anyOf']=[schema_id(s) for s in row['anyOf']]
        i=len(nodes);node_ids[key]=i;nodes.append(row);return i

    def contract_id(contract):
        key=encode(contract)
        if key in contract_ids:return contract_ids[key]
        if fingerprint(contract['schema'])!=contract['schemaDigest']:
            raise ValueError('inconsistent JSON contract schema digest')
        row={k:v for k,v in contract.items() if k!='schema'}
        row['schemaNode']=schema_id(contract['schema'])
        i=len(packed_contracts);contract_ids[key]=i;packed_contracts.append(row);return i

    roots=[]
    for row in report['roots']:
        if set(row)!={'root','sha256','inputs','contracts'}:
            raise ValueError('unsupported JSON contract root representation')
        roots.append({'root':file_id(row['root'],row['sha256']),
                      'inputs':[file_id(f['path'],f['sha256']) for f in row['inputs']],
                      'contracts':[contract_id(c) for c in row['contracts']]})
    return {'schema':'portal-json-contracts-agent-1',
            'encoding':'Within schemaNodes, properties values, items and anyOf entries are schema node indices. Reconstruct before validation.',
            'reportDigest':fingerprint(report),
            'report':{k:v for k,v in report.items() if k!='roots'},
            'files':files,'schemaNodes':nodes,'contracts':packed_contracts,'roots':roots}


def render(report,style):
    def bounded(text):
        if len(text.encode())>MAX_REPORT_BYTES:raise ValueError('rendered JSON contract exceeds 2 MiB; use compact format or select one exact --module')
        return text
    if style=='agent':return bounded(encode(pack_agent(report)))
    if style=='compact':return bounded(encode(report))
    if style=='json':return bounded(json.dumps(report,indent=2,ensure_ascii=False))
    from portal_guide import safe_text
    lines=[report['scope'],report['validation'],'revision '+report['revision']]
    for row in report['roots']:
        lines.append(row['root'])
        for c in row['contracts']:
            lines.append('  '+c['wireKind']+' '+c['typeIdentity']+'  '+', '.join(x['name'] for x in c['operations']))
            lines.append('  '+json.dumps(c['schema'],ensure_ascii=False,separators=(',',':')))
    lines.extend(report['nativeConstraints'])
    return bounded(safe_text('\n'.join(lines)))
