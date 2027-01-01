# PNG header inspector

Reads the first 33 bytes of a regular input file: the PNG signature, IHDR fields and checksum. The program reports dimensions, bit depth, color type and interlace method as JSON. It rejects malformed header fields, truncated headers and a CRC mismatch. It deliberately does not decode pixels or certify the rest of a PNG file.

From the repository root:

```sh
kit/compiler/bundle/bin/portal compiler build examples/png-header/main.portal -o /tmp/png-header
/tmp/png-header /path/to/image.png
python3 -B qa/integer-literals.py
```

The independent tests build synthetic PNG files using Python's struct and zlib, plus header-only fixtures that exercise legal format bounds. The inspector uses bounded reads and the signed 64-bit bitwise primitives.
