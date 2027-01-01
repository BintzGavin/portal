# First-in, first-out queues

Use `portal add-stdlib fifo@0.1.0` in a project, then import the pinned module:

    use "pkg:fifo" as fifo;
    fn main()->i64{
     let incoming:vec<i64>=vec_new<i64>();
     let outgoing:vec<i64>=vec_new<i64>();
     let accepted:result<bool>=fifo::offer::<i64>(incoming,outgoing,19);
     if !is_ok(accepted){return 1;}
     let next:result<i64>=fifo::poll::<i64>(incoming,outgoing);
     if !is_ok(next){return 1;}
     print_i64(value(next));return 0;
    }

The two independent caller-owned vectors implement one logical queue. Offer appends to the incoming stack. When the outgoing stack is empty, poll or peek reverses the incoming stack into it, then reads the next item. Each enqueued element moves at most once between the stacks: amortized constant stack operations per element, with a linear worst-case transfer. No index shifting, callback or extra dependency is used.

`offer` returns success, `poll` returns and removes the oldest item, `peek` returns it without removing it, and `count` returns the total. Empty poll/peek return an error. All operations reject the same vector passed twice. Both vectors must start empty, stay associated with the same queue, and not be independently mutated. As with other mutable Portal containers, this is a single-threaded or externally synchronized abstraction, not a concurrent channel.

Use plain values allowed by the checked vector operations, including numeric values and plain records. For sustained string or record traffic consider `vec_reuse<T>()`; it preserves outstanding reads when storage is reused. Payload copy and allocation costs depend on the element type and vector profile; the constant amortized bound concerns stack operations, not byte copying. The vectors retain peak allocated capacity until their owner is released. Allocation failures retain the existing runtime behavior.

See the repository's reachability example for native breadth-first graph traversal using this package.
