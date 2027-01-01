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

The context expression runs once before dispatch, even for an empty batch. Use a scalar, str, enum, plain immutable record or immutable array such as i64[] made by freeze. Descriptor copies can refer to the same immutable bytes until join. The count form builds no vector of indices. The seven new [fixed-width integer types](NUMBERS.md#fixed-width-integers) are excluded from named worker inputs/results and shared task contexts in this revision, including nested records and generic containers that contain them. Use a legacy supported payload and explicitly convert inside an ordinary function when appropriate. Mutable vectors, maps, callable environments and resource handles cannot be shared. A context cannot grant new effects. Only the existing vec<str> input path admits worker-local regular file reads. Do not mutate shared input from foreign code.

Supply an empty vec<T> distinct from the input. Results commit in input order after success. Failure leaves the output empty. Owned text and records returned by workers survive their local arenas. The caller waits for all started threads. If workers fail concurrently, the reported error may vary. Existing error transport applies, including the 255-byte limit for ordinary scalar task messages. Use the fault package for coded errors.

Choose 1 through 8 workers and timeout 0 through 600000 milliseconds. Zero disables the deadline. Cancellation is cooperative. Check task_cancelled() in long callbacks. Blocking operations may outlast the timeout. A batch allocates result staging and starts threads, so sequential code may win on small inputs. This API provides no persistent executor, arbitrary shared mutation or concurrent handle access.

Tested with the [private GNU/Linux kit](SUPPORT.md). Rebuild programs with their matching SDK. To roll back to 1.18 use the five-argument form, carry configuration in immutable job records, or run the callback sequentially.
