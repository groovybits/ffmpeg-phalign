# SPDX-License-Identifier: LGPL-2.1-or-later
"""Known-answer tests. Run 'python3 -B benchmark/test_colour.py' from the repo."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

import colour


class Colour(unittest.TestCase):
    def test_reference_light(self):
        # ST 2084 signal values for 0, 100, 203, 1000 and 10000 cd/m².
        pq = np.array([0, .508078421517399, .580688881041611, .751827096247041, 1])
        np.testing.assert_allclose(colour._eotf(pq, "smpte2084"), [0, 100, 203, 1000, 10000])
        hlg = colour._eotf(np.array([0., .5, .75, 1]), "arib-std-b67")
        np.testing.assert_allclose(hlg[:2], [0, 1/12])
        np.testing.assert_allclose(1000 * hlg[2:]**1.2, [203, 1000], atol=.2)
        self.assertAlmostEqual(colour._eotf(.5, "bt709"), 18.946457, places=5)

    def test_primaries(self):
        # 8-bit full-range red, green and blue in both common SDR matrices.
        for matrix, triples in [
            ("bt709", [[54, 99, 255], [182, 30, 12], [18, 255, 116]]),
            ("smpte170m", [[76, 85, 255], [150, 44, 21], [29, 255, 107]]),
        ]:
            profile = dict(color_range="pc", color_space=matrix, color_transfer="bt709")
            lut = colour._eotf(np.linspace(0, 1, 65536), "bt709")
            rgb = colour._linear(np.array(triples).T[:, None, :], 8, profile, lut)
            np.testing.assert_allclose(rgb[:, 0]/100, np.eye(3), atol=.02)
        # Each linear RGB primary transform should preserve D65 white.
        for matrix in colour._RGB.values():
            np.testing.assert_allclose(np.asarray(matrix).sum(axis=1), 1, atol=1e-6)
        saturated = np.asarray(colour._RGB["bt2020"])[:, None, :]
        mapped = colour._tone(saturated)
        self.assertTrue(np.all((mapped >= 0) & (mapped <= 1)))
        np.testing.assert_array_equal(mapped.argmax(axis=0), [[0, 1, 2]])
        np.testing.assert_allclose(np.array([.2126, .7152, .0722]) @ mapped[:, 0]**2.4,
                                   [.2627, .6780, .0593], atol=.0001)

    def test_area_and_expansion(self):
        signal = np.array([0., 1., 0.], np.float32)
        np.testing.assert_allclose(colour._resize_axis(signal, 2), [1/3, 1/3])
        np.testing.assert_allclose(colour._resize_axis(signal[:2], 4), [0., .25, .75, 1.])
        np.testing.assert_allclose(colour._resize_axis(signal, 1), [1/3])
        np.testing.assert_allclose(colour._resize_axis(signal, 3), signal)

    def test_metadata_policy(self):
        stream = {"pix_fmt": "yuv420p10le"}
        with self.assertRaises(ValueError):
            colour._profile(stream, None)
        for f in ("bt709", "smpte170m", "bt470bg"):
            p, missing = colour._profile(stream, f)
            self.assertEqual(p["color_space"], f)
            self.assertEqual(len(missing), 4)
        with self.assertRaises(ValueError):
            colour._profile({**stream, "color_transfer": "smpte2084"}, "bt709")
        with self.assertRaises(ValueError):
            colour._profile({**stream, "color_range": "pc"}, "bt709")
        with self.assertRaises(ValueError):
            colour._profile({**stream, "color_transfer": "unknown"}, "guess")

    def _fixture(self, path, bits, rng, transfer, levels, w=32, h=32, stripes=False):
        fmt = "yuv420p10le" if bits == 10 else "yuv420p"
        a, b = (16 << (bits-8), 235 << (bits-8)) if rng == "tv" else (0, (1 << bits)-1)
        frames = np.full((len(levels), w*h*3//2), 1 << (bits-1), "<u2" if bits == 10 else "u1")
        frames[:, :w*h] = np.rint(a + (b-a)*np.array(levels))[:, None]
        if stripes:
            frames[:, :w*h:2] = b
        hdr = transfer in ("smpte2084", "arib-std-b67")
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1",
            "-f", "rawvideo", "-video_size", f"{w}x{h}", "-pixel_format", fmt,
            "-i", "pipe:0", "-vf", f"setparams=range={rng}:color_trc={transfer}:"
            f"color_primaries={'bt2020' if hdr else 'bt709'}:colorspace={'bt2020nc' if hdr else 'bt709'}",
            "-c:v", "ffv1", "-threads", "1", "-color_range", rng,
            "-colorspace", "bt2020nc" if hdr else "bt709", "-color_trc", transfer,
            "-color_primaries", "bt2020" if hdr else "bt709", "-y", path,
        ], input=frames.tobytes(), check=True, timeout=15)

    def test_resize_in_display_light(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"stripes.mkv"
            self._fixture(path, 8, "tv", "bt709", [0], 512, 288, stripes=True)
            frames, meta = colour.normalize(path, 1)
            self.assertAlmostEqual(meta["luminance_nits"]["mean"], 50, places=3)
            # Alternating black/white columns shrink to half light (code 180).
            self.assertEqual(set(frames[0][:256*144]), {180})

    def test_decode_ranges_tone_and_padding(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"known.mkv"
            for bits in (8, 10):
                for rng in ("tv", "pc"):
                    for trc, levels in [
                        ("bt709", [0, .5, 1]),
                        ("smpte2084", [0, .508078, .580689, .751827, 1]),
                        ("arib-std-b67", [0, .5, .75, 1]),
                    ]:
                        with self.subTest(bits=bits, rng=rng, trc=trc):
                            self._fixture(path, bits, rng, trc, levels)
                            frames, meta = colour.normalize(path, len(levels))
                            self.assertNotIn(temp, json.dumps(meta, allow_nan=False))
                            self.assertEqual(meta["assumed_tags"], [])
                            self.assertEqual(meta["source"]["color_range"], rng)
                            self.assertEqual(meta["destination"]["active_width"], 144)
                            self.assertEqual(meta["destination"]["active_height"], 144)
                            codes = [frame[128] for frame in frames]
                            self.assertTrue(all(x < y for x, y in zip(codes, codes[1:])))
                            self.assertEqual(codes[0], 16)
                            self.assertAlmostEqual(codes[2], 223, delta=1)
                            if trc == "bt709":
                                self.assertAlmostEqual(codes[1], 126, delta=1)
                            for frame in frames:
                                self.assertEqual(len(frame), 256*144*3//2)
                                self.assertEqual(frame[:56], bytes([16])*56)
                                self.assertEqual(set(frame[256*144:]), {128})
                            peak = {"bt709": 100, "arib-std-b67": 1000, "smpte2084": 10000}[trc]
                            self.assertAlmostEqual(meta["luminance_nits"]["max"], peak, delta=.01)
            with self.assertRaises(ValueError):
                colour.normalize(path, 8)


if __name__ == "__main__":
    unittest.main()
