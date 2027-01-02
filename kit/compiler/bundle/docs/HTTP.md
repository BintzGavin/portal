# Optional outbound HTTP(S) client

The installed `http@0.1.0` source package provides a synchronous checked HTTP
client for ordinary and explicitly typed monolithic native programs on the
qualified Linux GNU host. It does not replace the existing IPv4 loopback
`http_call` API.

## Install and use

No registry or network access is needed to pin the package itself:

    portal new client
    cd client
    portal add-stdlib http@0.1.0 --alias http
    portal package-check

In a project source file:

    use "pkg:http" as http;
    fn main()->i64{
        let r:result<http::Response>=http::fetch(arg(1),5000,1048576);
        if !is_ok(r){eprint(error(r));return 2;}
        let response:http::Response=value(r);
        print_i64(response.status);
        print("
");
        print(response.body);
        return 0;
    }

Use `portal build` (or `portal --callables build`) and run the executable with a
URL you are authorized to contact. The package is optional and requires the
host's libcurl development headers and linkable shared library, including the
7.85+ protocol option API, asynchronous DNS and TLS. The recorded native
qualification used libcurl 8.14.1 with GCC and Clang. Use the appropriate OS
development package, shared runtime and OS TLS trust store for your system;
the SDK neither bundles nor installs them. The underlying native declaration
selects `-lcurl` only for programs importing/declaring it. No curl command-line
executable or shell is needed.

## Public API

`Response` is an ordinary record with `status:i64`, `headers:str` and
`body:str`.

- `fetch(url:str,timeout_ms:i64,max_bytes:i64)->result<Response>` performs GET.
- `request(method:str,url:str,headers:vec<str>,body:str,timeout_ms:i64,max_bytes:i64)->result<Response>`.
- `request_with_ca(method:str,url:str,headers:vec<str>,body:str,timeout_ms:i64,max_bytes:i64,ca_file:str)->result<Response>` explicitly selects a trusted CA file for HTTPS. Empty uses default trust.
- `header(response:Response,name:str)->result<str>` returns the first matching response header value, case-insensitive, or an error if absent.

Supported methods are GET, HEAD, POST, PUT, PATCH, DELETE and OPTIONS; GET/HEAD
must have an empty request body. Headers are explicit `Name: value` strings,
for example `Content-Type: application/json`. The library rejects control
injection, URL credentials, non-HTTP(S) protocols and caller-supplied framing
or proxy headers. Use an authorization header in memory rather than a URL
credential; the package does not send request data via process argv.
HTTPS verifies both peer trust and hostname, including when an explicit CA
file is supplied. There is no insecure TLS option. Automatic redirects,
proxy discovery and use, and netrc credentials are disabled.

Timeout is 1–120,000 milliseconds (libcurl's total/connect timeout, not a
hard external scheduler guarantee). Response body cap is 0–64 MiB inclusive;
request body is at most 64 MiB. Request header count is at most 64, each
8,192 bytes, aggregate 32 KiB; cumulative response header bytes are capped at
64 KiB. Resource and transport errors return a checked failure, not a partial
body. HTTP statuses including 3xx, 4xx and 5xx are ordinary successful transport
responses, not automatically application success. Body retains binary bytes
after HTTP transfer framing is decoded; the client does not request automatic
content decoding. Headers retain the raw final response block (including
received trailers); `header` selects the first matching value.

## Scope

The curated adapter reports both network_http and curated_native, including
through transitive package calls. It is unavailable in named workers, live
policy, local/retained native binding coexistence and incremental compilation.
Graph-v1 direct curated-native calls remain refused under the existing static
preparation policy; this package does not bypass that boundary. The SDK itself
requires no outbound network for installation. The client is for trusted
programs and authorized URLs, not an egress sandbox, concurrent networking
runtime, streaming HTTP implementation or universal performance claim.
