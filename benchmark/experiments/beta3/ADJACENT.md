# Beta 3 · A clean neighbor and a real second blend can look alike

Christi Kennedy · Ensomnia Labs · December 22, 2026 · Diagnostic only

[Compiled v46 result and build pins](CURVATURE.md) · [Experiment](adjacent.py) · [Observations](adjacent.jsonl)

The [later Mobile test](CURVATURE.md#correct-pairs-protected) left 18 clean frames excluded. Each immediately followed a real edit. We asked whether stronger evidence at the previous frame could safely restore the next one. **That rule would restore all 18, but it would also admit 37 real blends in the new controls.** The matcher does not use the rule.

## Controls

We reused eight edited trials from the later portion of the prediction study. Four sources each ran with two AVC settings. Each trial blends 12% of the following picture into every fifth frame, beginning at local frame 4 and skipping 64. The proposed rule checks for an opposite directional slope of magnitude above 0.03 on an adjacent frame and a larger absolute temporal curvature coefficient there. It requires agreement on the same side at two thirds or more of at least seven excluded centers across seven or eight slots. It operates on the saved exclusion list after matching. It does not replay the internal window decisions.

We then made 16 additional encodes. At each edit, the next picture also receives 6% or 12% of the unmodified earlier picture. Both frames are now ineligible. This is an authored stress case. It cannot tell us how often this pattern occurs in real programs.

| Reverse contribution | Comparisons | v46 correct / eligible | Blends accepted | Clean frames excluded by this screen | Native pixel proposal, clean / mixed | 2×2 proposal, clean / mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| None, reused | 8 | 689 / 784 | 129 | 18 | 18 / 0 | 18 / 0 |
| 6% | 8 | 541 / 608 | 232 | 1 | 0 / 28 | 0 / 38 |
| 12% | 8 | 537 / 608 | 232 | 2 | 0 / 9 | 0 / 9 |

The 16 new encodes had the same total correct and mixed accepts on v45 and v46. Both builds ran the Rust CLI and both FFmpeg output streams in both directions. The proposal columns are offline calculations on the forward samples. Neither represents a new compiled result. A clean exclusion in this table counts only a frame explicitly withheld by the recurring blend screen. Other misses are outside that count.

## Reproduce

Use the [benchmark environment](README.md), the same non-reserve cache and the v45 and v46 build directories. Check the saved counts first. For regeneration the script verifies the eight existing encodes by decoded hashes and reuses their compiled maps. It assembles and measures both versions on all 16 additional encodes.

```sh
python3 -IB adjacent.py
out=$(mktemp -d)
python3 -IB adjacent.py --v45 "$V45" --v46 "$V46" --cache "$CACHE" --out "$out/adjacent.jsonl"
```

The next question is whether the center retains a separate donor signal after accounting for prediction from the previous edit. The fixed benchmark, these reused comparisons and the new stress cases have separate denominators.
