# Combining regular files

Use open_input(path) for independent read-only handles to ordinary local files. Use read_at(file, offset, count) when reading elsewhere must leave the next sequential read alone. Both functions are available in 1.18.0-private.1. The example reads a four-byte little-endian offset from the first file and writes up to 32 bytes from the second file.

    fn main()->i64{
        let table:result<reader>=open_input(arg(1));
        let data:result<reader>=open_input(arg(2));
        if !is_ok(table)||!is_ok(data){return 1;}
        let word:result<str>=read_chunk(value(table),4);
        if !is_ok(word)||len(value(word))!=4{return 2;}
        let offset:i64=value(read_u32_le(value(word),0));
        let part:result<str>=read_at(value(data),offset,32);
        if !is_ok(part){return 3;}
        print(value(part));
        return 0;
    }

## Lifetime

open_input returns result<reader>. Up to eight such handles can be open per thread, across modules and nested arenas. The ninth returns an error. A failed open takes no slot. Explicit reader_close or owner arena exit releases the slot. Closing leaves every alias closed even after a new open. A failed close due to an active view leaves the handle open. As with existing readers, a system close error retires the handle. The small closed handle remains allocated through owner exit. Use an arena around each job in a long loop.

The older try_open_regular retains its separate single slot until its owner arena drops, including after close. Ordinary try_open retains its own stream semantics. Existing one-view-per-arena restrictions still apply. Use owned chunks for multiple streams.

## Byte ranges

read_at returns result<str>. Specify a nonnegative absolute byte offset and a count from 1 through 1048576. The last requested position must fit i64 and the host file offset type. The operation uses pread, retries interrupted reads and returns the available prefix on EOF. A read starting at or past EOF normally succeeds with an empty string. Check the returned length for fixed-size records. An operating system error fails the request without returning partial bytes. The sequential position, buffered data and EOF state stay unchanged. The owned result survives subsequent reads and close within the result's region. A short read may reserve the full requested count until arena exit.

Closed, borrowed and nonregular inputs are rejected. Files opened with try_open_regular and regular files from try_open can also be read by position. Use sequential operations for gzip and pipes. For a small file with many tiny lookups, loading the file once and using checked slices can be considerably faster.

## Scope

Use trusted stable files and directories. open_input rejects zero bytes in the path, a final symlink and nonregular files. Parent path components can follow links. This is no sandbox or snapshot. Avoid concurrent changes, shared handles across threads and virtual files. Both operations have file_read effects. A parallel_read_map worker can open and read its own inputs and return its existing permitted value types. Pure parallel_map workers cannot do file I/O. Borrowed views remain excluded from workers. Allow for the OS file descriptor limit across threads. No extra native dependency is needed.

Tested on the [private GNU/Linux host](SUPPORT.md). Rebuild programs and C exports with a single matching kit. For rollback use 1.17.0-private.1 and sources that use the older APIs.

## Whole-file immutable storage

`read_file` and `try_read_file` retain their existing whole-file byte snapshot and errors. On the qualified Linux x86-64 host, successful whole-file reads can occupy an immutable region slab directly. The existing ownership proof may then reuse the exact bytes when splitting them or storing them in an ordinary string collection, instead of making another whole-file copy. Complete isolated slabs may move to a proven active ancestor; subspans that cannot share safely are copied. Failed open, read or close operations publish no partial value. The reader APIs, explicit borrowing, native span rules, file effects and stable-input expectations are unchanged. Copy-only mode and other host paths retain the previous storage implementation.

## Fixed-width wire values

The existing `read_u8`, `read_u16_le/be`, `read_u32_le/be` and `read_i64_le/be` helpers retain their i64 results, including the signed two's-complement interpretation of the eight-byte i64 helpers. Convert the unsigned narrow values explicitly with `try_u16` etc. The existing `buffer_write_int(buffer,i64,width,big_endian,is_signed)` keeps its signed/unsigned range validation.

Use `read_u64_le(data:str, offset:i64)->result<u64>` or `read_u64_be(data:str, offset:i64)->result<u64>` to read eight unsigned bytes at an arbitrary byte offset. Both accept any u64 from zero through 18,446,744,073,709,551,615, including values above the maximum signed i64. Little-endian places the least significant byte first; big-endian places the most significant byte first. The operations inspect a byte span (no UTF-8 interpretation, alignment requirement, cursor, or file access). Negative offsets, truncated input, and out-of-bounds offsets return `binary read bounds` instead of reading outside the span.

