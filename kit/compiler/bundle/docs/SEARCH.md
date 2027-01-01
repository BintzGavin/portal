# Lookup in a sorted collection

## Native bounds on sorted vectors

Use `lower_bound(v,key[,descending])` and `upper_bound(v,key[,descending])` on already-sorted native numeric or text vectors (including legacy vec_i64 and vec_str). For a plain nominal record vector, use `lower_bound(v,"field.path",key[,descending])` or the matching upper bound. The literal path must name a supported ordered scalar or text field, and the search key must have the exact field type. Both return i64 indices from zero through length(v), not an element; an absent key can return length(v). The optional bool selects descending order.

    record Reading{sequence:u64;value:f32;}
    fn main()->i64{
        let v:vec<Reading>=vec_new<Reading>();
        push(v,Reading(7u64,1.25f32));
        push(v,Reading(7u64,2.5f32));
        push(v,Reading(12u64,3.0f32));
        let first:i64=lower_bound(v,"sequence",7u64);
        let last:i64=upper_bound(v,"sequence",7u64);
        print_i64(last-first);return 0;
    }

This prints 2. Each bound makes logarithmically many native comparisons, does not allocate or mutate the vector, and evaluates the vector, key and optional direction once in source order. Two lower bounds select a half-open key interval; lower and upper for the same key select all occurrences. Use the same [native field sort](ORDERING.md#stable-record-field-order) or another consistent sort before lookup. The helper does not verify the entire sortedness invariant; invalid order gives no useful bound guarantee. A nonfinite floating query or any nonfinite element encountered during the search traps. Normal finite floating values include signed zeros, which compare equal. Unvisited elements are not scanned.

Supported keys are i64, all seven fixed-width integers, f32, f64 and immutable strings with byte order. The record payload must be recursively plain nominal data; no wrapper/resource fields, enum/bool ordering, arbitrary callback or native ABI is introduced. User-defined names retain precedence and existing worker and package boundaries remain. Native ordinary, typed, graph-v1 and ordinary/graph incremental builds are exercised.

## Custom comparator package

Install the pinned source package with `portal add-stdlib search@0.1.0`. The package accepts a vector of records, a search key, a projection that extracts each row's key, and a strict ordering of keys. Use graph-v1 or explicit callable mode.

    use "pkg:search" as search;
    record Reading { timestamp:i64; value:i64; }
    fn stamp(r:Reading)->i64{return r.timestamp;}
    fn before(a:i64,b:i64)->bool{return a<b;}

    fn main()->i64{
     let readings:vec<Reading>=vec_new<Reading>();
     push(readings,Reading(12,7));
     push(readings,Reading(12,9));
     push(readings,Reading(19,4));
     let span:search::Span=search::equal_range::<Reading,i64>(readings,12,stamp,before);
     print_i64(span.end-span.begin);return 0;
    }

The result is 2. `lower_bound` returns the first index whose projected key does not precede the requested key. `upper_bound` returns the first index whose key follows it. `equal_range` returns both in a half-open interval. An absent key has an empty interval; an empty input yields zero bounds. Bounds may equal length and are not necessarily valid element indices.

The vector must already be sorted in the same strict weak ordering used for lookup. The comparator and projection need consistent, non-mutating behavior. These functions do not sort or scan to validate this invariant. They leave the vector unchanged and allocate no search structure. Each bound takes logarithmically many comparisons; callback cost depends on the types and implementations. The same API works for descending order or compound record keys. A range between two different keys uses two lower bounds. Use the collections package's stable sort before searching unsorted data.

The repository's time-window example sorts sensor timestamp records once and counts readings in many half-open windows using two binary lookups, without a scan per query.
