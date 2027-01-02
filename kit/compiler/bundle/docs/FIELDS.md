# Splitting and joining fields

    let words:vec<str>=split_whitespace("  red\t blue ");
    sort(words);
    print(join(words,","));
    let parts:vec<str>=split("a::::b::","::");
    print(join(parts,"/"));

The two printed strings are `blue,red` and `a//b/`. Everything operates on bytes, including embedded zero bytes. No locale, quoting, regular expression or automatic Unicode whitespace handling is implied.

* split_whitespace(text) returns a new vec<str>. It collapses runs of ASCII space and bytes 9 through 13 and skips leading and trailing runs. Empty or all-blank input produces zero fields.
* split(text, separator) uses exact, left-to-right, non-overlapping matches. Adjacent delimiters and both ends preserve empty fields. Empty input has one empty field. An empty separator traps. Use try_split(text, separator) for a result<vec<str>> with the error `empty separator` instead. Memory exhaustion retains the runtime's existing behavior.
* join(fields, separator) accepts vec<str> or legacy vec_str, including reusable vectors. It puts the separator between fields and returns an immutable string independent of subsequent changes. Empty separators are valid here. Joining zero fields yields an empty string.

The returned vector is mutable. Its descriptors normally share a single immutable snapshot owned by the current region or an ancestor. The runtime uses its existing slab sharing policy or copies the input. Existing region escapes and promotion rules still apply. For a long stream use a short arena per row. For a very large input, retaining the vector may keep the entire snapshot. A compile-time C comparison mode LT_PARTS_COPY instead inserts each field with ordinary owned push. There is no user-facing storage switch. Multi-byte splitting uses a linear prefix table with one size_t per delimiter byte if a match can fit. Joining checks the total before allocation. The split and join operations are classified mutable_collection and do not grant worker access. Existing declarations with the same names take precedence in their own modules.

See the source and test receipts in the private 1.4.0 update. Use the standard monolithic build for stdin and files with streaming restrictions. Local GNU/Linux is the tested host.

## Literal substitution

    let path:str=replace_all("root::a::b","::","/");
    print(path);

replace_all(text, search, replacement) constructs an immutable string. It replaces non-overlapping left-to-right matches in the original bytes. New bytes are never matched again. An empty replacement removes matches. A missing match leaves the byte sequence unchanged. An empty search is an error. Use try_replace_all for a result<str> with a recoverable empty-search or size-overflow error. The direct form traps on either error. Out-of-memory behavior remains unchanged.

A single-byte pattern uses memchr. Longer patterns share a prefix matcher with split. If the replacement width differs, a first pass computes the exact size with overflow checks. No field vector is needed. Either overload preserves the original input. Valid UTF-8 input and complete UTF-8 search and replacement sequences retain UTF-8 validity. Operations on arbitrary byte fragments can split encoded characters. No normalization or regular-expression processing is performed.

For lexicographic byte order use cmp(a,b) compared with zero. Direct relational operators on strings remain unsupported and now suggest cmp. Equality still uses eq.

Splitting and joining are mutable_collection operations. Substitution returns plain text and is classified as a pure operation in the effects report. Worker permissions are unchanged.


## Nested concatenation

`concat(a,b)` returns an immutable owned byte string. In ordinary native lowering, a nested tree of resolved builtin `concat` calls with at least three leaves may combine those byte spans in one result allocation. The compiler conservatively accepts only audited immutable expressions and preserves the original checked length operations and leaf evaluation order. It falls back to the prior binary concatenation for effectful or unresolved leaves, ordinary user calls, shadowed built-ins and out-of-scope tree shapes. Stored, returned and aggregate-inserted strings keep their ordinary lifetime and region rules. Empty strings, embedded NUL and non-UTF-8 bytes retain exact byte semantics.

This does not fuse separate statements or loop-carried concatenation. Use an explicit buffer for repeatedly growing a value, especially in loops. The optimization does not change the public API, effects or host support boundary. It can reduce intermediate copies and peak storage for large nested strings; small or I/O-dominated programs need not become faster.

Constructed immutable bytes from concat, fused concatenation, join and literal
replacement can share the existing current-region string slab. Results still
have their original region lifetime; mutable scratch remains separately owned.
Large results retain separate allocations, and a nested arena without a
string slab retains individual allocations rather than allocating a full slab
for a possibly single small result. This can reduce allocator work and metadata
for retained collections of constructed strings. It is not a guarantee of a
runtime or memory win for streaming, I/O-dominated or tiny programs.

### Short immutable ownership reuse

The experimental monolithic profile is explicit and ordinary default
code keeps the previous ownership path and layout:

    portal compiler build app.portal --short-span-reuse -o app

On the qualified Linux x86-64 GNU GCC/Clang build, this profile can
retain short nonempty spans that are
already inside a live destination (or ancestor) immutable string
slab. The proof examines no more than four owner regions and eight
actual slab ranges. A conservative address envelope on each linked
slab suffix can rule out impossible membership before inspecting the
list; it is not an ownership proof. The exact allocated-and-used span
and its independently longer-lived region must match before sharing.
Unlinked or younger spans, mutable builders, individually retired map
cells and reader buffers still copy unless covered by an existing
independent proven path. Whole dedicated slab transfer retains the
existing long-value proof and updates the new link's envelope.

Typed map field storage uses the same short-span proof when the
backing immutable slab independently outlives the entry; replacement,
erasure and outstanding old readers retain their existing rules.
There are no new borrowed values, public layout, mutable cache or
cross-thread sharing permissions. The compiler's copy-only comparison
mode and default paths retain their former slab layout and copy policy.
Direct ordinary, typed and graph-v1 monolithic build/check/emit-c
are supported; partitioned/incremental, live-policy, prepared/local
native, debug, retained-session, project/cache and distribution routes
are not qualified with this option. Build/check on other target triples
reject the profile. Use the matching source kit for generated C. This
is not a new stable ABI or public binary format. Misses still copy. The bounded proof reduces redundant
copies for some immutable data pipelines; it does not imply a uniform
speedup for short-lived/generated strings or I/O-bound applications.

In the exercised local suite of six ordinary application shapes, three
text ingestion/collection applications showed repeatable CPU and
peak resident memory reductions with both GCC and Clang. A sequential
typed JSON importer showed a small GCC slowdown (and Clang parity);
literal-heavy generated output and numeric parsing were near parity
with the final range rejection guard. Measure your own workload;
this is why the option is not the default.
