# Local filesystem namespace

Use explicit entries instead of shell commands for local spools, installers,
archiving and retention. The ordinary, typed and graph-v1 compiler supports
these operations on Linux GNU. Each returns zero on success or a recoverable
error.

| Function | Action |
| --- | --- |
| `directory_create(parent: str, name: str) -> result<i64>` | Create one directory, mode 0700 subject to umask. An existing entry is an error. |
| `entry_move(source_parent: str, source_name: str, destination_parent: str, destination_name: str) -> result<i64>` | Atomically rename one entry without replacing any destination. Same filesystem only. |
| `entry_unlink(parent: str, name: str) -> result<i64>` | Remove one non-directory entry. A symlink is itself removed, never its target. |
| `directory_remove(parent: str, name: str) -> result<i64>` | Remove one empty directory. |

A parent must exist. Each parent component must be openable read-only as a directory. Its components cannot be symlinks or `..`. A leaf is one
native name of 1–255 bytes, without NUL, slash, dot or dot-dot. A move also
renames a final symlink itself, without following its target. It fails when
the destination exists, including a dangling symlink. Unsupported filesystems
and cross-device moves are errors, not permission to silently copy or replace.

For a spool, take a file into a dedicated archive without overwriting an
existing job:

```portal
fn main()->i64 {
 let moved:result<i64>=entry_move(arg(1),"ready.bin",arg(2),"job.bin");
 if !is_ok(moved){print(error(moved));return 2;}
 return 0;
}
```

Use trusted local directories. These operations do not implement recursive
deletion, automatic parent creation, permission management or crash
durability. They are not a filesystem sandbox against malicious concurrent
parent relocation. Each reports the `file_write` effect and is unavailable
in worker bodies or live policy modules. Linux GNU incremental compilation is
also supported.

## Read a bounded regular entry

`read_entry_bounded(parent: str, name: str, max_bytes: i64) -> result<str>`
reads one opened regular file without following its final symlink. Parent
components follow the same no-symlink and no-dot-dot rules as namespace
operations. The parent must be openable read-only. The return value contains
owned bytes, not assumed UTF-8; it can outlive an inner lexical arena like
other owning strings.

The caller selects a limit between 0 and 67,108,864 bytes (64 MiB), inclusive.
An empty file can succeed with limit zero. Pre-existing oversize, growth
observed beyond the cap, read failure, or input or final opened parent descriptor
close failure returns an error with no partial value. A file that shrinks during reading returns the bytes
actually read; concurrent same-size edits and edits after EOF are not
detected. This is not a transactional snapshot, lock, or filesystem sandbox.
Use trusted stable inputs and the existing chunked input APIs for larger data.

The operation reports `file_read`; the initial scope is native Linux GNU
ordinary, typed, graph-v1, and ordinary/graph incremental builds. Worker
bodies and live policy modules do not admit it. Legacy file APIs keep their
existing behavior.
