# Read process configuration

Use `env_get(name: str) -> result<str>` to read configuration provided by the program's own process environment. It requires no shell, child process, package or local C binding.

```portal
fn main()->i64{
 let setting:result<str>=env_get("APP_PORT");
 if !is_ok(setting){eprint("APP_PORT is required");return 1;}
 let port:result<i64>=parse_i64(value(setting));
 if !is_ok(port){return 2;}
 if value(port)<1||value(port)>65535{return 2;}
 print(format("port={}\n",value(port)));
 return 0;
}
```

An existing variable with an empty value returns success with an empty string. An unset variable returns the error `environment variable missing`. The name is an exact, case-sensitive native byte string; an empty name, embedded NUL or equals sign, or a name longer than 1 MiB returns `invalid environment name`. A value longer than 1 MiB returns `environment value too large`. The returned bytes are copied into the current region; there is no implicit UTF-8 validation, shell expansion, interpolation, whitespace trimming or numeric conversion. Explicitly use `valid_utf8` or a parser when an application requires a particular encoding or type. Do not print secret values.

The source capability category is `environment`; `portal compiler effects main.portal` reports it and `--allow-effects` can reject a reachable lookup. The catalog query `portal api --builtin env_get` shows the signature and capability. This does not sandbox a process or limit which variables it could read. An embedding application or deployment launcher must decide which variables the process receives.

Lookup is read-only. There are no setters, unsetters or environment enumeration. Child process execution continues to use its existing minimal environment contract. The ordinary, typed and graph-v1 compilers support this operation. Ordinary and graph-v1 incremental module builds also support it. A local declaration retains precedence over the intrinsic. Named worker bodies and live policy modules do not admit this operation. During lookup trusted native code must not mutate the environment concurrently. These contracts apply on the supported trusted local Linux host.
