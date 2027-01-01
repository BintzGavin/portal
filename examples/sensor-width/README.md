# Fixed-width sensor records

Decode a 17-byte little-endian wire record with native-width values, including full-range unsigned timestamps. The file representation is explicit, not the natural 24-byte C record layout. Build the native application with the current Portal source kit:

```sh
portal compiler build main.portal -o sensor
./sensor sensor.bin
python3 -B verify.py "$(command -v portal)" --cc gcc
```

The verification script generates 5,002 independent mixed-width records with signed and unsigned boundary values, checks exact output against Python's struct oracle, and rejects a truncated input. The local C bridge example verifies natural ABI layout and rejects the wrong signedness even for fields with the same size. This is a local native application, not portable binary serialization via raw structs.
