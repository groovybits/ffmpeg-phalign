# Three timing anchors and nine picture regions

[Fixed score and reproduction](RESULTS.md) · [Missing segments and transport clocks](TRANSPORT.md) · [Edited VMAF tests](EDITED_QUALITY.md)

Try the standalone CLI with `--sadd --file-recovery --regional-recovery` or the Rust-backed FFmpeg filter with `framealign=file_recovery=1:regional_recovery=1`. Build both from the revisions in the results. The original C filter and VideoBench thumbnail scoring do not run this pass.

Three previously matched pairs can define two successive intervals with the same 1:2 or 2:1 cadence. Check actual elapsed time on both decks and individual clock ticks. A new proposal must fall strictly inside the existing map. Do not use a recovered pair to extend the search. The pass needs completed files with at most 256 pictures per input.

For each proposal, compare its difference with the change toward each of the four immediate neighbors, two per deck. A match needs a clear margin in at least five moving regions out of nine for each alternative. The whole image must agree too. A portrait clip can have two wide black side bars. With a uniform grid, these can occupy six of the nine voting regions. When both decks have symmetric matching black pillars throughout, a second grid can cover the active picture. Global correlation, the overall neighbor margin, replay vetoes and the color check remain in effect. Neither tool crops the output.

The 808 proposals were identified from the previous maps before replay. They are a subset of the same 18,354 eligible evaluation coordinates. The native tools see pictures, clocks and the current map. The offline verifier uses ground truth only to score the output. No comparison that starts without a match can be helped by this pass. The two RC1 sources remain unopened. The four earlier moving-ticker boundary errors are outside the fixed score and remain open for Beta 6.

Run the checks from this directory with the [benchmark dependencies](../../README.md). The stored traces support the audit without downloading media.

```sh
python3 -IB anchors.py
python3 -IB test_anchors.py
```
