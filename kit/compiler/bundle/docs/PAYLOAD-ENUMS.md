# Nominal enums with payloads

Use an enum when one value has several mutually exclusive outcomes. A variant
may be a unit (no payload), or carry one immutable scalar, string, unit enum, or
plain nominal record. A record payload can have nested plain record fields.

```portal
record Row {sku:str; count:i64;}
enum Event {Ready; Failed(str); Parsed(Row);}
fn handle(event:Event)->i64 {
  match event {
    Event::Ready {return 0;}
    Event::Failed(message) {print(message);return 1;}
    Event::Parsed(row) {print(row.sku);return 0;}
  }
}
fn main()->i64 {return handle(Event::Parsed(Row("bolt",12)));}
```

A payload constructor needs one argument of exactly the declared type; a unit
variant is written without parentheses. A match evaluates its scrutinee once,
must include each variant exactly once, and must bind the payload in each
payload arm. Bindings are immutable and exist only in that arm. Distinct enum
declarations remain distinct types; aliases of one module refer to the same
declaration. Local named functions may take and return a payload enum, including
owned strings and records returned from an arena.

Payload enums use a local tagged union layout; enums with only unit variants
retain their prior scalar layout. Payload enum equality is not defined: use
`match`. Payload enums cannot be nested in a payload, record field, collection,
optional, result, generic type argument, JSON codec, named worker, callable
signature/capture or native FFI signature. Resources and recursive payloads are
not supported. These boundaries apply to ordinary, typed-callable and graph-v1
compilation.