Use `buffer_write_u64(out:buffer,value:u64,width:i64,big_endian:bool)->result<i64>` to append an unsigned integer in the selected byte order. Width is **1, 2, 4, or 8 bytes**, never bits. The fourth argument is true for big-endian, false for little-endian. All unsigned values fitting the requested width are valid; width 8 accepts the entire u64 range. The returned i64 is the number of appended bytes. An unsupported width returns `invalid integer width`; a value too large for a narrower width returns `integer out of range`. All argument-domain checks finish before mutation, so the existing buffer remains byte-identical after either error. As with the older writer, allocation failures follow the runtime's existing fatal policy, not a recoverable out-of-memory promise.

    fn main()->i64{
        let b:buffer=buffer_new();
        let max:u64=18446744073709551615u64;
        let written:result<i64>=buffer_write_u64(b,max,8,false);
        if !is_ok(written)||value(written)!=8{return 1;}
        let result:result<u64>=read_u64_le(buffer_value(b),0);
        if !is_ok(result){return 2;}
        print(u64_text(value(result)));print("\n");
        return 0;
    }

This writes eight FF bytes little-endian and prints the full unsigned maximum from the decoded result. Use the matching endian argument/reader for the intended wire protocol; byte order actually matters for values whose bytes differ, such as `0x0102_0304_0506_0708u64`. A narrower value is checked explicitly before append rather than wrapping. The buffer is mutable and owned according to the existing buffer rules; these functions do not add thread-sharing permissions.

