# Beta 3 · Why changing frame 36 affected frame 105

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v49 diagnostic

[Full experiment](DISTRIBUTED.md#how-far-a-decision-can-move) · [Shared matcher](https://github.com/groovybits/framealign/blob/9d56113c364a1c575b76cca98df92100c98666da/regional/temporal_mix.rs) · [Probe](votes.py) · [Measurements](votes.jsonl)

**A single observation supported 13 overlapping windows.** Several views of the same picture can agree yet still depend on the same frame. Treating a fragile decision as a clean match would also let genuine blends into quality scoring. The matcher is unchanged.

## A shared observation

We used the 26 Mobile comparisons from the [decoded prefix experiment](suffix.jsonl). Both interfaces had already agreed in both input orders. Two deliveries shared 119 of 120 decoded frames and the same 110 candidate positions. Only frame 36 differed. Indexing starts at zero.

1. The change at 36 altered the measurement at 35. That measurement uses the frame before and after the center. The magnitude of the whole-picture residual projected onto motion fell from 0.043447003 to 0.029966524, below the 0.03 floor. The moving-tile and pooled views also lost that strong observation.
2. The supported windows fell from 27 to 14. The 13 that disappeared all needed frame 35 and had exactly seven supporting observations. Three tested a five-frame period and ten tested a ten-frame period. The counts include distinct views of the same interval.
3. Frame 105 depended on a sequence at 35, 45, 55, 75, 85, 95 and 105. With 65 already missing as a supporter, losing 35 left six. Across the affected windows, 12 clean pairs and one real blend at frame 5 passed through.

The same change to 36 in an otherwise untouched control did not cause the switch. The combination matters. All 26 splices are synthetic diagnostics and earn no match credit.

## Removing one vote

We traced the [three control encodes and 176 one-percent variants](DISTRIBUTED.md#one-percent-edits). In each successful window we removed one supporting observation at a time and ran the same support test. We marked a withheld position as dependent if the same **other** observation could disable every existing window that excluded it. Each target counts once per delivery. The last column requires that observation to be at least ten positions away.

| Mobile target | Withheld | Dependent | Dependent at distance 10 or more |
| --- | ---: | ---: | ---: |
| Clean control neighbors | 44 | 40 | 39 |
| Recurring blends in controls | 34 | 31 | 31 |
| One-percent edits in variants | 167 | 144 | 138 |
| Recurring blends in variants | 1,985 | 1,795 | 1,788 |
| Other clean positions in variants | 2,479 | 2,104 | 2,047 |

This measures only the decisions already withheld. The nine accepted one-percent edits remain separate. Recovery based solely on dependence would restore 40 clean controls and incorrectly admit 31 recurring blends on those same deliveries. The repeated positions in the 176 variants are correlated. These are tests of existing evidence with the candidate map fixed. They do not search for new windows, change decoded pixels, or rerun the upstream matcher.

## Reproduce

The trace reads the pinned v49 source, checks its SHA-256 and compiles a temporary copy with observation points. The driver accepts only the fixed 120-frame 256×144 test shape. It supplies identical clocks and the established coordinates before temporal screening. Only the zero offsets matter to this test. The unmodified support function also tests each missing vote on a copy. We required the original exclusions to match both interfaces and all traced windows to agree in both input orders on all 205 maps.

Use the [benchmark setup](README.md#reproduce). The first two commands check the saved measurements. To regenerate them set CACHE to the verified inputs and CORE to the pinned v49 FrameAlign checkout. Use the same encoder build and a Rust compiler. The measured run used a 10 GiB space floor. The default is 16 GiB.

```sh
set -eu
python3 -B -m unittest test_votes
python3 -IB votes.py
out=$(mktemp -d)
python3 -IB votes.py --cache "$CACHE" --source "$CORE/regional/temporal_mix.rs" --out "$out/votes.jsonl"
```

Each window lists its start, view (0 whole, 1 moving, 2 pooled), step, slot count, pattern (0 regular, 1 rising), supporters, individually necessary supporters and excluded centers. The optional center field records the absolute projection at 35 multiplied by a billion and rounded, followed by the strong flag.
