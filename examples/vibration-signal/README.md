# Binary32 vibration-sensor calibration

This native CLI reads one finite decimal sensor measurement per nonempty line, stores measurements in a native `vec<f32>`, applies a calibration gain of 1.03125 and offset of -0.0625, and prints the corrected measurement plus a four-sample moving mean per input reading. Each operation rounds separately to binary32. The program excludes a fused multiply-add and has no implicit f64 arithmetic.

```sh
portal compiler build examples/vibration-signal/main.portal -o calibrate
printf '1.5\n2.25\n' >samples.txt
./calibrate samples.txt
```

Expected:

```
1.484375 1.484375
2.2578125 1.87109375
```

Sample input must contain no empty records, and malformed, nonfinite or overflowing measurements are refused. This is an illustrative signal from a single numeric channel, not a calibrated instrument model; gain and offset are example constants. Output is printable decimal text capable of round-tripping each binary32 result. The application intentionally keeps a compact native sample vector rather than claiming streaming constant memory.

The standalone QA compares actual native values against an independently calculated exact-rational binary32 oracle.
