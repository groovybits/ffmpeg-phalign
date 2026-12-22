# Beta 4 · First matches on quiet clips

[Fixed measurements](RESULTS.md) · [Later field checks](FIELDS.md) · [Audio across a 400 ms cut](../audio-assist/RECOVERY.md)

The shared Rust matcher compares how a picture changes on the way in and on the way out. It only starts this search on short, regular clips without existing anchors or spatial corrections. It checks reciprocal motion, picture content and agreement between several nearby times. At double rate it tests both intervening neighbors. The same code runs in the standalone program and the patched FFmpeg filter.

An earlier attempt accepted six extra pairs on two interlaced conversions of Crew. Motion across two intervals could agree even if the center was not a unique original picture. The new build requires the displacement toward **each** immediate alternative to be less than a quarter of that step. All six disappeared. The fixed evaluation set informed this revision. It measures regression coverage on known examples. Two other sources remain unopened for RC1.

One separate 40-picture moving-ticker control still has four boundary errors at indices 0, 1, 38 and 39, unchanged from Beta 3 in both input orders. This local check is outside the frozen score. A zero wrong count in the table applies to the specified comparisons only.

To check the saved data without opening footage, run from this directory with Python and the benchmark dependencies.

```sh
python3 -IB recovery.py
python3 -IB test_recovery.py
python3 -IB field_recovery.py
python3 -IB ../audio-assist/verify_av.py
```
