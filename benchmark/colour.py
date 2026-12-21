# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fixed-light matching proxies for progressive, constant-tag benchmark video.

ITU-R BT.2100 tables 4/5 (PQ and HLG), BT.1886 ideal-black SDR and
BT.2408 HDR reference white. SDR 100 cd/m² white is gain-matched to 203
cd/m² before the same fixed shoulder as HDR. This is a matching policy,
not an HDR mastering transform. No frame-dependent exposure or metadata
from the other deck is used. Stats describe active source display light
before gain, resize, padding or tone mapping. Dynamic metadata is ignored.
"""
import json
import re
import subprocess
import threading
from fractions import Fraction
from pathlib import Path

import numpy as np

_W, _H = 256, 144
_WHITE = 203.0
_TAGS = ("color_range", "color_space", "color_transfer", "color_primaries")
_SDR = ("bt709", "smpte170m", "bt470bg")
_K = {"bt709": (.2126, .0722), "smpte170m": (.299, .114),
      "bt470bg": (.299, .114), "bt2020nc": (.2627, .0593)}
# D65 linear-light RGB -> BT.709, derived from the primary chromaticities.
_RGB = {
    "bt709": np.eye(3),
    "bt2020": [[1.660491, -.587641, -.072850], [-.124550, 1.132900, -.008350],
               [-.018151, -.100579, 1.118730]],
    "smpte170m": [[.939542, .050181, .010277], [.017772, .965793, .016435],
                  [-.001622, -.004370, 1.005992]],
    "bt470bg": [[1.044043, -.044043, 0], [0, 1, 0], [0, .011793, .988207]],
}


def _profile(stream, fallback):
    if fallback is not None and fallback not in _SDR:
        raise ValueError("Fallback must be bt709, smpte170m or bt470bg (limited SDR)")
    tags = [stream.get(k) for k in _TAGS]
    if stream["pix_fmt"].startswith("yuvj") and tags[0] in (None, "unknown"):
        tags[0] = "pc"
    assumed = [k for k, v in zip(_TAGS, tags) if v in (None, "unknown", "unspecified")]
    if assumed:
        if not fallback:
            raise ValueError("Missing colour tags, specify a known SDR fallback: " + ", ".join(assumed))
        policy = ("tv", fallback, "bt709" if fallback == "bt709" else "smpte170m", fallback)
        if any(v != default for k, v, default in zip(_TAGS, tags, policy) if k not in assumed):
            raise ValueError("SDR fallback conflicts with declared colour tags")
        tags = policy
    rng, matrix, trc, prim = tags
    hdr = matrix == "bt2020nc" and trc in ("smpte2084", "arib-std-b67") and prim == "bt2020"
    sdr = matrix in _SDR and trc in ("bt709", "smpte170m") and prim in _SDR
    if rng not in ("tv", "pc") or not (hdr or sdr):
        raise ValueError("Unsupported colour profile")
    return dict(zip(_TAGS, tags)), assumed


def _eotf(x, trc):
    """Return nits for PQ/SDR or relative scene light before the HLG OOTF."""
    if trc == "smpte2084":
        a = x ** (32 / 2523)
        return 10000 * (np.maximum(a - 3424/4096, 0) / (2413/128 - (2392/128)*a)) ** (16384/2610)
    if trc == "arib-std-b67":
        return np.where(x <= .5, x*x/3, (np.exp((x-.55991073)/.17883277)+.28466892)/12)
    return 100 * x**2.4


def _linear(yuv, bits, profile, lut):
    y, cb, cr = yuv.astype(np.float32)
    if profile["color_range"] == "tv":
        scale = 1 << (bits-8)
        y -= 16 * scale
        y /= 219 * scale
        span = 224 * scale
    else:
        span = (1 << bits) - 1
        y /= span
    for c in (cb, cr):
        c -= 1 << (bits-1)
        c /= span
    kr, kb = _K[profile["color_space"]]
    kg = 1 - kr - kb
    r = y + 2*(1-kr)*cr
    b = y + 2*(1-kb)*cb
    g = (y - kr*r - kb*b) / kg
    rgb = np.stack([r, g, b])
    np.clip(rgb, 0, 1, out=rgb)
    rgb = lut[np.rint(rgb*65535).astype(np.uint16)]
    if profile["color_transfer"] == "arib-std-b67":
        # 1000-nit, zero-black display with system gamma 1.2.
        rgb *= 1000 * (kr*rgb[0] + kg*rgb[1] + kb*rgb[2])**.2
    return rgb


def _resize_axis(a, size):
    """Resize the last axis by pixel-area integration or bilinear expansion."""
    n = a.shape[-1]
    if size == n:
        return a
    if size > n:
        x = np.clip((np.arange(size)+.5)*n/size-.5, 0, n-1)
        i = x.astype(int)
        t = (x-i).astype(np.float32)
        return a[..., i]*(1-t) + a[..., np.minimum(i+1, n-1)]*t
    edges = np.arange(size)*n/size
    i = edges.astype(int)
    # Add the partial right pixel and subtract the partial left pixel.
    partial = a[..., i] * (edges-i).astype(np.float32)
    total = np.add.reduceat(a, i, axis=-1)
    total -= partial
    total[..., :-1] += partial[..., 1:]
    return total * (size/n)


def _tone(rgb):
    """Preserve luminance through 75% of diffuse white, roll off to unity.

    Reduce out-of-gamut chroma along the line to neutral at fixed luminance.
    """
    y = np.maximum(.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2], 0)
    t = np.maximum(y-.75, 0)
    mapped = np.minimum(y, .75) + .25*t/(t+.25)
    chroma = (rgb-y) * (mapped/np.maximum(y, 1e-12))
    gain = np.minimum(1, np.minimum(mapped/np.maximum(-chroma.min(axis=0), 1e-12),
                                    (1-mapped)/np.maximum(chroma.max(axis=0), 1e-12)))
    return np.clip(mapped + gain*chroma, 0, 1)**(1/2.4)


def _pack(rgb):
    r, g, b = _tone(rgb)
    y = .2126*r + .7152*g + .0722*b
    h, w = y.shape
    x0, y0 = (_W-w)//2, (_H-h)//2
    luma = np.full((_H, _W), 16, np.uint8)
    luma[y0:y0+h, x0:x0+w] = np.rint(16 + 219*y)
    planes = [luma.tobytes()]
    for c, k in ((b, .0722), (r, .2126)):
        plane = np.full((_H//2, _W//2), 128, np.uint8)
        avg = (c-y).reshape(h//2, 2, w//2, 2).mean(axis=(1, 3))
        plane[y0//2:(y0+h)//2, x0//2:(x0+w)//2] = np.rint(128 + 112*avg/(1-k))
        planes.append(plane.tobytes())
    return b"".join(planes)


def _read(path, n, width, height, bits, rng):
    # Only chroma reconstruction runs in swscale. Keep the input bit depth
    # and range until unpacking it explicitly. Never capture a whole raw clip.
    fmt = "yuv444p10le" if bits == 10 else "yuv444p"
    vf = f"scale=iw:ih:flags=bilinear+accurate_rnd:in_range={rng}:out_range={rng},format={fmt}"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1",
               "-filter_threads", "1", "-protocol_whitelist", "file,pipe", "-noautorotate",
               "-i", path, "-map", "0:v:0", "-an", "-vf", vf, "-frames:v", str(n),
               "-fps_mode", "passthrough", "-threads", "1", "-f", "rawvideo", "pipe:1"]
    stride = 3 * width * height * (2 if bits == 10 else 1)
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        timer = threading.Timer(180, proc.kill)
        timer.start()
        try:
            for _ in range(n):
                raw = proc.stdout.read(stride)
                if len(raw) != stride:
                    raise ValueError("Could not decode the requested number of full pictures")
                yield np.frombuffer(raw, dtype="<u2" if bits == 10 else "u1").reshape(3, height, width)
            if proc.stdout.read(1) or proc.wait(timeout=10):
                raise ValueError("Unexpected decoder output or failure")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def normalize(path: Path, n: int, *, fallback: str | None = None) -> tuple[list[bytes], dict]:
    """Return limited-range BT.709 yuv420p frames and a path-free audit.

    A missing tag requires an explicit compatible limited-range SDR fallback
    of bt709, smpte170m (525) or bt470bg (625). Never infer HDR from depth.
    """
    if not 1 <= n <= 1200:
        raise ValueError("Expected 1–1200 pictures")
    path = path.resolve(strict=True)
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-threads", "1", "-protocol_whitelist", "file,pipe",
        "-select_streams", "v:0", "-show_entries", "stream=width,height,pix_fmt,"
        "sample_aspect_ratio,field_order,color_range,color_space,color_primaries,color_transfer"
        ":stream_side_data=rotation", "-of", "json", path], timeout=30)
    stream, = json.loads(probe)["streams"]
    fmt = stream["pix_fmt"]
    if not re.fullmatch(r"yuvj?4(?:20|22|44)p(?:10le)?", fmt):
        raise ValueError("Expected 8/10-bit planar YCbCr")
    if stream.get("field_order", "unknown") not in ("progressive", "unknown") or any(
            s.get("rotation") for s in stream.get("side_data_list", [])):
        raise ValueError("Deinterlace and apply display rotation before normalization")
    bits = 10 if fmt.endswith("10le") else 8
    p, assumed = _profile(stream, fallback)
    iw, ih = stream["width"], stream["height"]
    if not (0 < iw <= 8192 and 0 < ih <= 8192 and iw*ih <= 4096*2160):
        raise ValueError("Picture exceeds benchmark bounds")
    sar = stream.get("sample_aspect_ratio", "1:1")
    ratio = iw/ih * (float(Fraction(sar.replace(":", "/"))) if sar not in ("0:1", "N/A") else 1)
    w = max(4, 4*round(min(_W, _H*ratio)/4))
    h = max(4, 4*round(min(_H, _W/ratio)/4))
    trc = p["color_transfer"]
    white = _WHITE if trc in ("smpte2084", "arib-std-b67") else 100.
    lut = _eotf(np.linspace(0., 1., 65536), trc).astype(np.float32)
    matrix = np.asarray(_RGB[p["color_primaries"]], dtype=np.float32)
    # Physical luminance weights follow the primaries, not the Y' coefficients.
    weights = np.array([.2126, .7152, .0722]) @ matrix
    if p["color_primaries"] == "bt2020":
        weights = np.array([.2627, .678, .0593])
    frames = []
    low, high, total = float("inf"), 0., 0.
    for yuv in _read(path, n, iw, ih, bits, p["color_range"]):
        # Bound peak memory even on UHD. Shrink horizontally in strips.
        partial = np.empty((3, ih, w), np.float32)
        for start in range(0, ih, 192):
            strip = slice(start, start+192)
            linear = _linear(yuv[:, strip], bits, p, lut)
            lum = np.einsum("i,ijk->jk", weights.astype(np.float32), linear)
            low = min(low, float(lum.min()))
            high = max(high, float(lum.max()))
            total += float(lum.sum(dtype=np.float64))
            partial[:, strip] = _resize_axis(linear, w)
        small = _resize_axis(partial.swapaxes(1, 2), h).swapaxes(1, 2)
        frames.append(_pack(np.einsum("ij,jkl->ikl", matrix, small) / white))
    return frames, {
        "source": {**p, "width": iw, "height": ih, "pix_fmt": fmt, "bits": bits,
                   "sample_aspect_ratio": sar, "white_nits": white},
        "fallback": fallback if assumed else None, "assumed_tags": assumed,
        "destination": dict(zip(_TAGS, ("tv", "bt709", "bt709", "bt709")),
                            width=_W, height=_H, pix_fmt="yuv420p", chroma_location="center",
                            sample_aspect_ratio="1:1", active_width=w, active_height=h),
        "luminance_nits": {"min": low, "max": high, "mean": total/(n*iw*ih)},
        "diffuse_white_nits": _WHITE, "sdr_gain": _WHITE/white, "shoulder_start": .75,
        "frames": n,
    }
