# Finite math

    fn main()->i64{
     let x:result<f64>=try_sqrt(2.0);
     if !is_ok(x){eprint(error(x));return 1;}
     print(f64_text(value(x)));return 0;
    }

sqrt, log (natural), log1p, log10, exp, expm1, sin, cos, floor and ceil take one f64. hypot(x,y), pow(base,exponent) and atan2(y,x) take two. Angles are radians. Each returns f64 or traps on nonfinite output. Prefix any name with try_ to get result<f64> with the normal nonfinite f64 result error. For example, try_sqrt rejects negative arguments. Signed zeros and finite underflow follow the host math library. Neither errno reporting nor cross-host identical rounding is promised. Existing user declarations in the module including extern declarations take precedence.

The ordinary, typed and graph-v1 compilers emit calls to the host math library and preserve checked evaluation. Native drivers add -lm for programs using these functions. When compiling emitted C yourself, supply -lm after the source or objects. No external package or dynamic library installation is needed on the tested x86-64 GNU/Linux system. Non-GNU targets and worker contexts are unqualified.
