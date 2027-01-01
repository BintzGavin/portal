# Local SQLite database access

Use an existing ordinary local SQLite database. Portal links the system SQLite library for native builds. This optional host dependency must be installed separately.

```portal
let opened:result<database>=db_open_mode(path,"read-only");
if !is_ok(opened){eprint(error(opened));return 1;}
let db:database=value(opened);
```

The available modes are:

| Mode | Main database |
| --- | --- |
| `read-only` | Existing file; no creation and no main-database writes. |
| `read-write` | Existing file, requiring actual read-write access. No creation. |
| `create` | Open or create with read-write access. `:memory:` is permitted. |

Other modes fail with a result error. Explicit modes reject SQLite `file:` URI syntax so URI parameters cannot override the requested mode. The old `db_open(path)` retains its original create-or-open behavior, including SQLite's historical access fallback.

These flags govern the main SQLite database, not the process's filesystem permissions. SQL is trusted: a program may create temporary data or attach other databases, and SQLite may need WAL shared-memory sidecars. This is not a filesystem sandbox. Use appropriate permissions and a trusted local schema. Paths and text may contain Unicode but not embedded NUL (paths and SQL statements), and native parameters should be bound rather than interpolated.

## Prepared statements

`db_prepare(db,sql)` returns a statement for one SQL command. Bind parameters with one-based indexes using `stmt_bind_i64`, `stmt_bind_f64`, `stmt_bind_text`, `stmt_bind_blob` or `stmt_bind_null`. `stmt_step` returns 1 for a row and 0 for completion. Check the result before reading a value. Column indexes are zero-based. `stmt_i64`, `stmt_f64`, `stmt_text`, `stmt_blob`, `stmt_blob_size` and `stmt_is_null` use strict column types; no silent numeric coercion. Returned byte strings are owned by the current region.

Reuse a statement with `stmt_reset`, which also clears bindings. A prior execution error is reported even if its cursor reset and bindings were cleared. Explicitly finalize with `stmt_close` before `db_close`. The native database handle enables foreign key checking and a 1-second SQLite busy timeout.

The native access mode is separate from transaction semantics. Use `db_exec` with trusted SQL for explicit BEGIN/COMMIT/ROLLBACK as appropriate. A statement or busy error is not confirmation of a committed transaction.

See the repository's `examples/inventory-report` for a complete bound, read-only query and independent native test.
