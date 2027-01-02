# Local compiler startup

The default installation uses Python source. The managed installer can create a local CPython image with --precompile during install or upgrade. Keep that executable cache inside the matching SDK slot. Recreate the image on the target host and keep the exact source digest. Source mode is the fallback for incompatible image profiles. Do not edit a live installation.

## Graph project commands

On the supported single-threaded Linux launcher, use `portal check`, `portal effects`, `portal test`, `portal build` and `portal run` directly in a graph-v1 project. The launcher loads the graph frontend once per command. Each root in a multi-root command still gets a separate compiler process in manifest order. Checks still invoke native syntax checking. A run starts the executable separately and sends incremental build statistics to stderr. The ordinary edition and explicit --callables retain their own parsers.

Use `portal fast` for the optional [build choices](BUILD.md) or [a session](TEST-SESSION.md) to retain state across commands. A one-shot command keeps no new cache. Use [retained tests](KEEP.md) when you need a last passing executable. A successful ordinary build or run does not certify passing tests.

Switch to the previous 1.19 kit for the previous dispatch implementation. Stop existing sessions before switching.

## Function-scope deferred cleanup

Use `defer` at the direct top level of a function to register a named Portal function that returns `void`. The arguments are evaluated immediately, once, in source order. Registered calls execute in reverse order when the current function returns, propagates a checked error with `?`, or reaches the end of a void function.

```portal
fn mark(label:str)->void { print(label); }
fn work()->i64 {
  defer mark("first");
  defer mark("second");
  print("work");
  return 7;
}
fn main()->i64 {
  print_i64(work());
  return 0;
}
```

This prints `worksecondfirst7`. A deferred cleanup can close a reader or release another resource through a named wrapper that explicitly handles its checked result. Imported named Portal functions are supported. Existing calls to a function named `defer(...)` keep their meaning.

A return value is evaluated before cleanup. Nested arena values must be promoted or not escape under the existing ownership rules; nested arenas unwind before the registered function-scope cleanups. Captured mutable handles preserve their identity rather than creating snapshots. If an argument propagates an error before its call is registered, only earlier cleanups run.

Registration inside conditionals, nested arenas or loops, lambda bodies, named workers, policies and prepared opaque-resource functions is not supported by this static function-scope form. A cleanup must be a named ordinary Portal void function, not an intrinsic, native callback or ignored checked result. Process termination, traps and external side-effect rollback are not guaranteed.
