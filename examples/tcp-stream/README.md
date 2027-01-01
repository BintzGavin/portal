# Native TCP stream (Linux)
A small trusted local C adapter for Portal's existing pinned opaque-resource
ABI. It uses native TCP directly, not HTTP, a child process, or a shell, and
has no third-party libraries. Build with the stock graph-v1 compiler.
From this example directory, set P to your absolute Portal executable:

```sh
cat tcp.portal app.portal > main.portal
"$P" native prepare --project "$PWD" --spec native-spec.json --out prepared
"$P" compiler --edition graph-v1 build main.portal --source-root "$PWD" --native-receipt prepared/receipt.json -o app
./app server 127.0.0.1 0 2
# In another terminal, substitute its printed port and a local input file:
./app client 127.0.0.1 34567 ./payload.bin
```

The demonstration server echoes two client byte streams; the client copies a
file to the peer, drains each echoed chunk before sending more, then shuts
down its write direction and checks for EOF.
Use a fresh prepared directory when rebuilding changed native source. Compiler
and native receipts are not modified by the example.

## API
Use the declarations in tcp.portal in the module that owns the connection.
The opaque ABI permits an immutable lexical owner opened with '?' in an
arena, and direct native calls on that owner. It does not permit passing a
handle into a normal Portal function, returning it, or capturing it.
The declaration file is intentionally concatenated rather than imported:
current extern declarations are private module symbols.

- tcp_connect(numeric_address, port, timeout_ms): owns one outgoing connection.
- tcp_listen(numeric_address, port, backlog): owns a listener and one current
  accepted peer. Port 0 requests a free port; tcp_port returns the local port.
  Backlog 1..128.
- tcp_accept(listener, timeout_ms): accepts one peer. Close the current peer
  before another accept. A busy listener returns an error.
- tcp_read(handle, max_bytes, timeout_ms): returns up to 65,536 binary bytes
  in the current region. A successful empty string is EOF; an error is not EOF.
- tcp_write(handle, bytes, timeout_ms): sends up to 65,536 bytes in a single
  successful write; returns the actual count. The caller must advance by that
  count and retry only the unsent suffix. An empty write succeeds with 0.
- tcp_shutdown_write(handle): sends EOF to the peer after queued output while
  still permitting reads.
- tcp_close_peer(handle): closes the accepted or outgoing connection; a
  listener can accept again. tcp_close closes both. Both are idempotent.
- tcp_last_errno(handle): returns Linux errno of the last failed operation,
  0 after a successful operation; this accessor itself does not clear it.
  Failed constructors cannot return a handle and give Portal's existing generic
  native-open error.

Timeouts are 1..60,000 ms per call, measured on CLOCK_MONOTONIC. Partial
reads/writes return immediately on success. The application must set its own
overall deadline for a multi-call transfer; call timeouts do not bound entire
sessions. Reads and writes are nonblocking internally, synchronous at the
Portal interface. A region destructor closes any remaining descriptors even
without explicit close. Sockets are close-on-exec; send suppresses SIGPIPE.
Do not trust arbitrary foreign C code or expose this raw demo server publicly.

IPv4 and IPv6 numeric addresses are accepted, using explicit IPv6-only
listeners. IPv6 scope identifiers and DNS hostnames are not accepted. There is
no TLS, certificate validation, async selector, parallel accept, or generic
multi-peer server handle. The current ABI forbids a constructor returning an
opaque connection while borrowing an opaque listener; this is why the listener
owns a single sequential peer. This is a source adapter, not a new compiler
builtin or a claim of general networking support on other platforms.

Run the independent loopback qualification from the repository root:

```sh
python3 qa/tcp-stream.py --portal "$P"
```

The test uses fresh trusted native preparation, Python standard-library peers,
IPv4 and IPv6 when present, exact binary transfers, actual timeout/backpressure
controls, and per-arena peer acknowledgments. The test-only C probe reduces the
kernel send buffer to force a positive short write and checks the exact prefix
received. The production adapter does not set socket buffer sizes.

The sample echo client reserves stdout for transferred bytes; a runtime error is printed to stderr with a nonzero exit code.
