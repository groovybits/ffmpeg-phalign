# Does a repeated picture count twice in VMAF?

December 22, 2026 · Separate control on the [Beta 4 sources](../beta4/RESULTS.md)

No second copy reached VMAF in this two-second 24 to 30 fps conversion. The generator records which source picture each of the 60 delivered slots contains before compressing the result. Of 48 original pictures, 36 appear once and 12 appear twice.

| File mode | Single appearances retained | First copies selected | Second copies selected |
|---|---:|---:|---:|
| Standard | 36 | 0 | 0 |
| With cadence recovery | 36 | 12 | 0 |

With recovery enabled, both input orders left delivery indices 2, 7, 12, 17, 22, 27, 32, 37, 42, 47, 52 and 57 unscored, counting from zero. The CLI and FFmpeg returned the same map. The test verified both FFmpeg picture outputs against the source files.

For an independent quality check, we selected the first occurrence of each original from the pre-compression map and reset timestamps. We compared these 48 VMAF scores with the scores from the FFmpeg framealign filter feeding libvmaf directly. The largest absolute difference in the JSON output was zero in both directions. The distorted picture always went to libvmaf first.

## Reproduce

Set BUILD to the folder holding the paired framealign and ffmpeg binaries. Install general FFmpeg with H.264 encoding on PATH. The patched build must include libvmaf. Run this command from this directory with Python 3.11 or later.

```sh
python3 -B quality_repeat.py "$BUILD"
```

The optional switch is `--cadence-recovery` in the CLI and `cadence_recovery=1` in the filter. This example uses the file profile with that switch. It does not contribute to the 386 fixed comparisons. It checks one clean repeat phase. It cannot establish the same behavior on a different conversion, on generated intermediate frames or across edits.
