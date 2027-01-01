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
declaration. Named functions may take and return a payload enum, including across explicit
public module imports, with owned strings and records returned from an arena.

Payload enums use a local tagged union layout; enums with only unit variants
retain their prior scalar layout. Payload enum equality is not defined: use
`match`. Payload enums cannot be nested inside another payload, map, optional,
frozen array, generic type argument, JSON codec, named worker, callable
signature/capture or native FFI signature. Resources and recursive payloads are
not supported. These boundaries apply to ordinary, typed-callable and graph-v1
compilation.


## Owned vectors of outcomes

Use `vec<Event>` with `vec_new<Event>()`, `push`, `get`, `set`, `length`,
`same_vec`, `try_get` and `try_pop`. Vector writes copy active string and
record payloads into the vector owner. A checked get/pop returns `result<Event>`;
an old successful read retains its value after a later replacement. Empty pops
and out-of-range or negative checked indices return errors.

```portal
enum Job { Ready; Failed(str); }
fn load()->result<vec<Job>> {
  arena {
    let jobs:vec<Job>=vec_new<Job>();
    push(jobs,Job::Ready);
    push(jobs,Job::Failed(concat("bad"," row")));
    return ok<vec<Job>>(jobs);
  }
}
fn main()->i64 {
  let jobs:vec<Job>=value(load());
  let last:result<Job>=try_pop(jobs);
  if !is_ok(last) { return 1; }
  match value(last) {
    Job::Ready { return 0; }
    Job::Failed(reason) { print(reason); return 0; }
  }
}
```

A checked batch `result<vec<Event>>` can return across arena cleanup, preserving
order and active payload ownership. A vector already owned by an ancestor
retains identity; a child-owned vector is copied to the destination region.
Raw vector returns through arena cleanup are still rejected. The new scope
does not add reusable-cell vectors (`vec_reuse`), sorted payload enum keys,
vector fill, generic payload arguments or additional foreign ABI.

## Ordinary records containing outcomes

An ordinary nonrecursive nominal record may contain a payload enum field,
including nested ordinary record fields and public imports. The ordinary record
may be passed to or returned from a named function across modules. Returning a
record, a checked result of that record, or its active enum field across arena
cleanup preserves the active owned strings and plain payloads. Field extraction
and same-region mutable record assignment retain normal value semantics;
assigning an arena-owned reference into an outer mutable record remains refused.

```portal
// status.portal
pub enum Outcome { Waiting; Failed(str); }
pub record Task { id:i64; outcome:Outcome; }
pub fn work(id:i64)->Task {
  arena { return Task(id, Outcome::Failed(concat("job-",i64_text(id)))); }
}
```

```portal
use "status.portal" as status;
fn main()->i64 {
  let task:status::Task=status::work(7);
  match task.outcome {
    status::Outcome::Waiting {return 1;}
    status::Outcome::Failed(message) {print(message);return 0;}
  }
}
```

The native inline declaration dependency graph orders nominal structs and
tagged sums before consumers and rejects cyclic by-value layouts. Distinct
module declarations remain distinct nominal types; aliases of the same module
share identity. This does not enable a record containing a payload enum as a
vector/map/array/optional/generic argument, named-worker or callable payload,
JSON codec or C/foreign ABI. Existing direct `vec<Event>` and checked
`result<vec<Event>>` operations remain unchanged.
