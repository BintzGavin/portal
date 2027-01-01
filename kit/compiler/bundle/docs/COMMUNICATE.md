# Local child input and output

    let args:vec_str=vec_str();
    push_str(args,"--report");
    let job:result<ProcessResult>=process_communicate(program,args,bytes,1000,131072);

Use an absolute path to a trusted, ordinary local program. No shell or PATH lookup. Arguments are literal strings with no embedded zero, up to 64 entries and 4096 bytes per argument or program path. Standard input is a byte string of up to 1048576 bytes including zeros. The timeout is 1 through 5000 milliseconds. The final argument is a required 1 through 1048576 byte cap for each output stream independently. Use the existing process_run for null input and its original 65536 byte maximum. The APIs are synchronous.

Check is_ok(job) for setup and supervision errors. On success, inspect timed_out and output_limited before using exit_code, signal, stdout or stderr. A nonzero child exit is a successful supervision result. Exceeding either stream limit or reaching the deadline stops the child and returns partial captures. Exactly the limit is allowed. Captured bytes belong to the current region. Allow two temporary capture buffers at the selected cap plus the actual returned output bytes. Use a short arena per job.

Input travels through a blocking, nonseekable Unix socket as seen by the child. The parent interleaves nonblocking sends with draining both output pipes. Empty input delivers EOF. Early child closure is allowed, and a successful exit does not prove consumption. Applications needing confirmation must get it from the child. The child inherits the current directory and the same minimal environment as process_run. Use a single owner for child status. This API provides no isolation, interactive streaming, concurrent reaper support, hard real-time guarantee or general supervision of detached descendants. Input delivery begins after spawn. Setup, cleanup and the final reap can extend wall time.

Only ordinary monolithic native builds on Linux with glibc 2.34 or newer are supported. Existing worker and native target restrictions remain in force.

When both output streams and the input channel have closed, the runtime waits for the direct child using Linux pidfd readiness when available. The existing waitpid operation remains the authority for exit status and child ownership. On kernels without pidfd support or when a descriptor cannot be obtained, polling backs off from 1 to 20 ms. The child deadline, capture limits, process group cleanup, and explicit trust boundary are unchanged.
