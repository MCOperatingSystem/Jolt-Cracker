# SPDX-License-Identifier: GPL-3.0-or-later
"""Minecraft's HUD jolts, worked backwards to the game's tick counter.

Every frame the HUD seeds a java.util.Random with ``tickCount * 312871`` (the
HUD's own tick counter, which counts up 20 times a second for as long as the
game is open). With the hunger bar's saturation at 0, every ``3 * food + 1``
ticks each of the 10 food icons is nudged by ``nextInt(3) - 1`` pixels. With
4 health or less, each heart is nudged by ``nextInt(2)`` every tick, and those
calls come first. So a jolted bar spells out the tick it was drawn on: read
the nudges, find the ticks whose random numbers give them, and two jolts from
one unbroken recording must be exactly as many ticks apart as the video says.
"""
import numpy as np

MULT = np.uint64(0x5DEECE66D)
ADD = np.uint64(0xB)
MASK48 = np.uint64((1 << 48) - 1)
SEED_FACTOR = 312871
TICKS_PER_SECOND = 20
# tick counters searched: 2**24 ticks is 9.7 days of the game being open
SEARCH_TICKS = 1 << 24
CHUNK = 1 << 21


def _seeds(ticks):
    """java.util.Random(seed).seed for seed = (long)(int)(tick * 312871)."""
    s = (ticks.astype(np.int64) * SEED_FACTOR).astype(np.int32).astype(np.int64)
    return (s.astype(np.uint64) ^ MULT) & MASK48


def _next31(state):
    state = (state * MULT + ADD) & MASK48
    return state, (state >> np.uint64(17)).astype(np.int64)


def draws(ticks, calls):
    """Random numbers drawn on each tick.

    ``calls`` lists the bound of every nextInt() call in order; returns an
    array (len(ticks), len(calls)) of the results.
    """
    state = _seeds(np.asarray(ticks, dtype=np.int64))
    out = np.empty((len(state), len(calls)), dtype=np.int64)
    for k, bound in enumerate(calls):
        state, r = _next31(state)
        if bound & (bound - 1) == 0:          # power of two: top bits
            out[:, k] = (bound * r) >> 31
        else:                                  # (re-roll needs r > 2^31 - bound: never mind)
            out[:, k] = r % bound
    return out


def food_calls(hearts_before):
    return [2] * hearts_before + [3] * 10


class Index:
    """Every tick's jolt pattern, sorted, so a pattern is looked up at once."""

    def __init__(self, calls, limit=SEARCH_TICKS, progress=None):
        self.calls = list(calls)
        self.limit = limit
        weights = []
        w = 1
        for b in reversed(self.calls):
            weights.append(w)
            w *= b
        self.weights = np.array(list(reversed(weights)), dtype=np.int64)
        keys = np.empty(limit, dtype=np.uint32)
        for start in range(0, limit, CHUNK):
            t = np.arange(start, min(limit, start + CHUNK), dtype=np.int64)
            keys[start:start + len(t)] = draws(t, self.calls) @ self.weights
            if progress:
                progress(min(limit, start + CHUNK) / limit)
        self.order = np.argsort(keys, kind="stable").astype(np.uint32)
        self.sorted_keys = keys[self.order]

    def lookup(self, values):
        """Ticks whose draws equal ``values`` (None = unknown, any value)."""
        unknown = [k for k, v in enumerate(values) if v is None]
        combos = 1
        for k in unknown:
            combos *= self.calls[k]
        if combos > 81:
            return np.empty(0, dtype=np.int64)
        base = sum(int(v) * int(self.weights[k]) for k, v in enumerate(values) if v is not None)
        keys = [base]
        for k in unknown:
            keys = [key + d * int(self.weights[k]) for key in keys for d in range(self.calls[k])]
        keys = np.array(keys, dtype=np.uint32)
        lo = np.searchsorted(self.sorted_keys, keys, "left")
        hi = np.searchsorted(self.sorted_keys, keys, "right")
        found = [self.order[a:b] for a, b in zip(lo, hi) if b > a]
        if not found:
            return np.empty(0, dtype=np.int64)
        return np.sort(np.concatenate(found).astype(np.int64))


def matches(tick, calls, values):
    """How many known values the tick's draws get right, and how many are known."""
    d = draws(np.array([tick]), calls)[0]
    known = [(k, v) for k, v in enumerate(values) if v is not None]
    return sum(int(d[k]) == v for k, v in known), len(known)
