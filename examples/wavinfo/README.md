# Inspect a PCM WAV file without loading the payload

`wavinfo FILE` reads the header and chunk table of a regular RIFF WAVE file and returns JSON metadata: channels, sample rate, bits per sample, frames, data bytes and chunk count. It uses Portal's checked little-endian reads, independent local-file handles, positional I/O, typed records and JSON encoding. It skips payloads by offset rather than allocating them.

With Portal installed from the source kit, set `P` to the absolute installed launcher (as in the root README). In a writable copy of this example:

```sh
"$P" build
.portal/bin/wavinfo some-file.wav
python3 -B check.py
```

The check creates disposable silent PCM fixtures with Python's standard-library WAV writer, compares the native output with the independent WAV reader, checks malformed containers, and inspects a 1 GiB sparse PCM file without reading the payload. It records process-inclusive time for that last file. This is a functional file-I/O qualification, not a language-wide performance comparison or audio decoder.

**Supported subset:** ordinary little-endian RIFF/WAVE, one 16-byte integer PCM format chunk (8, 16, 24 or 32 bits), one data chunk after the format, standard even-byte padding, and no bytes outside the declared RIFF length. Unknown chunks may appear before or after the PCM data. RF64, compressed audio, float PCM, extended format chunks and multiple data chunks are not supported. It rejects malformed sizes, impossible frame boundaries or inconsistent format fields and caps chunk scans at 100,000 headers. It does not validate the audio sample contents or concurrent file modifications. Use trusted regular files.
