# Append another mutable vector

Use the checked intrinsic

    try_extend(dst: V, src: V) -> result<i64>

to append the source's current sequence to the destination. The success
value is the number of elements appended, not the destination's final
length. Both arguments must have exactly the same vector type. For example:

```portal
fn combine(dst:vec<u16>, strip:vec<u16>)->result<i64> {
    return try_extend(dst,strip);
}
fn main()->i64 {
    let frame:vec<u16>=vec_new<u16>();
    arena {
        let strip:vec<u16>=value(vec_filled<u16>(512,7u16));
        if !is_ok(combine(frame,strip)){return 2;}
    }
    print_i64(length(frame));return 0;
}
```

No frozen-array conversion or hand-written get/push loop is required.
Use the existing `append_all<T>` when the source is an immutable packed
array; it retains its existing contract. The new operation accepts the
legacy `vec_i64` and `vec_str` types (distinct from typed vectors), and
typed vectors of native numeric/bool, immutable text, unit enums,
recursively plain nominal records, and direct supported payload enums.
Generated optional/frozen wrappers and unsupported nested payload
aggregate shapes are not newly admitted.

Both expressions are evaluated once, in source order, before the source
length and destination length are captured. An empty source is a
successful zero-count append. If the two arguments are aliases of the
same vector, the original prefix is duplicated exactly once; the call
does not keep reading newly appended elements. Distinct vectors retain
their own identity. Later mutations do not mutate the other vector's
elements. Reference-bearing values are stored using the existing owning
insertion semantics, including reusable text cells and active enum
payloads. A child-arena source may be appended to an ancestor-owned
destination under the usual ownership rules.

A representational count/capacity overflow is a checked error before
this operation modifies the destination; prior side effects of
evaluating arguments are not rolled back. The existing allocator
exhaustion and per-value storage failure policy remains fatal, as with
ordinary push. The implementation computes one required reserve and
copies reference-free values as a contiguous native span. It does not add
a borrow, an exposed capacity pointer, concurrency, or a new FFI/worker
capability. Local name declarations retain precedence. The operation
reports the mutable_collection effect.

On the qualified native Linux GNU paths this can avoid repeated per-item
index and growth checks for POD aggregation. Reference-bearing elements
still require ordinary ownership work. Measure complete workloads;
not every workload becomes faster.
