# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure a secondary screen using four already accepted pairs. No edit map inputs."""
import numpy as np

W, H = 256, 144
SIZE = W*H*3//2
NAMES = ('raw', 'dc', 'absolute', 'ac', 'pixels', 'combined')


def flanks(fixed, times, candidate):
    """Use the two closest accepted neighbors on each side, never other proposals."""
    i, j = candidate
    left, right = times
    offset = right[j]-left[i]
    prior, following = [], []
    for u, v in fixed:
        x, y = u-i, v-j
        if x*y <= 0:
            return []
        if min(abs(x),abs(y)) <= 12:
            # An intervening offset or clock change is a reason to abstain.
            if x != y or abs(right[v]-left[u]-offset) > 2:
                return []
            (prior if x < 0 else following).append((u, v))
    if len(prior)<2 or len(following)<2:
        return []
    return sorted(prior)[-2:]+sorted(following)[:2]


def residual(pair, point):
    left, right = (np.frombuffer(raw, dtype=np.uint8, count=SIZE, offset=idx*SIZE)
                   for raw,idx in zip(pair,point,strict=True))
    return left.astype(np.int16)-right


def transform(data):
    """Unnormalized Walsh-Hadamard coefficients of each square residual block."""
    result = data.copy()
    n = result.shape[-1]
    step = 1
    while step < n:
        groups = result.reshape(-1,2,step)
        a, b = groups[:,0].copy(), groups[:,1].copy()
        groups[:,0], groups[:,1] = a+b, a-b
        step *= 2
    return result


def excess(values):
    # Upper middle of four values, resisting a single large historic error.
    return values[0]-np.partition(values[1:],2,axis=0)[2]


def peaks(errors):
    """Peak values per plane. Units are sums or counts normalized to 64 samples."""
    assert errors.shape == (5,SIZE) and errors.dtype == np.int16
    result = []
    for start,scale in [(0,1),(W*H,2),(W*H*5//4,2)]:
        w,h,side = W//scale,H//scale,8//scale
        plane = errors[:,start:start+w*h].reshape(5,h,w)
        patches = np.lib.stride_tricks.sliding_window_view(plane,(side,side),axis=(1,2))
        windows = patches[:,::side//2,::side//2].reshape(5,-1,side*side)
        # At most 64 * 255 per block, so signed 16-bit arithmetic is exact.
        absolute = np.abs(windows)
        amplitude = absolute.sum(axis=2,dtype=np.int16)
        power = np.abs(transform(windows))
        bias = power[:,:,0]
        ac = power[:,:,1:]
        growth = excess(absolute)
        result.append([int(k)*scale**2 for k in (
            bias[0].max(),amplitude[0].max(),
            excess(bias).max(initial=0),excess(amplitude).max(initial=0),
            excess(ac).max(initial=0),
            (growth>=2).sum(axis=1).max(),(growth>=3).sum(axis=1).max())])
    return result


def votes(scores):
    if not scores:
        return {name:False for name in NAMES}
    bias, amplitude, dc, absolute, ac, count, _ = map(max,zip(*scores,strict=True))
    keep = {'raw': bias <= 128 and amplitude <= 128, 'dc': dc <= 128,
            'absolute': absolute <= 128, 'ac': ac <= 128, 'pixels': count < 48}
    keep['combined'] = all(keep[k] for k in ('dc','absolute','ac','pixels'))
    return keep


def examine(pair, fixed, times, point):
    anchors = flanks(fixed,times,point)
    if not anchors:
        return [],[]
    fields = np.stack([residual(pair,p) for p in [point,*anchors]])
    return anchors,peaks(fields)


def check():
    fixed = [(1,1),(2,2),(4,4),(5,5)]
    ticks = [0,33,67,100,133,167]
    assert flanks(fixed,[ticks,ticks],(3,3))==fixed
    assert not flanks(fixed[1:],[ticks,ticks],(3,3))
    assert not flanks(fixed,[ticks,[0,33,67,100,137,171]],(3,3))
    assert not flanks(fixed[:2]+[(4,5),(5,6)],[ticks,ticks+[200]],(3,3))
    assert not any(votes([]).values())
    for start,end in [(0,36864),(36864,46080),(46080,55296)]:
        v = np.zeros((5,SIZE),dtype=np.int16)
        v[0,start:end] = 3
        v[1,start:end] = -255
        k = (0,36864,46080).index(start)
        assert peaks(v)[k]==[192,192,192,192,0,64,64]
        v[0,start:end:2] = -3
        assert peaks(v)[k]==[0,192,0,192,192,64,64]
        v[2:]=v[0]
        assert peaks(v)[k]==[0,192,0,0,0,0,0]
        v[:] = 0
        v[0,end-1] = 255
        assert peaks(v)[k][3]==(255 if not k else 1020)
        assert peaks(v)==peaks(-v)
    print('Verified anchor selection, time breaks, all planes, sign cancellation and spatial history.')


if __name__=='__main__':
    check()
