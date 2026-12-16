# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Ehlers' Hilbert-transform cycle measurement as TA-Lib computes it (HT_DCPERIOD, HT_DCPHASE, HT_PHASOR, HT_SINE,
HT_TRENDLINE, HT_TRENDMODE, MAMA), own implementation, step by step in double precision.

The published algorithm is evaluated bar by bar in TA-Lib's order of operations, so results agree to the last bit
(strategies read crossings of these lines, and a flat or tiny-priced stretch leaves values that are rounding noise):
a 4-3-2-1 weighted price kept as a running sum, the Hilbert FIR (0.0962, 0.5769) kept in separate three-slot
buffers for even and odd bars (bar parity counted from the first value), the in-phase line delayed three bars, the
period smoothed and clamped to 6..50, the phase from a discrete Fourier sum of the smoothed price over the rounded
smoothed period (a 50-slot ring). TA-Lib starts DCPERIOD / PHASOR / MAMA after 9 smoothing bars and publishes from bar
32, the phase-based ones after 34 and from bar 63. A gap (NaN) inside the data runs through the arithmetic as in C;
an undefined period count is taken as the x86 conversion result (INT_MIN), which skips the sums.
"""
from __future__ import annotations

import math

import numpy as np

_A, _B = 0.0962, 0.5769
_RING = 50
_INT_MIN = -2147483648


def _trunc(v: float) -> int:
    """C's (int) of a double on x86: NaN and out-of-range give INT_MIN"""
    if v != v or v >= 2147483648.0 or v <= -2147483649.0:
        return _INT_MIN
    return int(v)


