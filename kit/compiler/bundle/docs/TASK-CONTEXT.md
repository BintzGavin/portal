# Share immutable data across a batch

A six-argument form of parallel_try_map is available in 1.19.0-private.1. Use a count when each task needs an index, or use a vector when each task needs an existing value. The final argument supplies shared data. The five-argument form remains available.

    fn digit(i:i64, text:str)->result<i64>{
        if i>=len(text){return err<i64>("short input");}
        return ok<i64>(byte(text,i)-48);
    }
    fn main()->i64{
        let out:vec<i64>=vec_new<i64>();
        let source:str="314";
        let done:result<i64>=parallel_try_map(len(source),digit,2,0,out,source);
        if !is_ok(done){return 1;}
        print_i64(get(out,1));
        return 0;
    }

This prints 1. With a vector, the call is parallel_try_map(items,worker,workers,timeout_ms,out,context). The named worker takes an item and context and returns result<T>. For a count it takes a zero-based i64 index and context. Counts and vector lengths range from zero through 65536. An empty batch makes no callback. The result is the number of outputs or a task error.

## What may cross the boundary

The context expression runs once before dispatch, even for an empty batch. Use a scalar, str, enum, plain immutable record or immutable array such as i64[] made by freeze. Descriptor copies can refer to the same immutable bytes until join. The count form builds no vector of indices. Native-width numeric values are supported within the numeric/POD subset below. Existing non-width inputs, results and shared contexts retain their established behavior. Mutable vectors, maps, callable environments and resource handles cannot be shared. A context cannot grant new effects. Only the existing vec<str> input path admits worker-local regular file reads. Do not mutate shared input from foreign code.

Supply an empty vec<T> distinct from the input. Results commit in input order after success. Failure leaves the output empty. Owned text and records returned by workers survive their local arenas. The caller waits for all started threads. If workers fail concurrently, the reported error may vary. Existing error transport applies, including the 255-byte limit for ordinary scalar task messages. Use the fault package for coded errors.

Choose 1 through 8 workers and timeout 0 through 600000 milliseconds. Zero disables the deadline. Cancellation is cooperative. Check task_cancelled() in long callbacks. Blocking operations may outlast the timeout. A batch allocates result staging and starts threads, so sequential code may win on small inputs. This API provides no persistent executor, arbitrary shared mutation or concurrent handle access.

Tested with the [private GNU/Linux kit](SUPPORT.md). Rebuild programs with their matching SDK. To roll back to 1.18 use the five-argument form, carry configuration in immutable job records, or run the callback sequentially.

## Native-width numeric workers

Named `parallel_map` and both forms of `parallel_try_map` accept
`u8`, `u16`, `u32`, `u64`, `i8`, `i16`, `i32` and finite `f32`
as input, output and shared context payloads. If any boundary uses a
native width, all boundary payloads must be numeric, bool, payload-free
enums or recursively plain nominal records containing only these values.
In particular, a width-bearing job does not yet combine with text,
optional/frozen wrappers, resource handles or callable values. The
previous non-width cases are unchanged. `parallel_read_map` remains
unchanged and does not admit native-width result extensions.

For example, apply a binary sensor calibration with checked arithmetic:

    record Gain { scale:f32; bias:f32; }
    fn adjust(raw:f32, gain:Gain)->result<f32>{
      let scaled:f32=try_f32_mul(raw,gain.scale)?;
      return try_f32_add(scaled,gain.bias);
    }

    fn main()->i64{
      let input:vec<f32>=vec_new<f32>();
      push(input,0.5f32);push(input,2f32);
      let out:vec<f32>=vec_new<f32>();
      let n:result<i64>=parallel_try_map(input,adjust,2,0,out,Gain(1.125f32,-0.125f32));
      if !is_ok(n){return 1;}
      print(f32_text(get(out,0)));return 0;
    }

Workers use exact native representations, not conversion through i64/f64.
They retain ordinary checked arithmetic and f32 rounding. Existing named
worker effect checks, thread joining, ordered publication and checked
task failure/alias rules remain in force. No concurrent shared mutation,
additional file access, new FFI/callback ABI or persistent executor is
introduced. The exercised scope is monolithic ordinary, typed and graph-v1
on Linux GNU GCC and Clang 19. Other build configurations and host/compiler combinations
are not qualified by this extension.
