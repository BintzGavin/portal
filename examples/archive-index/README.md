# Archive-index byte-order transcode

A small native command-line program for a binary archival index with no text conversion in the data path.

Each input record occupies exactly 24 bytes, in this order:

| Field | Native mathematical type | Input wire format | Output wire format |
| --- | --- | --- | --- |
| Epoch | u64 | 8 bytes big-endian | 8 bytes little-endian |
| Byte offset | u64 | 8 bytes little-endian | 8 bytes big-endian |
| Entry count | u32 | 4 bytes big-endian | 4 bytes little-endian |
| Checksum field | u32 | 4 bytes little-endian | 4 bytes big-endian |

Build with the matching source kit:

```sh
portal compiler build examples/archive-index/main.portal -o archive-index
./archive-index input.bin >output.bin
```

The unsigned fields preserve every representable bit pattern, including epoch/offset values above signed i64, zero and the unsigned maximum. The checksum field is transported as metadata, not calculated or validated by this transcoder. Inputs whose byte length is not a multiple of 24 are refused before output; an empty file produces an empty output. The application buffers its output, not a streaming implementation. Keep input sizes within the host's available memory.

`qa/unsigned-wire-native.py` builds this program, generates independent Python byte-order fixtures, and compares the entire actual output byte-for-byte. It also checks read bounds, integer-width/range errors, legacy signed semantics, snapshot safety and malformed records in the three compiler modes.