def run(x: np.ndarray, kind: str, fast: float = 0.5, slow: float = 0.05):
    """kind: dcperiod, dcphase, phasor, sine, trendline, trendmode, mama -> tuple of output arrays"""
    xs = [float(v) for v in x]
    n = len(xs)
    phase_based = kind in ("dcphase", "sine", "trendline", "trendmode")
    lookback = 63 if phase_based else 32
    n_out = 2 if kind in ("phasor", "sine", "mama") else 1
    outs = [np.full(n, np.nan) for _ in range(n_out)]
    if n <= lookback:
        return tuple(outs)

    atan1 = math.atan(1)
    if phase_based:
        rad2deg = 45.0 / atan1
        deg2rad = 1.0 / rad2deg
        deg2rad_by360 = atan1 * 8.0
    else:
        rad2deg = 180.0 / (4.0 * atan1)
        deg2rad = deg2rad_by360 = 0.0

    # the weighted price: running sums over the last four values
    trailing = 0
    today = 0
    v = xs[today]; today += 1
    wsub = v
    wsum = v
    v = xs[today]; today += 1
    wsub += v
    wsum += v * 2.0
    v = xs[today]; today += 1
    wsub += v
    wsum += v * 3.0
    trail_val = 0.0
    smoothed = 0.0
    for _ in range(34 if phase_based else 9):
        v = xs[today]; today += 1
        wsub += v
        wsub -= trail_val
        wsum += v * 4.0
        trail_val = xs[trailing]; trailing += 1
        smoothed = wsum * 0.1
        wsum -= wsub

    # Hilbert FIR state per line (detrender, Q1, jI, jQ) and per parity (0 even, 1 odd)
    buf = [[[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]] for _ in range(4)]
    prev = [[0.0, 0.0] for _ in range(4)]
    prev_in = [[0.0, 0.0] for _ in range(4)]
    hidx = 0
    period = 0.0
    prev_i2 = prev_q2 = 0.0
    re = im = 0.0
    i1_odd3 = i1_even3 = 0.0
    i1_odd2 = i1_even2 = 0.0
    smooth_period = 0.0
    ring = [0.0] * _RING
    ring_idx = 0
    dc_phase = prev_dc_phase = 0.0
    sine = lead_sine = prev_sine = prev_lead = 0.0
    it1 = it2 = it3 = 0.0
    days_in_trend = 0
    mama = fama = 0.0
    prev_phase = 0.0
    out_idx = 0

    while today < n:
        adj = (0.075 * period) + 0.54
        today_value = xs[today]
        wsub += today_value
        wsub -= trail_val
        wsum += today_value * 4.0
        trail_val = xs[trailing]; trailing += 1
        smoothed = wsum * 0.1
        wsum -= wsub
        if phase_based:
            ring[ring_idx] = smoothed

        par = 0 if today % 2 == 0 else 1
        i1_lagged = i1_even3 if par == 0 else i1_odd3
        lines = [0.0, 0.0, 0.0, 0.0]
        for k, src in ((0, None), (1, None), (2, None), (3, None)):
            if k == 0:
                inp = smoothed
            elif k == 1:
                inp = lines[0]
            elif k == 2:
                inp = i1_lagged
            else:
                inp = lines[1]
            t = _A * inp
            val = -buf[k][par][hidx]
            buf[k][par][hidx] = t
            val += t
            val -= prev[k][par]
            prev[k][par] = _B * prev_in[k][par]
            val += prev[k][par]
            prev_in[k][par] = inp
            val *= adj
            lines[k] = val
            if k == 1 and kind == "phasor" and today >= lookback:
                outs[0][today] = i1_lagged
                outs[1][today] = val
        detrender, q1, ji, jq = lines
        if par == 0:
            hidx += 1
            if hidx == 3:
                hidx = 0
        q2 = (0.2 * (q1 + ji)) + (0.8 * prev_q2)
        i2 = (0.2 * (i1_lagged - jq)) + (0.8 * prev_i2)
        if par == 0:
            i1_odd3 = i1_odd2
            i1_odd2 = detrender
        else:
            i1_even3 = i1_even2
            i1_even2 = detrender

        if kind == "mama":
            ph = (math.atan(q1 / i1_lagged) * rad2deg) if i1_lagged != 0.0 else 0.0
            t = prev_phase - ph
            prev_phase = ph
            if t < 1.0:
                t = 1.0
            if t > 1.0:
                t = fast / t
                if t < slow:
                    t = slow
            else:
                t = fast
            mama = (t * today_value) + ((1 - t) * mama)
            t *= 0.5
            fama = (t * mama) + ((1 - t) * fama)
            if today >= lookback:
                outs[0][today] = mama
                outs[1][today] = fama

        re = (0.2 * ((i2 * prev_i2) + (q2 * prev_q2))) + (0.8 * re)
        im = (0.2 * ((i2 * prev_q2) - (q2 * prev_i2))) + (0.8 * im)
        prev_q2 = q2
        prev_i2 = i2
        t = period
        if im != 0.0 and re != 0.0:
            period = 360.0 / (math.atan(im / re) * rad2deg) if math.atan(im / re) != 0.0 else math.copysign(
                math.inf, im / re)
        t2 = 1.5 * t
        if period > t2:
            period = t2
        t2 = 0.67 * t
        if period < t2:
            period = t2
        if period < 6:
            period = 6.0
        elif period > 50:
            period = 50.0
        period = (0.2 * period) + (0.8 * t)

        if kind in ("phasor", "mama"):
            today += 1
            continue
        smooth_period = (0.33 * period) + (0.67 * smooth_period)
        if kind == "dcperiod":
            if today >= lookback:
                outs[0][today] = smooth_period
            today += 1
            continue

        if kind != "trendline":
            prev_dc_phase = dc_phase
            dc_int = _trunc(smooth_period + 0.5)
            real_part = imag_part = 0.0
            idx = ring_idx
            for i in range(dc_int if dc_int > 0 else 0):
                t = (float(i) * deg2rad_by360) / float(dc_int)
                t2 = ring[idx]
                real_part += math.sin(t) * t2
                imag_part += math.cos(t) * t2
                idx = _RING - 1 if idx == 0 else idx - 1
            t = abs(imag_part)
            if t > 0.0:
                dc_phase = math.atan(real_part / imag_part) * rad2deg
            elif t <= 0.01:
                if real_part < 0.0:
                    dc_phase -= 90.0
                elif real_part > 0.0:
                    dc_phase += 90.0
            dc_phase += 90.0
            dc_phase += 360.0 / smooth_period if smooth_period != 0.0 else math.inf
            if imag_part < 0.0:
                dc_phase += 180.0
            if dc_phase > 315.0:
                dc_phase -= 360.0
            if kind == "dcphase":
                if today >= lookback:
                    outs[0][today] = dc_phase
            elif kind == "sine":
                if today >= lookback:
                    outs[0][today] = math.sin(dc_phase * deg2rad)
                    outs[1][today] = math.sin((dc_phase + 45) * deg2rad)
            else:
                prev_sine = sine
                prev_lead = lead_sine
                sine = math.sin(dc_phase * deg2rad)
                lead_sine = math.sin((dc_phase + 45) * deg2rad)

        if kind in ("trendline", "trendmode"):
            dc_int = _trunc(smooth_period + 0.5)
            idx = today
            t = 0.0
            for _ in range(dc_int if dc_int > 0 else 0):
                t += xs[idx] if idx >= 0 else math.nan
                idx -= 1
            if dc_int > 0:
                t = t / float(dc_int)
            trendline = (4.0 * t + 3.0 * it1 + 2.0 * it2 + it3) / 10.0
            it3 = it2
            it2 = it1
            it1 = t
            if kind == "trendline":
                if today >= lookback:
                    outs[0][today] = trendline
            else:
                trend = 1
                if ((sine > lead_sine) and (prev_sine <= prev_lead)) or \
                        ((sine < lead_sine) and (prev_sine >= prev_lead)):
                    days_in_trend = 0
                    trend = 0
                days_in_trend += 1
                if days_in_trend < (0.5 * smooth_period):
                    trend = 0
                t = dc_phase - prev_dc_phase
                if smooth_period != 0.0 and \
                        (t > (0.67 * 360.0 / smooth_period)) and (t < (1.5 * 360.0 / smooth_period)):
                    trend = 0
                t = ring[ring_idx]
                if trendline != 0.0 and abs((t - trendline) / trendline) >= 0.015:
                    trend = 1
                if today >= lookback:
                    outs[0][today] = trend
        if phase_based:
            ring_idx = 0 if ring_idx == _RING - 1 else ring_idx + 1
        today += 1
    return tuple(outs)
