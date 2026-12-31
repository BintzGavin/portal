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
