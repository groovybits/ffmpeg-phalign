# Running the alignment and quality checks

Use a fresh output directory for each run. See the [protocol](README.md) for ground truth, splits, [attribution and usage terms](README.md#sources-and-attribution). Results are aggregate examples from a Mac. Encoder and decoder versions affect the decoded inputs.

## Docker or Podman

Build from the ffmpeg-phalign repository root. No video, cache, credentials or results are copied into this image. The image builds the two pinned Rust/FFmpeg pairs from source. It uses the distro FFmpeg to create fixtures and the patched builds to compare them. The container has no web service and runs as an unprivileged user. The public VideoBench player and its optional [native analysis container](https://github.com/groovybits/videobench/blob/main/HOME.md) serve different purposes.

```sh
docker build -t localhost/framealign-benchmark:v1 benchmark
mkdir -p evidence
docker run --rm --user "$(id -u):$(id -g)" --cap-drop ALL \
  -v "$PWD/evidence:/evidence" localhost/framealign-benchmark:v1 sh -ec '
    python3 bench.py --source bus --case drop_one --out /evidence/bus \
      --beta2 "$BETA/framealign" "$BETA/ffmpeg" \
      --regional "$NEXT/framealign" "$NEXT/ffmpeg"
  '
```

With Podman, use the same Dockerfile. The following example runs entirely offline after the build and generates a 1080p SDR test pattern.

```sh
podman build -t localhost/framealign-benchmark:v1 benchmark
mkdir -p evidence
podman run --rm --userns=keep-id --network none --cap-drop ALL \
  -v "$PWD/evidence:/evidence" localhost/framealign-benchmark:v1 sh -ec '
    python3 quality.py --ffmpeg "$NEXT/ffmpeg" --model "$MODEL" --out /evidence/quality.json
  '
```

On SELinux hosts add the appropriate volume label to a dedicated output directory. For a fully offline alignment run, mount a permitted source cache read only, supply --offline --cache /cache and disable network access. Check both host and VM free space. Checks inside a VM see the guest volume. Preserve the tested image digest and the tool hashes when comparing runs. The base image and alignment sources are pinned. Distro packages can change between builds.

## Local execution

Run these commands in benchmark/. Set BETA and NEXT as in the [build table](README.md#compare-builds). Set CACHE to a folder containing the required sources with the filenames from sources.json. The core bench also works without a cache by dropping --offline and --cache. The optional Crowd checks require an authorized local copy from [UT Austin LIVE](https://live.ece.utexas.edu/research/beyond8bits/index.html) with the upstream notice.

```sh
set -eu
python3 -W error -m unittest test_bench test_colour
out=$(mktemp -d)
set -- --beta2 "$BETA/framealign" "$BETA/ffmpeg" --regional "$NEXT/framealign" "$NEXT/ffmpeg"
for split in development evaluation
do
  python3 bench.py "$@" --split "$split" --offline --cache "$CACHE" --out "$out/core-$split"
done
python3 summarize.py "$out/core-development" "$out/core-evaluation" --out "$out/core-summary"
python3 conversion.py "$@" --offline --cache "$CACHE" --out "$out/core-depth"
for source in bus foreman
do
  python3 transport.py "$@" --input "$CACHE/${source}_cif.y4m" --out "$out/$source.json"
done
printf '%s\n' "$out"
```

For Crowd use the same shell session. These are additional research-only comparisons.

```sh
for split in development evaluation
do
  python3 bench.py "$@" --track crowd --split "$split" --offline --cache "$CACHE" --out "$out/crowd-$split"
done
python3 conversion.py "$@" --track crowd --offline --cache "$CACHE" --out "$out/crowd-depth"
python3 summarize.py "$out/core-development" "$out/core-evaluation" \
  "$out/crowd-development" "$out/crowd-evaluation" --out "$out/full"
diff -u evidence/cases.csv "$out/full/cases.csv"
```

The summary script refuses partial splits, duplicate cases and mixed tools. The published conversion and transport JSON arrays contain the separate per-source reports sorted by input report path. Transport digests can vary by muxer. Use the case coordinates to investigate any numerical difference.

## Keeping VMAF comparable

The image checks the [3.2.1 archive](https://github.com/Netflix/vmaf/releases/tag/v3.2.1) against SHA-256 `5df7386911bc15fd1ca783132528748d219768ae4fc5f8e0b61184f041648092`. Both the current release and its predecessor report 3.2.0 internally. Inspect the linked library and verify the release artifact separately. The model JSON must match the [pinned digest](quality.py). Run the same experiment with both executables.

```sh
MODEL="$(brew --prefix libvmaf)/share/libvmaf/model/vmaf_v1.0.16/vmaf_v1.0.16_3d0h.json"
python3 quality.py --ffmpeg "$BETA/ffmpeg" --model "$MODEL" --out "$out/beta.json"
python3 quality.py --ffmpeg "$NEXT/ffmpeg" --model "$MODEL" --out "$out/regional.json"
```

On Linux use MODEL from the benchmark image or set it to the verified file. The harness compares all three models in one pass on the same retained 1080p pictures. The standard v1 model includes chroma features and uses the pre-upscale coded dimensions for CAMBI. The v0.6.1neg model is the separate codec comparison without enhancement gain. The historical v0.6.1 score permits comparisons to earlier work. Do not pool model outputs or substitute a different model when one fails.

The [colour transform](colour.py) is an experimental matching aid. It handles declared limited/full 8- and 10-bit planar YCbCr for supported SDR and BT.2020 nonconstant-luminance PQ or HLG. It assumes progressive, constant tags and a known orientation. Missing metadata requires an explicit compatible SDR assumption. Untagged sources are never inferred to be HDR from bit depth. See [BT.2100](https://www.itu.int/rec/R-REC-BT.2100/en), [BT.1886](https://www.itu.int/rec/R-REC-BT.1886/en) and [BT.2408](https://www.itu.int/dms_pub/itu-r/opb/rep/R-REP-BT.2408-8-2024-PDF-E.pdf). Our 1,000-nit HLG display assumption, highlight shoulder and SDR-to-HDR white alignment are benchmark choices. Preserve the original high-bit-depth pictures for quality analysis. The current SDR quality test does not supply a validated HDR quality score.

## Calibrate two machines without an encoder

From the source checkout, use the same MODEL path as above. The first command exercises the Netflix CLI and the other two exercise the actual filters. Compare [the raw input digests and expected scores](calibration/expected.json) before comparing encoder output. These eight frame pairs are deterministic. Each reported model score must be within 0.01 points of the pinned value. A change to the release or model requires a deliberate recheck.

```sh
python3 calibration/check.py --model "$MODEL"
python3 calibration/check.py --model "$MODEL" --ffmpeg "$BETA/ffmpeg"
python3 calibration/check.py --model "$MODEL" --ffmpeg "$NEXT/ffmpeg"
```

The [independent Linux check](../.github/workflows/quality-calibration.yml) rebuilds the verified release and exercises the CLI. For an image check, mount the checkout’s calibration directory read only and use the patched FFmpeg in the image.

```sh
docker run --rm --network none --cap-drop ALL -v "$PWD/calibration:/check:ro" \
  localhost/framealign-benchmark:v1 sh -ec 'python3 /check/check.py --model "$MODEL" --ffmpeg "$NEXT/ffmpeg"'
```
