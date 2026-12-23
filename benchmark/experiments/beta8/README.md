# Same movement, different exposures

Christi Kennedy · Ensomnia Labs · December 22, 2026

A camera records 60 pictures each second. Two 30 fps copies can preserve different halves of that recording. One keeps source pictures 0, 2, 4 and the other keeps 1, 3, 5. They show the same movement and can have identical timestamps. Yet none of the pictures came from the same exposure. For an exact frame comparison the correct number of pairs is zero.

We generated five scenes to test this distinction in [FrameAlign](https://github.com/groovybits/framealign/tree/6117138ec8f0f28098c8e4709f9ea8c7b0402038) and the [Rust-backed FFmpeg filter](https://github.com/groovybits/ffmpeg-phalign/tree/e2ae64e5d813fe0414226bdd9781489e6b5f55ad). The numbers below describe released Beta 7 with regional recovery enabled. Both tools agreed in both input orders. Each comparison counts once.

| Generated group | Comparisons | Correct / eligible | Missed | False pairs | Exact maps |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pan, small moving object and parallax | 30 | 1,233 / 1,233 | 0 | 43 | 23 / 30 |
| Court and instrument dial | 16 | 659 / 702 | 43 | 9 | 11 / 16 |

Finding every shared picture can still leave false pairs. On the first group, seven comparisons included pictures with different exposure IDs. The second group contained three such comparisons. In these tests all 52 false pairs occurred outside the eligible set. Treat them separately from the misses. Empty output is correct only when no source exposures are shared.

## Reproduce

From the root of this repository, use Python 3 with NumPy. The first command checks the [recorded maps](beta7.json) against independently generated exposure labels without opening video files.

```sh
python3 -IB benchmark/experiments/beta8/check.py
```

To run the pictures, put FFmpeg with libx264, FFV1 and FFprobe on PATH. Supply the paired CLI and patched FFmpeg as separate executables. The reference run used FFmpeg 9.0.1, NumPy 2.5.2 and the source revisions linked above. See the [build instructions](https://github.com/groovybits/ffmpeg-phalign/blob/e2ae64e5d813fe0414226bdd9781489e6b5f55ad/BRIDGE.md) and [build script](https://github.com/groovybits/ffmpeg-phalign/blob/e2ae64e5d813fe0414226bdd9781489e6b5f55ad/build-bridge.sh). An ordinary FFmpeg executable can prepare the files. The comparison requires the paired build containing the framealign filter.

```sh
python3 -IB benchmark/experiments/beta8/check.py \
  --cli "$(command -v framealign)" --ffmpeg "$(command -v ffmpeg-phalign)" \
  --case pan-splice
python3 -IB benchmark/experiments/beta8/check.py \
  --cli "$(command -v framealign)" --ffmpeg "$(command -v ffmpeg-phalign)" \
  --out my-exposure-check.json
```

The first command exercises a phase change at a cut. The second runs all 46 cases. The checker refuses to overwrite an existing result. It reports lost or gained correct pairs and new or removed false pairs against Beta 7. Changes to encoder builds, CPU paths or numerical libraries can change the decoded frames. The verifier stops on a different input digest so an encoder change cannot be mistaken for a matcher change.

## What the check measures

[The generator](exposures.py) renders each picture directly from an integer exposure ID. Shared IDs define truth before encoding. Each scene uses lossless FFV1 on the reference side. Selected deliveries use H.264 at CRF 28 or 32 with a maximum GOP of 29 and up to two B-frames. Controls include a head trim, a clock jump, and edits that start or end a period of common exposures. Additional cases vary the presentation intervals or change the entire scene.

[The verifier](check.py) checks FFprobe timestamps and the normalized CLI clocks. The [paired harness](../../compare.py) checks the filter's emitted coordinates, distances, timing, cadence steps, gap hints and both decoded output streams. It verifies pixels against their own inputs. File hashes of the raw outputs must agree after swapping decks. A timing suggestion never counts as an exact match.

These small, silent, generated clips exercise specific failure modes. They are separate from the [fixed 386-comparison regression suite](../beta3/FIELDS.md). The numbers do not estimate how often these conditions occur in broadcast or streaming traffic.
