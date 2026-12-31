# Sort measurement readings

Sort a whitespace-separated file of finite decimal floating-point readings in ascending numeric order. The output keeps all readings, including duplicate values and signed zeros. Invalid numbers fail before any output. It uses ordinary file input, checked numeric parsing and native `sort(vec<f64>)`, available since Portal 1.22.0-rc.4.

From this directory, use the installed Portal executable:

```sh
printf '2.25 -3.5 0.0 -0.0 1.125\n' > readings.txt
portal build
.portal/bin/readings readings.txt
```

The independent source test in `qa/order-native.py` exercises ordinary, callable and graph-v1 variants with random, ordered and repeated values, binary64 extremes, signed zeros and invalid inputs. It also tests integer and reusable text vectors.

Run the exact entry cases on disposable fixture copies:

```sh
portal test --cases cases.json --fixture fixtures/readings.txt --fixture fixtures/invalid.txt
```

From the clone root, `python3 -B qa/order-native.py` runs the full scalar ordering checks. To compare the integer path with a previously verified RC3 kit, pass that kit's absolute `compiler/bundle/bin/portal` path. The printed timings include process startup, parsing and output. Compare binary sizes with the same compiler flags; the monotone fast path adds code, and target alignment can change total file size.
