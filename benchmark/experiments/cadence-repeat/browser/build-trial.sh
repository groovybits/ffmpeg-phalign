#!/bin/sh
set -eu
# Run in the isolated VideoBench checkout with a wasm32 sysroot.
src=matcher/framealign-0.3.0-alpha.9-bridge.12
if [ -n "${1:-}" ]; then
    cp "$1" "$src"/rate_repeat.rs
    sed -e '/^mod cadence;$/a\
mod rate_repeat;
' -e '/^    let result = engine::compare_prepared/ {
s/let result/let mut result/
a\
    rate_repeat::recover(\
        \&mut result.map,\
        [\&left.clip.hashes, \&right.clip.hashes],\
        [a, b],\
        clocks,\
    );
}' bridge-original.rs > "$src"/bridge.rs
    out=trial
else
    if [ ! -e bridge-original.rs ]; then
        cp "$src/bridge.rs" bridge-original.rs
        cp lab/videobench/engine/framealign.wasm shipped.wasm
    fi
    cp bridge-original.rs "$src/bridge.rs"
    cp shipped.wasm lab/videobench/engine/framealign.wasm
    out=base
fi
sh matcher/build.sh "../$out.wasm"
if [ "$out" = base ]; then
    cmp base.wasm lab/videobench/engine/framealign.wasm
else
    cp trial.wasm lab/videobench/engine/framealign.wasm
fi
rustc --edition=2021 --crate-name framealign --crate-type rlib -C opt-level=2 \
    "$src/bridge.rs" -o libframealign.rlib
rustc --edition=2021 --crate-name native -C opt-level=2 --extern "framealign=libframealign.rlib" \
     matcher/native.rs -o "$out-native"
