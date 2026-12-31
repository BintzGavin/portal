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