The new readers and writer use the fixed-width u64 type, so they inherit the current [fixed-width integer scope](NUMBERS.md#fixed-width-integers), including full and ordinary/graph incremental compilation, and existing task/callable/native binding boundaries. Native scalar widths and natural C record alignment do not define a portable file or network format: use explicit byte order and offsets. Keep using the existing signed helpers for signed wire fields. Do not force a full-range u64 through i64.

## Decode and append fixed-width integer vectors

Use read_vector<T>(data:str, offset:i64, count:i64, big_endian:bool) -> result<vec<T>> to decode exactly count dense integer values at a byte offset. T is one of i8, i16, i32, i64, u8, u16, u32 or u64. The offset need not be aligned; no UTF-8 interpretation or cursor is involved. Signed values use the full two's-complement wire range. Set big_endian true for network-style most-significant byte first, false for little endian.

Negative offset/count, an offset beyond the input or a truncated range return binary vector bounds before allocating. Representational vector allocation overflow is checked. An empty range at the exclusive end returns a fresh empty vector. The result owns its integer storage independently of the input, under the existing vector-result ownership rules.

Use buffer_write_vector<T>(out:buffer, src:vec<T>, big_endian:bool) -> result<i64> to append the entire source sequence as explicit-endian bytes. Return value is the byte count, not the element count. The source must be exactly vec<T>; legacy vector types stay distinct. Representational count/capacity overflow returns an error before mutation; an empty source succeeds with zero. Existing output aliases see the append; earlier owned snapshots and the source vector are independent. Allocation failures retain the existing fatal policy.

    let samples:result<vec<i16>>=read_vector<i16>(input,0,1024,false);
    if !is_ok(samples){return 1;}
    let written:result<i64>=buffer_write_vector<i16>(output,value(samples),true);

Native decoding uses unaligned-safe loads into declared typed local values, then typed stores. Same-endian output can copy a contiguous native span into byte storage. Opposite-endian values use checked wire conversion, with a portable per-byte fallback; records, shared mutation, named worker/live-policy permissions and native FFI are not widened. No native-layout record dump, new host, ABI or universal speed claim. Existing scalar wire calls are unchanged.

## Decode and append finite IEEE floating vectors

The same two checked vector operations accept `f32` and `f64` in addition to the eight integer widths. Both IEEE binary32 and binary64 use explicit byte order and arbitrary byte alignment, not native record images. The reader accepts all finite bit patterns, including positive and negative zero and subnormal values. Exponent patterns for infinities and any NaN, including signaling NaNs, return `nonfinite f32 wire value` or `nonfinite f64 wire value` before allocating the result vector. The complete byte range and representational allocation bounds are checked first. No partial result is returned.

```portal
let samples:result<vec<f32>>=read_vector<f32>(input,13,count,false);
if !is_ok(samples){return 1;}
let written:result<i64>=buffer_write_vector<f32>(output,value(samples),true);
```

The writer preflights representation/capacity and all finite values before reserving or modifying the destination. It returns the appended byte count, preserves earlier owned snapshots and accepts an empty vector with zero bytes. Failure leaves output bytes, length and capacity unchanged; prior argument effects are not rolled back. Existing fatal allocation exhaustion, vector ownership, worker/policy boundaries and FFI rules are unchanged. The floating values are copied as finite IEEE bit patterns through declared local values, not floating arithmetic or unaligned typed reads.

Use the scalar `read_f32_le/be`, `read_f64_le/be` and `buffer_write_f32/f64` operations when handling individual fields. The bulk operation is a simpler batch contract, not an unconditional speed claim for every file or driver.

## Append a positional read to a reusable buffer

`buffer_read_at(out:buffer, reader:reader, offset:i64, count:i64)->result<i64>` appends the available bytes from an absolute file offset directly to the caller's buffer. Use the returned byte count to distinguish the requested length from a short read; zero means EOF. Count must be 1–1048576 and the entire requested range must fit the host file-offset type. No logical buffer bytes or length change on an argument or read error, including a partial host read followed by failure. Capacity may grow; runtime allocation failure follows existing fatal behavior. The sequential cursor, buffered data and EOF state are unchanged. Closed, borrowed or nonregular readers fail.

Use trusted stable regular files; concurrent external writers can change the bytes during a read and this API does not supply a coherent snapshot. The buffer is mutable and retains the existing ownership rules; earlier owned snapshots remain independent. The operation reports both file_read and mutable_collection; a read-enabled worker can use its own local reader and buffer. Pure workers and live policies cannot read files. No extra sharing or synchronization semantics are added.

## Append a sequential stream read to a reusable buffer

`buffer_read_chunk(out:buffer, reader:reader, count:i64)->result<i64>` appends
up to count bytes from the existing sequential reader directly to the caller's
buffer. Count is 1–1,048,576 bytes. A successful return is the number appended,
which may be shorter than count; zero is EOF. This works with existing ordinary
readers including regular files, supported nonregular streams and gzip readers.

Closed or borrowed readers and invalid counts return errors before starting a
read. On a read error the logical buffer bytes and length remain unchanged,
even if the underlying host read produced a prefix. Capacity may grow, and
the sequential stream may already have consumed bytes or set its error
indicator. It does not rewind, clear errors or roll back the underlying stream.
Callers must treat failed streams according to their existing reader policy.
Previously owned buffer snapshots remain independent. Allocation failures
retain the existing fatal runtime behavior.

```portal
fn copy_chunk(out:buffer,r:reader)->result<i64>{
  return buffer_read_chunk(out,r,65536);
}
```

Use this with `buffer_clear` for bounded reusable parsing and with the
existing output APIs for streaming copies. Use `buffer_read_at` instead when
you need an absolute offset without consuming the sequential stream. Both
operations report file_read and mutable_collection; the new sequential
operation does not introduce named-worker or live-policy permissions.
The initial native qualification is Linux GNU ordinary, typed and graph-v1,
including ordinary/graph incremental. This is no whole-stream transaction,
snapshot, new host ABI or general throughput guarantee.

## Overwrite a fixed byte range in a buffer

`buffer_patch(out:buffer,offset:i64,bytes:str)->result<i64>` overwrites
existing bytes beginning at a zero-based byte offset. It returns the
number of bytes written. The offset must be nonnegative and the whole
replacement must fit within the current buffer length. An empty patch
at the exclusive end succeeds with zero; an offset beyond the end,
negative offset or range larger than the available bytes returns
`buffer patch range` without changing the buffer. There is no growth,
insertion, implicit padding, or write beyond the current logical length.
Arbitrary NUL and non-UTF-8 bytes are valid.

This permits a length or count discovered during serialization to be
written into an earlier reserved header. Use normal endian-aware integer
encoding for the replacement:

```portal
fn patch_count(out:buffer,count:i64)->result<i64>{
 arena{
  let header:buffer=buffer_new();
  let written:i64=buffer_write_int(header,count,4,false,false)?;
  return buffer_patch(out,4,buffer_value(header));
 }
}
```

Aliases to the same mutable buffer see the patched bytes; earlier owning
`buffer_value` snapshots and `buffer_take` values stay independent. A
patch does not allocate or change the buffer length or capacity. Arguments
are evaluated in source order before range validation; their own effects
are not rolled back by an unsuccessful patch. The operation reports
`mutable_collection`, uses the existing worker-local and live-policy local buffer rules, and
does not grant new shared mutation or native pointer access.

The native ordinary, typed, graph-v1 and ordinary/graph incremental routes
on the supported GNU/Linux host use this API. Unrelated code does not
emit the patch implementation.

## Checked buffered standard output

`buffer_stdout_write(b: buffer) -> result<i64>` synchronously writes the
buffer's current bytes to stdout and flushes the C stdio stream. Success
returns the number of bytes supplied from this buffer; an empty buffer
still flushes pending stdout. It neither clears nor consumes the buffer.
Embedded NUL bytes are preserved. The buffer's view is internal and is
not retained. A stream already marked erroneous, a short write, or a
failed flush returns an error under ordinary stdio semantics. A failure
may already have emitted a prefix (or flushed earlier pending output):
do not retry blindly. There is no transaction, fsync, thread ownership,
or signal interception; a closed pipe may terminate the process with
SIGPIPE under the host's ordinary policy. The existing program-exit
stdout flush remains in effect and is not replaced by this call. This is
an explicit stdio effect, unavailable in parallel workers.

Use `buffer_append` and `buffer_integer` to build a bounded chunk;
`buffer_stdout_write` checks the output boundary before the caller
chooses to clear/reuse it. Existing `print(buffer_value(b))` already
uses a synchronous no-copy read in direct calls, but retains its fatal
write/flush semantics; no speed advantage is asserted over that
existing buffered pattern. Avoid accumulating unbounded output.

## Bounded binary byte ring

For incremental protocol parsing, a fixed-capacity byte FIFO retains only
the pending bytes. It is independent of file, socket, stdin or transport
semantics. The caller chooses how bytes arrive and when records are ready.

    let q:byte_ring=value(byte_ring_new(4096));
    let appended:result<i64>=byte_ring_append(q,"abc");
    let first:result<str>=byte_ring_take(q,2);
    print(value(first)); // ab

The region-owned native type is contextual: existing unrelated user
declarations named byte_ring or the same-named functions retain their
meaning unless a conflicting native intrinsic is actually selected. The
usual local module resolution still applies.

| Operation | Result and behavior |
| --- | --- |
| byte_ring_new(capacity:i64) | result<byte_ring>; fixed empty queue, capacity 1..1,048,576 bytes |
| byte_ring_length(q) | i64 pending byte count |
| byte_ring_space(q) | i64 remaining capacity |
| byte_ring_append(q,data:str) | result<i64> appended length; entire chunk or no mutation if insufficient space |
| byte_ring_peek(q,count:i64) | result<str> exact prefix snapshot; no consumption |
| byte_ring_take(q,count:i64) | result<str> exact owned prefix; consumes only on success |
| byte_ring_discard(q,count:i64) | result<i64> consumed length without copying |
| byte_ring_byte(q,index:i64) | result<i64> unsigned raw byte at zero-based logical index |
| byte_ring_find(q,byte:i64,start:i64) | result<i64> first matching logical index at or after start; length if absent |

All bytes are arbitrary binary, without UTF-8 or delimiter rules. A zero
append, peek, take or discard succeeds; peek/take/discard require count
from zero through length, byte requires index from zero through length-1,
find requires byte from 0 through 255 and start from zero through length.
Domain failures return checked errors before mutation. The queue never grows
or silently drops bytes. Normal allocation failure retains the existing
fatal allocator behavior.

Aliases refer to the same queue. Peek/take return independent owned bytes
in the current region, not a borrowed view of mutable queue storage. Those
returned snapshots remain unchanged after later overwrite/reuse and can
escape regions by the existing ordinary string-promotion rules. Snapshot
allocations are separate from the fixed queue capacity; consume in bounded
arenas for long streams. A queue handle follows the normal ownership
rules, and cannot escape its owning arena or enter record/vector/map
payloads, captured callables, named workers or live policy modules.
No thread sharing, new native ABI, synchronization or I/O is introduced.
Operations report mutable_collection.

Append arbitrary input fragments then inspect the logical length/bytes or
search for a delimiter. Consume only complete records. For contiguous
whole-file parsing, the existing byte spans and fixed-width readers may
be faster than allocating each queued record; the byte ring removes
manual prefix compaction but does not promise universal throughput gains.

## Streaming gzip encoding

The contextually activated native type `gzip_encoder` supports a single
gzip member in the current Linux GNU zlib scope:

- `gzip_encoder_begin(level:i64)->result<gzip_encoder>` accepts -1 (zlib
  default) or 0 through 9.
- `gzip_encoder_write(enc:gzip_encoder,out:buffer,bytes:str)->result<i64>`
  consumes at most 1 MiB of input per call and appends available encoded
  bytes to the supplied buffer. The return is bytes appended, not input
  consumed; zero may mean zlib is buffering input, not EOF.
- `gzip_encoder_finish(enc:gzip_encoder,out:buffer)->result<i64>` appends
  the final compressed bytes and trailer, and closes the encoder. An empty
  member is valid. Only successful finish produces a complete member.
- `gzip_encoder_abort(enc:gzip_encoder)->result<i64>` discards an active
  encoder. Region teardown also closes unfinished encoders. Aliases share
  the same closed or failed state; no concurrent sharing.

Input size/level errors leave the logical output and encoder unchanged.
Actual codec errors restore the prior logical output length (capacity
may grow), close/poison the encoder and prevent further use.
Allocation failure retains ordinary fatal behavior. Output buffering is
caller-controlled; clear or move the buffer after writing its bytes.
No implicit file or network I/O, flush, automatic commit, or output
rollback after the caller has separately written earlier bytes. Use an
existing staged writer for atomic publication after successful finish.
Header mtime is zero, OS 255 and no original path. Compressed bytes may
differ between zlib versions or chunk schedules; verify decompressed bytes
and trailer, not a universal compressed-file hash.

The encoder owns zlib state in its lexical region; do not return it across
arena teardown. It is not a plain record field or worker-shared resource,
and is unavailable in named workers and live policies. Operations report
mutable_collection. Current qualification is Linux GNU ordinary, typed,
graph and graph incremental; no additional platform claim.

### Direct nonescaping file sinks

When a buffer snapshot is supplied directly to the synchronous file sinks
`writer_write`, `stage_write`, `txn_write` or `stage_write_at`, the compiler
may read the existing buffer bytes without constructing a separate owned
snapshot. The sink completes its reads before returning and never retains
the span. Argument evaluation order and existing errors/publication behavior
are unchanged. A saved `buffer_value` result still owns its independent
immutable bytes; saved string aliases and user-defined calls do not become borrowed.
This adds no new API, no HTTP/FFI borrowing, and no concurrency guarantee.


### Opt-in immutable map key snapshots in emitted C

For native source-emission consumers, define `PORTAL_KEY_SNAPSHOT_SHARE=1`
when compiling the emitted C to try reducing key-copy storage for map layouts
whose keys are immutable arena bytes. The normal compiler build is unchanged.
The vector owns its backing independently; only immutable string spans are
shared, and only when the key arena is the same as or an ancestor of the
vector arena. Erasable maps, unrelated owner lifetimes and other cases keep
their existing copy paths. A returned vector copies promoted keys into its
destination region. Sort order, range bounds and unordered membership are
unchanged.

For a simple local native program without extra host dependencies:

    portal compiler emit-c program.portal > program.c
    gcc -O2 -DPORTAL_KEY_SNAPSHOT_SHARE=1 -I "$PORTAL_HOME/current/lib" program.c -o program

Use your actual managed installation home and the native dependencies of
your program. Do not claim an ordinary `portal build` selects this profile.
This is a scoped opt-in native path, not a new ownership or map API.
