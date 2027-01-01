# Lookup in a sorted collection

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
