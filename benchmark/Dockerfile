# SPDX-License-Identifier: LGPL-2.1-or-later
# Build with Docker or Podman using benchmark/ as the context. No source media.
ARG BASE=docker.io/library/debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
FROM ${BASE} AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates cargo curl git meson nasm ninja-build patch \
    pkg-config python3 rustc xxd xz-utils zlib1g-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN set -eu; \
    curl -fsSL --retry 3 https://github.com/Netflix/vmaf/archive/refs/tags/v3.2.1.tar.gz -o vmaf.tar.gz; \
    echo '5df7386911bc15fd1ca783132528748d219768ae4fc5f8e0b61184f041648092  vmaf.tar.gz' | sha256sum -c -; \
    tar -xzf vmaf.tar.gz; \
    mkdir /opt/models; \
    cp vmaf-3.2.1/model/vmaf_v0.6.1.json vmaf-3.2.1/model/vmaf_v0.6.1neg.json vmaf-3.2.1/model/vmaf_v1.0.16/vmaf_v1.0.16_3d0h.json /opt/models/; \
    echo '5950d61fa1f861bd45d8149d80539ed9f3376cfc2495b8f0fa8e9f57cb131ee3  /opt/models/vmaf_v0.6.1.json' | sha256sum -c -; \
    echo '1fcda193aaa2a3136471b7516b3c5dc344546c05fcde2d58609f8c60a2387392  /opt/models/vmaf_v0.6.1neg.json' | sha256sum -c -; \
    echo 'e4cf8c147e1368b35497d772920bc92f98c1ad7853c1033d8a836947f427140e  /opt/models/vmaf_v1.0.16_3d0h.json' | sha256sum -c -; \
    meson setup vmaf-build vmaf-3.2.1/libvmaf --prefix=/opt/vmaf --libdir=lib \
        --buildtype=release --default-library=shared -Denable_tests=false \
        -Denable_docs=false -Denable_tools=false -Dbuilt_in_models=true; \
    meson compile -C vmaf-build -j 2; meson install -C vmaf-build

# Both upstream bridge scripts verify the FFmpeg tarball and build their own Rust staticlib.
ENV FFMPEG_ARCHIVE=/build/ffmpeg-9.0.1.tar.xz PKG_CONFIG_PATH=/opt/vmaf/lib/pkgconfig LD_LIBRARY_PATH=/opt/vmaf/lib
RUN curl -fsSL --retry 3 https://ffmpeg.org/releases/ffmpeg-9.0.1.tar.xz -o "$FFMPEG_ARCHIVE"
RUN set -eu; \
    checkout() { \
        git init -q "$1"; \
        git -C "$1" fetch --depth=1 "https://github.com/groovybits/$1.git" "$2"; \
        git -C "$1" checkout -q --detach FETCH_HEAD; \
        test "$(git -C "$1" rev-parse HEAD)" = "$2"; \
    }; \
    build_pair() { \
        mkdir -p "/build/$1" "/opt/$1"; cd "/build/$1"; \
        checkout framealign "$2"; checkout ffmpeg-phalign "$3"; \
        cargo build --release --frozen --manifest-path framealign/Cargo.toml; \
        JOBS=2 sh ffmpeg-phalign/build-bridge.sh "$PWD/framealign" \
            --enable-libvmaf --enable-zlib --enable-demuxer=mpegts,yuv4mpegpipe \
            --enable-decoder=hevc,vp9,mpeg2video --enable-parser=hevc,vp9,mpegvideo \
            --enable-filter=libvmaf,settb,setparams,extractplanes,vstack,xstack,testsrc2,anullsink \
            --enable-muxer=yuv4mpegpipe; \
        install -m 755 framealign/target/release/framealign "/opt/$1/"; \
        install -m 755 ffmpeg-phalign/build.*/ffmpeg-9.0.1/ffmpeg "/opt/$1/"; \
        printf '%s\n' "$2" "$3" > "/opt/$1/revisions"; \
    }; \
    build_pair beta2 48cda30e3268074264cd409f2d78fef244dfbad4 3de899fb6b960688b51d9accde22baef430d0517; \
    build_pair regional bf1836d051a37999611fb9af6cfc54f02fc61812 fbbb9db444dd13072fe54c00e3837e1397060b9f

FROM ${BASE}
# Keep the system ffmpeg/ffprobe for encoding the test matrix, separate from each matcher.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl ffmpeg python3 python3-numpy && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/vmaf/lib/libvmaf.so* /usr/local/lib/
COPY --from=build /opt/models/ /opt/models/
COPY --from=build /opt/beta2/ /opt/beta2/
COPY --from=build /opt/regional/ /opt/regional/
ENV BETA=/opt/beta2 NEXT=/opt/regional MODEL=/opt/models/vmaf_v1.0.16_3d0h.json PYTHONDONTWRITEBYTECODE=1
RUN ldconfig
WORKDIR /opt/benchmark
USER 65532:65532
# Score eight generated pictures with all three models on each actual FFmpeg build.
RUN set -eu; \
    for tool in "$BETA" "$NEXT"; do \
        "$tool/framealign" --version; \
        "$tool/ffmpeg" -nostdin -v error -xerror -filter_complex_threads 1 \
          -filter_complex "testsrc2=s=1920x1080:r=8:d=1,split[a][b];[a][b]libvmaf=model='path=$MODEL\:name=v1\:cambi.enc_width=1920\:cambi.enc_height=1080\:cambi.enc_bitdepth=8|version=vmaf_v0.6.1neg\:name=neg|version=vmaf_v0.6.1\:name=legacy':n_threads=1:log_fmt=json:log_path=/tmp/smoke.json[out]" \
          -map '[out]' -f null -; \
        python3 -c 'import json, math; f=json.load(open("/tmp/smoke.json"))["frames"]; assert len(f)==8 and all(math.isfinite(r["metrics"][k]) for r in f for k in ("v1","neg","legacy"))'; \
        rm /tmp/smoke.json; \
    done
COPY *.py sources.json ./
# Exercise the real CLI and graph paths, including the regional Y4M pipe.
RUN set -eu; \
    ffmpeg -nostdin -v error -xerror -f lavfi -i testsrc2=s=256x144:r=25:d=1 \
        -threads 1 -c:v ffv1 /tmp/identity.mkv; \
    python3 -c 'from pathlib import Path; import compare, media; p=Path("/tmp/identity.mkv"); f=media.decode(p,25); assert all(compare.run(d/"framealign",d/"ffmpeg",d.name,[p,p],[f,f],p.parent) for d in map(Path,("/opt/beta2","/opt/regional")))'; \
    rm /tmp/identity.mkv
CMD ["python3", "bench.py", "--list"]
