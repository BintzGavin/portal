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

## Fixed-range positional patch

entry_patch(parent:str, name:str, offset:i64, bytes:str, sync:bool)
returns FilePatchReceipt directly. This native receipt type is contextual:
existing user records, enums, generic parameters or module aliases with that
name retain their ordinary meaning when the intrinsic is not used. A user
record of that name in a scope invoking the intrinsic is diagnosed explicitly;
rename that declaration or avoid the intrinsic. Qualified unrelated module
records remain distinct. It modifies an existing regular, singly
linked file; opens its descriptor without following final symlinks, traverses
the parent as above and takes a nonblocking exclusive cooperative inode lock.
The operation never creates a file and rejects an invalid offset, payload over
1 MiB, or range beyond the observed file size before issuing a write. Empty
bytes at the exclusive end are valid. It does not request append or growth.

Inspect the receipt status before treating the operation as complete.
Fields are status, written, os_error, size_before, size_after (i64),
attempted and synced (bool). Sizes are -1 when unavailable. written counts
bytes returned by successful write syscalls, not a guarantee that no other
side effects occurred after failure. attempted says a write syscall was issued.
synced indicates a requested fdatasync succeeded and the clean completion
status remained; it is false when sync was not requested or was uncertain.

Status 0 is complete; 1 invalid argument, 2 open failed, 3 nonregular or
multiply linked inode, 4 lock unavailable, 5 range rejected, 6 incomplete
write (bytes may have been changed), 7 sync uncertain after full write,
8 close uncertain after full write, 9 observed file size changed,
10 stat failed. All outcomes are records, not results that can silently
drop a partial-write receipt through propagation. os_error is the captured
host errno where applicable, zero for domain rejections. Partial write,
sync or close failure can leave already modified bytes visible.

Use only trusted stable files or cooperating users of the same inode lock.
This is not atomic publication, a transaction, a filesystem sandbox or a
guarantee against noncooperating concurrent truncate, rename, hard-link or
same-size mutation. No write-at-offset API can prevent a noncooperating
truncate racing its preflight simply by checking file length. Do not combine
with txn_open/txn_write on the same live file: those use a sidecar lock
and whole-inode replacement. For atomic new-file publication use stage;
for whole-file cooperative replacement use txn. This operation reports
file_write, unavailable in worker bodies and live policies. Current
qualification is source-only Linux GNU; no additional host claim.

## Backpatching an unpublished staged file

On the existing Linux unnamed-file stage, 
`stage_write_at(writer:staged_writer, offset:i64, bytes:str) -> result<i64>`
overwrites at most 1 MiB of bytes already written to the stage. This is useful
for filling a binary header after a single streaming pass. The offset is
absolute and nonnegative; the patch cannot extend the file or create a hole.
An empty patch at the exclusive end succeeds. Successful results count
overwritten bytes. The sequential append position is unchanged.

An invalid range returns an error before modifying the stage. A syscall write
failure poisons the stage, including after a partial write; a later commit
refuses publication. Abort or lexical teardown discards the unnamed file.
Existing commit behavior (sync, no clobber, explicit uncertain-durability
result) is unchanged. This is not an overwrite API for a published file.
The intrinsic reports file_write and is unavailable in worker bodies and
live policies. Existing Linux O_TMPFILE support is required; no additional
platform portability is claimed.
