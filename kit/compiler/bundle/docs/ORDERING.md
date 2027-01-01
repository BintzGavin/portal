# Ordering vectors

Use `sort(rows)` on a mutable vec<i64>, vec<f64>, vec<f32>, vec<str>, any of the seven fixed-width integer vectors, vec_i64 or vec_str. This mutates the same vector. Aliases see the new order. Signed/unsigned integers and finite binary32/binary64 values use native numeric ascending order, without widening. Both floating overloads check every value before reordering; nonfinite input traps. Positive and negative zero compare equal, and their original bit patterns are preserved. Text uses the same unsigned byte order as cmp, including embedded NULs. It has no locale or normalization step. The existing sort_str spelling also accepts vec<str>. Previously valid uses of sort_str on vec_str retain the legacy implementation. No stability guarantee applies to scalar sort. There is no unchecked comparison callback. Records use the explicit literal-field overload below; booleans and immutable arrays remain excluded from scalar ordering. User-defined sort functions retain priority in their own modules.

    let names:vec<str>=map_keys(counts);

The generic map already returns an ascending byte-sorted, owned vector of its key names.

`map_keys` already returns sorted string keys. For a native [integer-key typed map](NUMBERS.md#native-integer-key-typed-maps), the same operation returns a fresh `vec<i64>` in signed ascending order.

For stable custom ordering use a typed or graph-v1 project. Add the local package with `portal add-stdlib collections@0.2.0 --alias col`. The unversioned default stays at 0.1.0. No changes to existing locks are needed unless adopting this function.

    use "pkg:col" as col;
    record Line { sku:str; priority:i64; }
    fn first(a:Line,b:Line)->bool{return a.priority>b.priority;}
    fn main()->i64{
     let rows:vec<Line>=vec_new<Line>();
     push(rows,Line("hat",1));
     push(rows,Line("coat",2));
     col::stable_sort::<Line>(rows,first);
     print(get(rows,0).sku);
     return 0;
    }

The comparator must define a strict weak order and leave the vector unchanged, including through aliases. Comparisons finish before the library begins reordering. Each cycle uses checked swaps. Existing snapshots stay valid and reusable storage moves with its element. Equal priorities retain input order. Use stable_sorted for an independent copy or stable_order for a permutation. Use a plain vector payload accepted by vec_swap and the existing typed callback rules.

Both APIs have worst-case O(n log n) comparisons. Stable custom sorting uses two O(n) index buffers and any comparator work. Already nondecreasing data returns after a linear scan and strictly descending data reverses in place, using constant space and no sort scratch. This applies to generated typed scalar sorts, not the legacy vec_str libc path. Otherwise native scalar merge uses one O(n) temporary array and a parallel owner pointer array for reusable text. Scratch is released before return. If scratch allocation fails, the native scalar helper switches to in-place heap sort before moving any element. This only covers sorting scratch. Vector construction, input and other work still require memory. The separate experimental heap build skips allocating sorting scratch. Legacy vec_str uses libc qsort. Existing allocation failure behavior applies. Neither operation grants concurrent mutation or worker permission. Tested on local Linux.


## Stable record field order

Use `sort(rows, "field")` or `sort(rows, "nested.field", descending)` on a mutable vector of plain nominal records. The field path must be a source string literal naming an existing scalar numeric or immutable string member. All seven fixed widths, i64, f32, f64 and byte strings are valid keys. The optional bool direction is evaluated once after the vector expression; true means descending, false means ascending. For example:

    record Priority { deadline:u64; weight:u16; }
    record Parcel { rank:Priority; label:str; }
    fn main()->i64{
        let rows:vec<Parcel>=vec_new<Parcel>();
        push(rows,Parcel(Priority(7u64,2u16),"B"));
        push(rows,Parcel(Priority(7u64,9u16),"A"));
        sort(rows,"rank.weight",true);
        sort(rows,"rank.deadline");
        print(get(rows,0).label);
        return 0;
    }

This prints A. Record ordering is stable, including equal floating zero keys. Sort by secondary key first, then primary key to produce a stable compound ordering. Aliases see the reordered records; previously obtained owned text remains valid. Reusable storage cells move with their records. The sorting helpers compare native fields directly without closures, conversion, serialized keys or external calls. All floating keys are checked finite before reordering. The general path uses O(n log n) comparisons and O(n) scratch for record payloads and reusable cell pointers; if scratch cannot be allocated, it traps before moving any record. Already ordered and strictly reverse-ordered inputs use constant extra space. The older scalar sort retains its existing allocation-failure fallback and does not guarantee tie stability.

This local overload accepts recursively plain scalar/enum/string record payloads, not resource or optional/frozen wrapper fields, and does not allow arbitrary comparator callbacks, enum/bool key ordering, named-worker permissions or external ABI changes. The existing typed stable comparator library remains available for eligible types requiring other orderings. User declarations named sort retain precedence. Native ordinary, typed and graph-v1 builds and ordinary/graph incremental module paths are exercised.

## Query a range of map keys

`map_range_keys(m: map<T>, low: str, high: str) -> vec<str>` returns a new owned, byte-sorted vector of the current keys in the half-open range `[low, high)`. Equal or reversed bounds return an empty vector. The existing `map_keys` returns all current sorted keys; obtain values via `map_find`. Old result vectors are independent of later map mutations. For `map<i64,T>`, the bounds are i64 and the returned vector contains ascending signed integer keys; both forms use the same half-open interval semantics.

    let keys:vec<str>=map_range_keys(counts,"a","c");

The first valid query (or first after a membership change) scans the hash table capacity C and sorts n live key spans in O(C + n log n) comparisons. A later query with stable membership uses two binary bounds and copies k selected keys: O(log n + k) comparisons, plus the bytes copied and output vector allocation. The internal map-owned index retains high-water storage (16-byte spans on qualified x86-64). Insert/new add and successful erase invalidate; replacing a value, duplicate add and missing erase do not. Unrelated map value types do not get this layout, and an enabled type allocates index storage only when queried.

For repeated range queries this API avoids manually managing a sorted key snapshot and its invalidation. A manually retained snapshot and binary bounds can be faster for stable keys because it avoids creating each owned result. This is an opt-in hash-map range index, not a B-tree or concurrent iterator. Frequent membership updates can rebuild the whole index. The operation has the mutable_collection effect and remains unavailable in worker bodies. Native Linux ordinary, typed, graph-v1 and ordinary/graph incremental paths are supported.
