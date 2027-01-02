"""Selected compiler special-call forms, not a synthesized type checker.

Type variables are schematic and constraints deliberately bounded. The
compiler still decides concrete type and ownership admissibility. The fixed
signature catalog remains a separate backward-compatible view.
"""
import effect_report
import numeric_codegen
import parts_codegen
import order_codegen
import vector_edits
import wire_vectors
import wire_float_vectors
import byte_ring_codegen
import gzip_encoder_codegen
import buffer_stdout_codegen
import task_codegen
import json_codec

def rows(compiler, origin):
    results=[]
    def form(syntax,arity,example=None):
        row={'syntax':syntax,'arity':list(arity) if isinstance(arity,tuple) else [arity,arity]}
        if example:row['example']=example
        return row
    def entry(name,forms,constraints,source=compiler,decl='Parser.expr / Emit.expr',effects=None,secondary=None):
        forms=[forms] if isinstance(forms,dict) else forms
        known=name in effect_report.PLAIN or name in ('json_decode','json_encode')
        if effects is None:
            category=effect_report.CLASS.get(name)
            effects=[category] if category else []
        row={'id':'builtin::'+name,'name':name,'kind':'intrinsic-form',
             'forms':forms,'constraints':constraints,'source':origin(source,decl),
             'effect_categories':effects,
             'effect_classification':'classified' if effects else 'no-category' if known else 'unknown'}
        if secondary:row['additional_sources']=[origin(m,d) for m,d in secondary]
        results.append(row)
    entry('format',form('format(template: literal str, ...fields) -> str',(1,65),'format("item {:04}: {}",7u16,"ready")'),[
        'Literal template only; 0–64 fields, exactly one argument per field.',
        '{} accepts str, bool, i64, i8/i16/i32, u8/u16/u32/u64, f64. For f32 use f32_text(value) first.',
        '{:0N} pads integers to minimum width 1–1024 including any sign; {{ and }} escape braces.'
    ],numeric_codegen,'fields / render')
    payload='T must be a supported result payload; ordinary owned vector results are limited to vec<i64>, vec<f64>, vec<bool>, vec<str>.'
    for name,typ,example in (('ok','value: T','ok<i64>(42)'),('err','message: str','err<i64>("invalid")')):
        entry(name,form(f'{name}<T>({typ}) -> result<T>',1,example),[
            'Explicit <T> syntax, not ::<T> and not inferred from return type.',payload
        ])
    entry('is_ok',form('is_ok(r: result<T>) -> bool',1,'is_ok(parse_i64("42"))'),['T is inferred from the argument.'])
    entry('value',form('value(r: result<T>) -> T',1,'value(ok<i64>(42))'),['T is inferred; traps on an unsuccessful result. Check is_ok first.'])
    entry('error',form('error(r: result<T>) -> str',1,'error(err<i64>("invalid"))'),['T is inferred; traps on a successful result. Check is_ok first.'])
    vecs='Supported vector elements include integer types, f32/f64, bool, str, enums and admissible user records; not arbitrary nested containers.'
    entry('vec_new',form('vec_new<T>() -> vec<T>',0,'vec_new<i64>()'),['Explicit <T> syntax.',vecs])
    entry('vec_filled',form('vec_filled<T>(count: i64, value: T) -> result<vec<T>>',2,'vec_filled<i64>(4,0)'),[
        'Explicit <T>; scalar elements i64, f64, bool, str, f32, seven fixed-width integer types, or an exact nominal enum. Negative count or allocation-size overflow is an error.'
    ],effects=['mutable_collection'])
    entry('read_vector',form('read_vector<T>(data: str, offset: i64, count: i64, big_endian: bool) -> result<vec<T>>',4),['Explicit i8/i16/i32/i64/u8/u16/u32/u64/f32/f64. Complete byte bounds and representational allocation size checked; fresh owned vector, arbitrary byte alignment and explicit byte order. Nonfinite floating wire values return error with no partial vector. Signed zeros and subnormals preserved. No record, worker or FFI extension.'],wire_vectors,'lower / generate',effects=['mutable_collection'],secondary=[(wire_float_vectors,'read / write')])
    entry('buffer_write_vector',form('buffer_write_vector<T>(out: buffer, src: vec<T>, big_endian: bool) -> result<i64>',3),['Exact typed numeric vector. Append explicit-endian bytes and return bytes written, not element count. Nonfinite floating values and representational overflow return error without buffer mutation; allocator exhaustion remains fatal. No record, worker or FFI extension.'],wire_vectors,'lower / generate',effects=['mutable_collection'],secondary=[(wire_float_vectors,'read / write')])
    entry('vec_reuse',form('vec_reuse<T>() -> vec<T>',0,'vec_reuse<str>()'),[
        'Explicit <T>; str or admissible plain records containing string fields.'
    ],effects=['mutable_collection'])
    vector_overloads='V is vec<T>, vec_i64 or vec_str; infer element T from V (legacy types remain distinct).'
    for name,syntax,arity,notes in (
        ('push','push(v: V, x: T) -> void',2,['Appends one value of the vector element type.']),
        ('get','get(v: V, index: i64) -> T',2,['Zero-based index; traps on out of bounds.']),
        ('try_get','try_get(v: V, index: i64) -> result<T>',2,['Zero-based index; returns an error on out of bounds.']),
        ('set','set(v: V, index: i64, x: T) -> void',3,['Zero-based index; legacy vec_str is not supported by set; use vec<str>.']),
        ('length','length(v: V) -> i64',1,[]),
        ('same_vec','same_vec(a: V, b: V) -> bool',2,['Same vector identity, not structural equality. Both arguments must have the same vector type.']),
    ):
        entry(name,form(syntax,arity),[vector_overloads,*notes])
    entry('try_pop',form('try_pop(v: V) -> result<T>',1),[vector_overloads,'Plain data element required; empty vector returns an error.'],vector_edits,'lower')
    entry('try_extend',form('try_extend(dst: V, src: V) -> result<i64>',2),[vector_overloads,'Same vector type, plain scalar/text/enum/nominal-record elements or direct payload enums. Append the original source sequence, including self-append, returning appended count. Representational allocation overflow returns error without mutation; existing fatal allocator exhaustion policy.'],vector_edits,'extend_lower',effects=['mutable_collection'])
    entry('try_insert',form('try_insert(v: V, index: i64, x: T) -> result<i64>',3),[vector_overloads,'Plain data or direct payload enum; index in [0,length(v)]. Returns inserted index; invalid index or representational capacity overflow returns error without mutating the vector.'],vector_edits,'indexed_lower')
    entry('try_remove',form('try_remove(v: V, index: i64) -> result<T>',2),[vector_overloads,'Plain data or direct payload enum; index in [0,length(v)). Returns removed value; preserves order.'],vector_edits,'indexed_lower')
    entry('try_swap_remove',form('try_swap_remove(v: V, index: i64) -> result<T>',2),[vector_overloads,'Plain data or direct payload enum; index in [0,length(v)). Returns removed value; replaces its slot with the prior last element.'],vector_edits,'indexed_lower')
    entry('vec_swap',form('vec_swap(v: V, a: i64, b: i64) -> void',3),[vector_overloads,'Plain data element required; zero-based indices must both be valid.'],vector_edits,'lower')
    entry('sort',[form('sort(v: V) -> void',1),form('sort(v: vec<R>, field: str) -> void',2),form('sort(v: vec<R>, field: str, descending: bool) -> void',3)],['V is a numeric or string vector. Scalar sorts mutate in place; strings use byte order.','Record R is plain nominal data; field is a compile-time literal path to an ordered scalar or text key. Record ordering is stable, ascending unless descending is true.'],order_codegen,'lower')
    for name in ('lower_bound','upper_bound'):
        entry(name,[form(f'{name}(v: vec<K>, key: K) -> i64',2),form(f'{name}(v: vec<K>, key: K, descending: bool) -> i64',3),form(f'{name}(v: vec<R>, field: str, key: K) -> i64',3),form(f'{name}(v: vec<R>, field: str, key: K, descending: bool) -> i64',4)],['Ordered native numeric or text keys, including legacy scalar vectors. Record field must be literal nested field path on plain nominal data. Input must already be sorted consistently; no scan or mutation. Returns an index in [0,length(v)].'],order_codegen,'bound_lower')
    entry('sort_str',form('sort_str(v: vec_str | vec<str>) -> void',1),['Sorts in place using byte order. The legacy fixed declaration is separately visible.'],order_codegen,'lower')
    entry('buffer_stdout_write',form('buffer_stdout_write(b: buffer) -> result<i64>',1),['Writes and flushes stdout synchronously; reports byte count or error, without consuming the buffer. Failure may have emitted a prefix; no retry or transaction guarantee.'],buffer_stdout_codegen,'lower')
    for name,(params,result) in byte_ring_codegen.OPS.items():
        labels={'byte_ring_new':('capacity',),'byte_ring_length':('q',),'byte_ring_space':('q',),'byte_ring_append':('q','data'),'byte_ring_peek':('q','count'),'byte_ring_take':('q','count'),'byte_ring_discard':('q','count'),'byte_ring_byte':('q','index'),'byte_ring_find':('q','byte','start')}
        signature=name+'('+', '.join(label+': '+t for label,t in zip(labels[name],params))+') -> '+result
        entry(name,form(signature,len(params)),['Fixed bounded region-owned byte FIFO. Capacity1..1048576; operations validate before mutation, read results are independent owned byte snapshots; no worker or live-policy sharing.'],byte_ring_codegen,'lower')
    for name,(params,result) in gzip_encoder_codegen.OPS.items():
        labels={'gzip_encoder_begin':('level',),'gzip_encoder_write':('encoder','out','data'),'gzip_encoder_finish':('encoder','out'),'gzip_encoder_abort':('encoder',)}
        signature=name+'('+', '.join(label+': '+t for label,t in zip(labels[name],params))+') -> '+result
        entry(name,form(signature,len(params)),['Region-owned single-member gzip; level -1 or 0..9; write accepts up to 1 MiB, returns output bytes appended. Finish writes trailer and closes. Codec errors restore logical output length and poison encoder; no implicit I/O or worker/live-policy sharing. Linux GNU scope.'],gzip_encoder_codegen,'lower')
    entry('map_new',[form('map_new<T>() -> map<T>',0,'map_new<i64>()'),form('map_new<str,T>() -> map<T>',0),form('map_new<i64,T>() -> map<i64,T>',0,'map_new<i64,str>()')],['Explicit <T> is the value type; shorthand keys are str. Two-argument forms take concrete str or i64 keys. Values must be plain scalar/string/record data or a direct payload enum.'])
    for name,syntax,arity,note in (
        ('map_store','map_store(m: map<T>, key: str, value: T) -> void',3,'Insert or replace.'),
        ('map_add','map_add(m: map<T>, key: str, value: T) -> bool',3,'Insert only; false if the key exists.'),
        ('map_find','map_find(m: map<T>, key: str) -> result<T>',2,'Missing key is a result error.'),
        ('map_erase','map_erase(m: map<T>, key: str) -> bool',2,'Returns whether the key was removed.'),
        ('map_keys','map_keys(m: map<T>) -> vec<str>',1,'Returns a fresh sorted key vector.'),
        ('map_keys_unordered','map_keys_unordered(m: map<T>) -> vec<str>',1,'Returns a fresh owned key snapshot in unspecified order; no sorting or stable-order guarantee.'),
        ('map_range_keys','map_range_keys(m: map<T>, low: str, high: str) -> vec<str>',3,'Returns owned sorted keys in the half-open interval [low, high). Empty for low >= high.'),
        ('map_length','map_length(m: map<T>) -> i64',1,'Number of entries.'),
        ('map_accumulate','map_accumulate(m: map<T>, key: str, initial: T, delta: D, worker: fn(T,D)->T) -> void',5,'Named top-level worker; plain immutable D. Worker receives existing value or initial and delta, and its result is stored. Payload enum values are not supported.'),
    ):
        if name=='map_range_keys':
            entry(name,[form(syntax,arity),form('map_range_keys(m: map<i64,T>, low: i64, high: i64) -> vec<i64>',arity)],['Value T and key kind are inferred from the map; keys are str or i64.','Keys are sorted in native signed order for i64; ranges are half-open.',note])
        else:
            native=syntax.replace('m: map<T>','m: map<i64,T>').replace('key: str','key: i64')
            if name in ('map_keys','map_keys_unordered'):native=native.replace('vec<str>','vec<i64>')
            entry(name,[form(syntax,arity),form(native,arity)],['Value T and key kind are inferred from the map; keys are str or i64.',note])
    for name,syntax,arity,notes in (
        ('split_whitespace','split_whitespace(text: str) -> vec<str>',1,['ASCII whitespace only; collapses runs.']),
        ('split','split(text: str, separator: str) -> vec<str>',2,['Exact byte separator; empty separator traps.']),
        ('try_split','try_split(text: str, separator: str) -> result<vec<str>>',2,['Exact byte separator; empty separator returns an error.']),
        ('join','join(fields: vec<str> | vec_str, separator: str) -> str',2,['Separator may be empty; returned text is independent of later vector changes.']),
        ('replace_all','replace_all(text: str, search: str, replacement: str) -> str',3,['Nonoverlapping byte matches; empty search or size overflow traps.']),
        ('try_replace_all','try_replace_all(text: str, search: str, replacement: str) -> result<str>',3,['Nonoverlapping byte matches; empty search or size overflow returns an error.']),
    ):
        entry(name,form(syntax,arity),notes,parts_codegen,'OPS / lower')
    json_names={'json_decode':('text',),'json_encode':('value',),'json_append':('text','output'),'json_encode_array':('values',)}
    for name,labels in json_names.items():
        params,result=json_codec.signature(name,'T')
        args=', '.join(f'{label}: {typ}' for label,typ in zip(labels,params))
        notes=['Explicit <T> schema; supported scalar types are i64, the seven fixed-width integers, f32, f64, bool, str, plus admissible enums, records and field/array encodings. Fixed-width integers require exact integer tokens at the native type range. Finite f32 parses decimal directly with round-to-nearest binary32 precision and writes roundtrippable decimal text; f32 and integer optional/frozen values follow the existing field/array rules.', 'Check the result; T and nested members must satisfy compiler schema/ownership checks.']
        if name=='json_append':notes.append('Appends parsed elements to the supplied vector.')
        entry(name,form(f'{name}<T>({args}) -> result<{result}>',len(params)),notes,json_codec,'signature / schema / lower',effects=['mutable_collection'] if name in ('json_append','json_encode_array') else [])
    entry('parallel_map',form('parallel_map(input: vec<T>, worker: fn(T)->R, workers: i64) -> vec<R>',3),[
        'Named top-level worker; immutable data input and compatible scalar/plain-data result. No worker file reading; native integer widths and f32 admitted when all worker boundary payloads are numeric/bool, plain enums or recursively non-reference nominal records.'
    ],effects=['tasks','mutable_collection'])
    entry('parallel_read_map',form('parallel_read_map(paths: vec<str>, worker: fn(str)->R, workers: i64) -> vec<R>',3),[
        'Named top-level worker; i64/bool or compatible non-reference POD result. Only allowed local file-read effects and compiler worker restrictions; seven non-i64 integer widths excluded, f32 outside documented worker support.'
    ],effects=['tasks','mutable_collection'])
    entry('parallel_try_map',[
        form('parallel_try_map(input: vec<T>, worker: fn(T)->result<R>, workers: i64, timeout_ms: i64, output: vec<R>) -> result<i64>',5),
        form('parallel_try_map(input: vec<T>, worker: fn(T,C)->result<R>, workers: i64, timeout_ms: i64, output: vec<R>, context: C) -> result<i64>',6),
        form('parallel_try_map(count: i64, worker: fn(i64,C)->result<R>, workers: i64, timeout_ms: i64, output: vec<R>, context: C) -> result<i64>',6),
    ],[
        'Named top-level worker, not a callable value; compatible plain immutable input/context/output; native integer widths and f32 admitted when all worker boundary payloads are numeric/bool, plain enums or recursively non-reference nominal records.',
        '1–8 workers, timeout 0–600000 ms (0 disables deadline), at most 65536 items; output starts empty. Indexed form supplies indices 0..count-1.',
        'Returns output count or task error. Check result before using output; cancellation is cooperative and worker effect restrictions apply.'
    ],compiler,'Emit.expr: parallel_try_map',effects=['tasks','mutable_collection'],secondary=[(task_codegen,'shared / generate')])
    return results
