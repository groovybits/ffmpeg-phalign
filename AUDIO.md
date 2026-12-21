# AudioAlign and AVAlign

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

Use the [bridge.12 build](BRIDGE.md#reproduce-the-build) for these research filters. [The Rust implementation](https://github.com/groovybits/framealign/blob/43bd22f5d0003c923c0f7919eaceef6b473cfd98/AUDIO.md) also runs as a standalone CLI. Stock FFmpeg and the initial Cargo releases predate these additions.

### Comparing the sound

```sh
"$CLI" --audio-align ref.mkv copy.mkv
"$CLI" --audio-fingerprints ref.mkv
"$CLI" --audio-fingerprints ref.mkv copy.mkv
"$FF" -hide_banner -loglevel verbose -i ref.mkv -i copy.mkv \
  -filter_complex '[0:a:0][1:a:0]audioalign[ar][ac]' \
  -map '[ar]' reference.wav -map '[ac]' candidate.wav
```

The filter measures a single delay on two mono 48 kHz inputs and emits their common interval with sample clocks reset to zero. It leaves polarity, level and waveform differences intact after input conversion. Positive lag means later sound in the candidate. Verbose output also lists unscored acoustic anchors in microseconds on the input clocks. These can reveal a changed offset even when the filter refuses to output a single aligned interval. Use the two-file fingerprint command to inspect that case separately. The single-file command exports the codes.

### Checking relative A/V change with VMAF

```sh
"$CLI" --av-align ref.mkv copy.mkv
"$FF" -hide_banner -i ref.mkv -i copy.mkv \
  -filter_complex '[0:v:0][1:v:0][0:a:0][1:a:0]avalign=relock=1:texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1[vr][vc][ar][ac];[vc][vr]libvmaf=log_fmt=json:log_path=vmaf.json[q]' \
  -map '[q]' -map '[ar]' -map '[ac]' -f null -
```

Use a build with libvmaf. The four inputs are reference video, candidate video, reference audio and candidate audio. Outputs retain that order. The video pair uses the existing Rust picture matcher. The audio pair uses the independent audio matcher. The reported `av_delta_us` uses the incoming timestamps before either pair is retimed. It estimates how much the sound moved relative to the picture between versions. A changing matched picture delay, missing timing or too few pairs makes this value unknown. Video scoring uses only returned picture pairs.

Both filters wait for EOF. Supply at most 12 seconds of continuous audio per side, with at least 0.5 seconds in common and lag within ±2 seconds. The [video budget](BRIDGE.md) also applies to AVAlign. These are independent analysis timelines. Cutting video gaps need not remove any audio samples. Do not mux the results as a repaired show. For different languages, ambiguous music, silence or unreliable audio, use the video-only filter separately. Stereo downmix can erase content. Small changes in drift, short edits or repeated sounds can escape detection.

### Reproducing the generated evidence

Run from this branch with the executable paths from the build instructions, Python 3, NumPy and a normal system FFmpeg with AAC and FFV1 encoding. The optional VMAF check needs libvmaf in the patched executable.

```sh
python3 -B test_audioalign.py "$CLI" "$FF" --vmaf
```

[The test](test_audioalign.py) checks both input orders. In the reference run, all 32 PCM shifts and six AAC shifts matched the known sample offsets. A 44.1 kHz resampling test recovered a 120 ms delay with inverted polarity and about 6 dB lower level. The constant-offset test withheld silence, a periodic loop, unrelated audio, an internal skip and too little input.

A separate three-second signal lost 200 ms. The constant-offset check refused it. All reciprocal timing anchors reported the expected offset before and after the cut. There were 143 and 127 anchors for PCM, then 139 and 125 for AAC. Windows overlap and these counts are correlated. They do not quantify real-world recall. The repeated loop and unrelated sound gave no anchors.

The A/V fixtures returned 57, 59 and 60 pairs. Output picture and PCM bytes, indices, source timestamps, distances and VMAF frame counts were checked. The first fixture reported +137,271 µs. The second had a midstream picture deletion and reported unknown. The third included an 80 ms audio start-time difference. All video maps agreed with the standalone video-only profile.
