# Generated long-gap controls

Both existing optional modes recovered all 720 correspondences missed in the [ordinary-profile tests](VALIDATION.md). This is a result for the generated long-gap controls only.

[recovery.py](recovery.py) runs each case in both input orders. Each entry below gives correct, missed and wrong pairs **per direction**. The 1,200-frame insert includes a separate H.264 encoding of the candidate. Other inputs use FFV1. All inputs are 160×96 at 60 fps.

| Case | Ordinary | Relock | File recovery |
| --- | ---: | ---: | ---: |
| Insert 144 | 40 / 80 / 0 | 120 / 0 / 0 | 120 / 0 / 0 |
| Insert 1,200 | 40 / 80 / 0 | 120 / 0 / 0 | 120 / 0 / 0 |
| Insert 1,200 with H.264 | 40 / 80 / 0 | 120 / 0 / 0 | 120 / 0 / 0 |
| Lead-in 600 | 0 / 120 / 0 | 120 / 0 / 0 | 120 / 0 / 0 |
| Unrelated pictures | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

Across both directions the ordinary mode found 240 of 960 known pairs. Relock and file recovery each found 960 of 960. All three modes left the unrelated control empty and returned zero wrong pairs. The CLI, combined filter and installed C API agreed on the complete ordered triples in each mode.

The minimal FFmpeg prototype matched the CLI in ordinary mode. It passes zero flags to the external library. It rejected both recovery options with `Option not found`, so recovery parity with this prototype remains untested. The combined filter exposes `relock=1` and `file_recovery=1` separately. No matching code, filter settings or defaults changed.

To reproduce, use the prepared binaries and shell variables from [the sanitizer build](VALIDATION.md). The final argument is the installed shared library. On Linux use `libframealign.so`.

```sh
python3 -B "$here/recovery.py" ./ffmpeg ffmpeg-phalign \
    "$core/target/release/framealign" "$work/core/lib/libframealign.dylib"
```
