# Why one picture can cost its neighbor a match

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

Changing a single picture in a delivery made the matcher drop some of its unchanged neighbors. We traced all [26 losses](RIVALS.md#did-the-missing-picture-itself-change) to three decisions. **Only 13 came from a failed motion comparison next to the changed picture.** Treating every loss as a failed motion test would miss half the problem.

## Where the decision changed

The 26 observations came from 16 substitutions at eight development cases on two sources, Akiyo and Portrait Quiet. Some strengths affected the same position. There were 18 distinct combinations of case and pair. We kept every other decoded picture and timestamp fixed. The [observer](stage-build.py) records stages in a temporary copy of the pinned shared Rust core. Neither the matchers nor the observer receive the edit locations or correct pair list. The [replay](stage-trace.py) checks the clean and altered final maps against the independently measured native outputs.

| Decision | Lost matches | What the trace shows |
| --- | ---: | --- |
| Motion into or out of a strong candidate | 13 | The picture still won in both directions. Four incoming and nine outgoing motion checks failed. The other side still passed. |
| Support for a weak candidate | 7 | The earlier match needed support from overlapping windows on both sides. After the edit it stopped at the test for those votes and nearby disagreements. |
| Same-clock recovery | 6 | In Akiyo AVC and the freeze case, frame 11 still won its comparison. Frame 12 stopped winning. The three-picture rule needs both. The earlier pairs and gap hints stayed the same. |

[Stage traces](stage-results.json) list the stages at which each lost coordinate appears before and after the substitution. The numbered checks record entry to the comparison (1), a reciprocal direct win (2), supporting windows before and after (3 and 4), passage of the weak-candidate screen (5), spatial or motion support (6 or 7), no displacement (8) and valid incoming and outgoing transitions (9 and 10). A stop after 1 alone does not distinguish missing support from a nearby conflict. The same-clock windows use offsets relative to the lost picture.

## Retrying one transition

The [first experiment](neighbor.rs) only retries an interior candidate with one failed transition, a clear spatial win in both directions and mean squared error of at most 0.7 on the coarse gray grid. The neighboring picture must have a peak discrepancy of at least six gray levels and more than twice the candidate's peak. A square of up to 3×3 grid cells around it must hold more than half the squared discrepancy. We set the motion inside that square to zero on each side separately and repeat the original transition test. The rest of the picture must still show corresponding motion. We never replace output pixels or infer a match from a clock.

It recovered 13 of the 26 losses. Then we changed the candidate itself, one 16×12 rectangle at a time, at all 18 distinct sites. Where several substitutions lost a site we took the strongest. The changes were six or 24 code values of luma or eight of either chroma component. The retry accepted **25 changed pictures** in 72 trials, including 18 chroma changes. That version failed.

The [second experiment](neighbor-color.rs) checks the candidate's decoded Y, Cb and Cr planes before permitting a retry. On each overlapping 12×8 luma or 6×4 chroma patch it rejects an absolute mean signed difference above four code values. The stride is four luma pixels, including a final window against each far edge. The experiment requires full picture samples from both decks in regional file recovery. It leaves the existing decision alone if there is no retry. These controls use 256×144 8-bit 4:2:0 data, including the output of the 10-bit recipe.

| Trial group | Runs | Eligible | Before | First try | Second try | Wrong, first → second | Previously correct lost, second |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Only the neighboring picture changed | 16 | 1,788 | 1,068 | 1,081 | 1,079 | 0 → 0 | 0 |
| Full re-encodes of the changes | 56 | 5,784 | 3,899 | 3,914 | 3,912 | 0 → 0 | 0 |
| Earlier targeted changes | 16 | 1,792 | 1,056 | 1,056 | 1,056 | 0 → 0 | 0 |
| Original deliveries | 14 | 1,460 | 978 | 978 | 978 | 0 → 0 | 0 |
| Changes to the candidate as well | 72 | 7,936 | 5,528 | 5,604 | 5,599 | 25 → 0 | 0 |

The second try restored 11 of 26 losses on the isolated tests and 13 of 45 on the separately re-encoded deliveries. The two sets overlap. The 71 extra correct matches in the last row are other unchanged neighbors. These counts cannot be added to the fixed benchmark. All 14 original deliveries stayed unchanged. The same 72 probes that exposed the first error helped design the second check, so we needed a different test.

[First trial](neighbor-plain.json) · [First candidate edits](neighbor-focus-plain.json) · [Second trial](neighbor-color.json) · [Second candidate edits](neighbor-focus-color.json) · [Native comparison](neighbor-native.json)

## When opposite changes cancel

We retested each of the eight distinct positions the second version had rescued. We picked a fresh, deterministic rectangle per position, then tried four independent changes to the candidate itself. The first brightened the patch by four code values. Each other test alternated +8 and −8 in vertical stripes on one plane. Each stripe was two luma pixels or one chroma sample wide. We retained the original neighboring change and excluded both altered positions from the eligible map.

**Both actual tools accepted all 24 striped changes and three of the eight smaller flat changes.** A signed average can be near zero while every sample in the patch is different. In the 32 trials the second version recovered 24 genuine neighbors but admitted 27 wrong pairs, compared with 2,868 correct and zero wrong in the observed baseline. No previously correct pairs were lost. That makes the second version unsafe too. The [test](neighbor-stripes.py) fixes its positions using the earlier gains. The [results](neighbor-stripes.json) represent a deliberately difficult challenge, not an error rate for ordinary footage.

The signed check also reproduced the [24 earlier controls](counter-results.json) unchanged. Those still include eight wrong among 1,025 accepted by the native path and ten among 1,117 for the earlier web path. The web comparison used the existing module and decoded RGBA. It did not test a browser build of the retry. These additional checks are separate from the 386 fixed comparisons.

## Why a tighter cutoff also failed

We tried summing absolute differences before averaging, with a limit of three per patch. It rejected the alternating-sign pattern in a unit test but recovered **zero** additional matches over the original matcher across the [102 trials](neighbor-magnitude.json) in the first four rows of the table. We stopped that version at the instrumented Rust comparison. No filter score is claimed for it.

The [peak errors](neighbor-range.json) explain the tradeoff. The largest patch mean absolute error on the eight rescued, unchanged centers ranged from 3.11 to 5.59 code values. One of the 27 wrong centers peaked at only 4.68. A single threshold on that statistic could keep at most one of the eight clean sites while excluding those 27 errors. The signed statistic alone could keep none.

Combining the two statistics seemed to work on the data we used to pick the limits. A maximum absolute signed mean below four and maximum mean absolute difference at most six kept all eight clean sites and rejected the 27 known errors. We then applied that same screen to 48 new patches in different locations. Of 24 three-level flat changes, 21 passed. All 24 changes with alternating horizontal bands of ±4 passed too. **45 out of 48 escaped this screen.** This is a [patch-level check](neighbor-range.py) only. No new matches were produced or scored in this last test. The saved file lists signed and absolute peaks in Y, Cb, Cr order, scaled to 96 samples per plane.

The useful next question is whether the same region typically carries this error in nearby pictures. A global maximum can come from a completely different, highly textured part of the frame. Neither retry is enabled in FrameAlign or FFmpeg. The release score and the player are unchanged.

## Reproduce

Start in this directory. For an audit of the saved numbers run `python3 -IB stage-tally.py` with the [benchmark Python dependencies](../../RUNS.md). This verifies the attribution, matching denominators, trial identities, movement of individual pairs, native digests and coverage of the new probes. No media or downloads are needed for that check.

For a fresh run use the [previous setup](PIXELS.md#reproduce), including the baseline pixel-bridge, maps.json and a [verified offline cache](RIVALS.md#reproduce). Use Python 3.11 or newer, Rust 1.100.1 with rustfmt, Node 24 and FFmpeg and FFprobe 9.0.1 with the same fixture encoders. Use absolute paths. CORE is the [pinned core](https://github.com/groovybits/framealign/tree/6117138ec8f0f28098c8e4709f9ea8c7b0402038), FILTER is the [pinned adapter](https://github.com/groovybits/ffmpeg-phalign/tree/e2ae64e5d813fe0414226bdd9781489e6b5f55ad), BUILD holds the unmodified preview pair, PLAYER is the pinned VideoBench directory and out is a fresh scratch directory containing pixel-bridge and maps.json. The observers use Git archives and refuse ambiguous source substitutions. All output trees must be separate from installed programs.

```sh
set -eu
: "${CORE:?}" "${FILTER:?}" "${BUILD:?}" "${CACHE:?}" "${PLAYER:?}" "${out:?}"
rustc --edition=2021 -O clock-pool.rs -o "$out/clock-pool"
python3 -IB stage-build.py "$CORE" "$out/base"
python3 -IB stage-build.py "$CORE" "$out/plain" --trial
python3 -IB stage-build.py "$CORE" "$out/color" --color
python3 -IB stage-trace.py "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" \
    --cache "$CACHE" --checkpoints "$out/stages" --verify stage-results.json
for key in plain color; do
    set -- "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" "$out/$key" --cache "$CACHE"
    python3 -IB neighbor-trial.py "$@" --checkpoints "$out/$key-check" \
        --verify "neighbor-$key.json"
    python3 -IB neighbor-focus.py "$@" --checkpoints "$out/$key-focus" \
        --verify "neighbor-focus-$key.json"
done
```

Build the second version without observers for the actual CLI and FFmpeg comparison. The measurements used a fresh Rust static library and executable and relinked existing FFmpeg 9.0.1 objects after comparing three filter sources and one header with the pinned adapter. The old FFmpeg objects retain their earlier version label. This is diagnostic evidence only. The commands below build a new copy of FFmpeg using the [isolated build script](https://github.com/groovybits/ffmpeg-phalign/blob/e2ae64e5d813fe0414226bdd9781489e6b5f55ad/BRIDGE.md#reproduce-the-build) from the adapter pin. That script uses the verified FFmpeg archive from FFMPEG_ARCHIVE if supplied, otherwise it downloads and verifies the source archive. Allow the ordinary build and benchmark space budget. Keep the 16 GiB free-space floor. The native checks stage one comparison at a time with at most 32 MiB of temporary media.

```sh
test "$(git -C "$FILTER" rev-parse HEAD)" = e2ae64e5d813fe0414226bdd9781489e6b5f55ad
trial="$out/experimental"
mkdir "$trial"
python3 -IB stage-build.py "$CORE" "$out/src" --export
(
    cd "$out/src"
    rustc --edition=2021 --test bridge.rs -o "$out/tests"
    "$out/tests" temporal::isolated_tests
    rustc --edition=2021 -O --crate-name framealign --crate-type rlib bridge.rs
    CARGO_PKG_VERSION=0.3.0-beta.7-neighbor-test rustc --edition=2021 -O \
        --extern framealign=libframealign.rlib main.rs -o "$trial/framealign"
)
sh "$FILTER/build-bridge.sh" "$out/src" --enable-filter=settb,extractplanes,vstack \
    --enable-zlib > "$out/build.log"
ff=$(sed -n 's/^Research executable: //p' "$out/build.log")
test -x "$ff"
cp "$ff" "$trial/ffmpeg"
python3 -IB neighbor-native.py "$out/clock-pool" "$trial" --cache "$CACHE" \
    --checkpoints "$out/native" --verify neighbor-native.json
node pixel-challenge.cjs "$PLAYER" "$trial" "$out/pixel-bridge" "$out/maps.json" counter-results.json
python3 -IB neighbor-stripes.py "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" "$trial" \
    --cache "$CACHE" --checkpoints "$out/stripes" --verify neighbor-stripes.json
python3 -IB stage-tally.py
```

The [native checker](neighbor-native.py) compares both input orders and both entry points using the [map verifier](../../compare.py) and [bounded staging](rival-actual.py). It checks frame coordinates, input times, distances, steps, gap information and the bytes on both output pins. Each trial counts once after the two directions agree. The observer digest covers coordinates, distances and output bytes. Fresh checkpoint directories are required when inputs, tools or code change. Omit a generator's final `--verify` option and path to print new JSON. No source footage, reserve clips or installed tool changes are needed to inspect the saved numbers.

To check the rejected magnitude variant and inspect the per-plane evidence, continue in the same environment. The isolated tests exercise individual decisions without running the rest of the library test suite.

```sh
python3 -IB stage-build.py "$CORE" "$out/magnitude" --color --magnitude
python3 -IB neighbor-trial.py "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" "$out/magnitude" \
    --cache "$CACHE" --checkpoints "$out/magnitude-check" --verify neighbor-magnitude.json
python3 -IB stage-build.py "$CORE" "$out/absolute-src" --export --magnitude
(
    cd "$out/absolute-src"
    rustc --edition=2021 --test bridge.rs -o "$out/abs-tests"
    "$out/abs-tests" temporal::isolated_tests temporal::magnitude_tests
)
python3 -IB neighbor-range.py "$out/clock-pool" --cache "$CACHE" \
    --checkpoints "$out/peaks" --verify neighbor-range.json
```
