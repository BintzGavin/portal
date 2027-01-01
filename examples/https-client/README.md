# Optional native HTTPS client

This reference builds with Portal's existing trusted direct C ABI and an
installed system libcurl. It does not modify the language runtime or bundle
a TLS implementation. It provides explicit HTTPS requests for an ordinary
native application.

From this directory, with the matching Portal source SDK:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror -c https.c -o https.o
"$P" compiler build main.portal --source-root "$PWD" \
  --local-header "$PWD/https.h" --local-object "$PWD/https.o" \
  --local-library curl -o "$PWD/app"
```

Run the compiled example with method, URL, file containing request headers,
file containing the request body, absolute CA file (or an empty string for
system trust), timeout ms and maximum response body bytes.

The C ABI returns a record with status, transport code, header length, body
length, output-limit flag and owned binary `wire`. The wire is the response
header callback bytes, including informational headers and trailers if present,
followed by the entity bytes. libcurl decodes HTTP transfer framing. A caller
can split it with the header length. HTTP 404 and other non-2xx statuses are
valid transport successes. A nonzero transport code means status zero and
no partial bytes; output_limited distinguishes a response cap failure.
Do not infer from a transport failure whether a remote mutation occurred;
the example makes no application-level retry.

The reference accepts HTTPS URLs, verifies certificates and hostnames,
and optionally accepts an absolute caller-owned CA bundle. It disables
redirects, inherited proxies, URL user information, netrc, automatic
authentication negotiation and TLS verification bypass. Headers are up to
64 LF-separated ASCII name/value lines, without CR/NUL or caller overrides
of Host, length or connection framing. Methods are uppercase; GET/HEAD
have no body. Request body cap is 1 MiB, response body cap is between 1 and
49,152 bytes, header cap is 16,384 bytes, and timeout is 1–60,000 ms.

This is a trusted sequential direct native route, requiring system libcurl
with TLS and asynchronous DNS. It is not an application sandbox, a policy
for arbitrary untrusted URLs, or a guarantee against every network-level
failure. It does not claim graph-v1 prepared package interop, a bundled
networking standard library, or general external service qualification.

From the repository root:

```sh
python3 qa/https-client.py --portal /absolute/portal
```

The native qualification uses a disposable local certificate and local
HTTPS server only. It verifies binary GET/POST, explicit request headers,
non-2xx responses, chunked entity decoding, response caps, deadlines,
wrong host and untrusted CA refusal, and no redirect or inherited proxy.
No external service or actual credentials are used.
