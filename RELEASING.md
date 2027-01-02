# Maintaining FFmpeg PHAlign in Perception Studio

The [VideoBench release checklist](https://github.com/groovybits/videobench/blob/main/RELEASE-CHECKLIST.md) coordinates Perception Studio. Use the [roadmap](https://ensomnia.net/lab/roadmap/) to find the next milestone. For example, the 1.1.1 web player uses the 1.1.0 suite manifest. Leave the suite tags in place for a web-only patch.

Start with `git status --short --branch` and `git rev-parse HEAD`. Preserve existing work. Follow [CONTRIBUTING.md](CONTRIBUTING.md) on a focused branch from current `main`. Link related pull requests and merge to `main` after review and checks. For a backport, confirm the maintenance branch (for example `release/1.1`) and open a separate pull request linking the original commit.

## Check the filters

Use the [combined build requirements](README.md#rust-and-c-filters-together), pkg-config, libvmaf, Python 3.11+, NumPy and a separate FFmpeg with FFprobe, FFV1, libx264 and testsrc2. Put the matching core at `../framealign`. Start in the filter repository with both checkouts clean and pinned.

```sh
cargo fmt --check
cargo test --locked --offline
cargo build --release --locked --offline --manifest-path ../framealign/Cargo.toml
sh build-bridge.sh ../framealign --enable-libvmaf --enable-filter=libvmaf
```

Set `FF` to the executable path printed by the build. Rebuild after changing the core.

```sh
python3 -B test_cli_defaults.py "$FF" ../framealign/target/release/framealign
python3 -B crate-test/check.py ../framealign . "$FF"
```

Compare the CLI and filter maps in both directions. The [two-crate test](crate-test/check.py) expects 119 pairs with original timestamps for each filter, metric and order. The [optional FFmpeg prototype](upstream/README.md) remains local. It has not been submitted upstream. Rolling comparisons for long recordings remain exploratory.

## Release a filter change independently

For a user-facing filter change, update the package, changelog and release entry in the same change. Check the default invocation on representative clips before tagging. Run `python3 -B test_buffer.py "$FF" --hd` for the shared picture budget and `python3 -B test_rolling_hd.py "$FF"` for rolling comparisons. After the merge, publish the component tag, GitHub release, crate and Homebrew update as each is ready. Verify the tag, release page, installed filter help and a real comparison. Track any channel still pending explicitly.

Use the exact released revision when the next suite adopts the filter. Leave existing suite manifests and tags intact. Change `.github/published-suite` only for the coordinated workflow.

## Coordinate a stable release

1. For a changed filter pin, choose an unused `ffmpeg-phalign` version. Update `Cargo.toml`, `Cargo.lock`, README, [crate guide](CRATE.md), [changelog](CHANGELOG.md) and [release entry](.github/RELEASES.md).
2. Give VideoBench the tested commit for `components.filter` and `test_support.ph` in `suite.json`. Check the package version and linked core against their respective pins.
3. Follow the suite checklist for authorized publication. Verify the [crates.io graph helper](https://crates.io/crates/ffmpeg-phalign), checksum and commit. Verify this repository’s tag before VideoBench publishes. For 1.1.0, compare `git rev-parse "suite-v1.1.0^{commit}"` with `components.filter.revision` in the suite manifest.

After VideoBench publishes the stable release, set [published-suite](.github/published-suite) to the exact tag in a separate change to `main`. The [notes workflow](.github/workflows/release-notes.yml) checks the existing tag and manifest pin. Verify the public [GitHub release](https://github.com/groovybits/ffmpeg-phalign/releases) against [the entry for that tag](.github/RELEASES.md). Check the patched executable separately through [Homebrew](https://github.com/groovybits/homebrew-ensomnia/blob/main/RELEASING.md).

## Resume or recover

Leave the next maintainer or agent the branch, commit, pull request, suite tag, checks and results, publication links, blocker and next action. Recheck each channel and retry only the failed step. Preserve published tags and successful crate uploads. Use a new version for changed source. Restore both previous native tools together, keeping stock FFmpeg available.
