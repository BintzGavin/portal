# OS entropy

`random_bytes(count:i64) -> result<str>` returns an owned byte string
from the Linux kernel randomness source. Request 0 through 1,048,576 bytes
inclusive. Zero returns an empty string without calling the kernel. A
negative or larger count returns `invalid entropy count`. A kernel
failure returns `entropy unavailable`, without any partial output.
Short reads and interrupted calls are handled. There is no weak fallback,
user-supplied seed, or dependency on OpenSSL.

For a local spool, create an opaque 128-bit job ID and claim a new
directory without replacing existing content:

```portal
fn claim(parent:str)->result<str>{
 let raw:str=random_bytes(16)?;
 let id:str=hex_encode(raw);
 let created:i64=directory_create(parent,id)?;
 return ok<str>(id);
}
```

Treat entropy errors as failure. The ID is not an authentication credential;
the directory creation remains the authority for whether the name was
available. Use existing hex or Base64 codecs when text is required.
Do not log random bytes used as secrets. Portal's ordinary region storage
does not promise memory zeroization.

The implementation uses Linux `getrandom(..., GRND_NONBLOCK)` without
`GRND_RANDOM`. Before the kernel source is initialized, or when the
operation is unavailable/denied, it fails rather than waiting for initial
entropy or substituting another random source. Interrupted calls can be
retried; this is not a hard real-time deadline. It returns nondeterministic
bytes, not a repeatable simulation PRNG or a uniform bounded integer API.
This is not a cryptographic certification or an assertion of absolute ID
uniqueness.

The source effect is `entropy`. A reachable call is denied by
`--allow-effects none`; named workers and live policy modules do not admit
it. Ordinary, typed, graph-v1 and ordinary/graph incremental native builds
on the supported Linux GNU host use this API. Other code does not gain a
randomness dependency or generated runtime implementation simply by using
the same compiler.
