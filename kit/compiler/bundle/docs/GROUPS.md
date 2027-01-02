# Dense groups and regular file positions

    let groups:i64[][]=value(group_dense<i64>(count,keys,values));
    let row:i64[]=value(item_at<i64[]>(groups,index));
    print_i64(count_of<i64>(row));

group_dense<T>(count, keys, values) takes an i64, a vec<i64> and a vec<T>. It returns result<T[][]>. Each value goes to its zero-based key in input order. Duplicates remain and unrepresented keys give empty rows. Both inputs must have the same length. Values have the existing immutable array element restrictions. Result data is independent of later changes, including mutations through aliases. This is a batch snapshot. Use separate mutable builders while collecting input. It does not introduce mutable nested vectors.

Failures include group count outside 0 through 262144, group length mismatch, group index outside the supplied count, or array limit exceeded. The existing 262144 element limit applies per row, with a 64 MiB limit for the entire packed result. Building needs 16 temporary bytes per group plus the output and existing inputs. Memory exhaustion retains the runtime's usual fatal behavior. Inputs may be the same i64 vector.

    let at:i64=reader_tell(file)?;
    let next:i64=reader_seek(file,at+12)?;

Both operations return result<i64>. Use ? inside a compatible result function. Positions are absolute byte offsets in a regular, seekable file. Seeking accepts zero through the observed file length including EOF, clears buffered EOF on success and returns the new position. Telling reports the logical stream position. Seek and tell both reject closed, borrowed or nonregular streams. Use after the lexical arena holding a read view has ended. A negative or past-end offset is rejected before moving. OS-level positioning errors make no position guarantee. Check additions from external lengths before they overflow. Use streamed reads for pipes, gzip and virtual files with no reliable size. Concurrent external mutations and shared-reader concurrency are outside this API. Neither operation grants access in workers.

Tested with the GNU/Linux native monolithic profile. Keep your earlier kit and rebuild from source to roll back.

## Group arbitrary string or integer keys

In a typed or graph-v1 project install the pinned local source package:

    portal add-stdlib grouping@0.1.0 --alias groups

`groups::group_str(keys:vec<str>)->result<groups::TextGroups>` and
`groups::group_i64(keys:vec<i64>)->result<groups::IntegerGroups>` group
row ordinals by arbitrary keys without requiring the caller to assign
dense integer IDs. Each result has an immutable `keys` array and
immutable `members:i64[][]` array. Keys appear in first-observed input
order. Each membership row contains the original zero-based ordinals
in input order. Each input ordinal occurs exactly once. Empty input
returns two empty arrays; duplicate and empty string keys are legal.
String equality is exact byte equality, including embedded NULs, with
no locale or Unicode normalization step. Integer equality uses signed
i64 keys, including both limits.

    use "pkg:groups" as groups;
    fn work()->result<i64>{
      let sites:vec<str>=vec_new<str>();
      push(sites,"west");push(sites,"east");push(sites,"west");
      let batch:groups::TextGroups=groups::group_str(sites)?;
      let first:i64[]=item_at<i64[]>(batch.members,0)?;
      print(item_at<str>(batch.keys,0)?);print(" ");
      print_i64(item_at<i64>(first,1)?);
      return ok<i64>(count_of<i64[]>(batch.members));
    }

This prints `west 2` and returns 2; it can drive grouped work over
a corresponding external row vector. The package stores ordinals,
not source rows: retain the original row ordering if using ordinals
to index another collection. It does not expose a borrowed iterator,
defer grouping, or reorganize caller-owned data. Both result arrays
are independent of later mutation to the input key vector or aliases.
The caller owns the snapshots under ordinary region and return rules.

At most 262144 input keys are accepted. Key and membership packed
arrays retain their individual 64 MiB and 262144 element bounds.
Limit failures return a checked result, with no partial result
published. Exhaustion of actual memory follows existing fatal
allocator behavior. Hash normalization has expected linear lookup
cost but can be worse under pathological collisions; native dense
packing scans the normalized ordinals without ordering comparisons.
Temporary storage includes map, unique keys, dense IDs and ordinals;
an arena releases this scratch when returning the owned arrays.
This package uses existing typed/graph-v1 compiler features, without
new runtime types, compiler hooks, worker permissions or dependencies.
For already-dense numeric categories use `group_dense` directly.
