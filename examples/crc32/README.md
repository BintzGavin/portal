# CRC-32/ISO-HDLC

A complete file checksum program using the native signed i64 bitwise operators and bounded chunk reads. It uses the reflected polynomial 0xEDB88320, expressed in decimal, and the standard initial and final masks. This checksum detects common accidental data corruption; it is not a cryptographic hash.

From the repository root:

```sh
kit/compiler/bundle/bin/portal compiler build examples/crc32/main.portal -o /tmp/portal-crc32
printf 123456789 > /tmp/crc-input
/tmp/portal-crc32 /tmp/crc-input
# 3421780262
python3 -B qa/bitwise-native.py
```

The test compares independently to Python's zlib on ten actual files per compiler route, including arbitrary binary bytes and inputs crossing 64 KiB chunk boundaries.
