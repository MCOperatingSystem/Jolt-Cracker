# SPDX-License-Identifier: GPL-3.0-or-later
"""Finding the cuts in a Minecraft video.

1. Read every frame: how far each hunger/heart icon jolted, and how much the
   picture changed since the last frame.
2. Turn jolted frames into ticks (jolt.py) and follow them along the video:
   in an unbroken recording each jolt is exactly as many ticks after the last
   one as the video's clock says (20 a second; a little fewer while the game
   stood still). A jolt that doesn't fit means footage was cut out or swapped.
3. A cut is placed on the frame between the two jolts where the picture
   jumps the most. Hard picture jumps that no jolt covers count too.
"""
from dataclasses import dataclass, field

import numpy as np

from . import hud, jolt

TPS = jolt.TICKS_PER_SECOND


@dataclass
class Event:
    frame: int
    time: float
    calls: tuple
    values: list
    tick: int = -1
    cands: object = None


@dataclass
class Cut:
    frame: int
    time: float
    kind: str                 # "jolt": the ticks jumped; "picture": hard picture change
    missing: float = None     # seconds of game cut out, when the jolts tell


@dataclass
class Result:
    fps: float
    frames: int
    cuts: list
    layout: object = None
    events: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    covered: float = 0.0      # share of the video checked by jolts


class _Indexes:
    def __init__(self, progress=None):
        self.cache = {}
        self.progress = progress

    def get(self, calls):
        if calls not in self.cache:
            self.cache[calls] = jolt.Index(calls, progress=self.progress)
        return self.cache[calls]


def read_video(path, progress=None, layout=None):
    """Per-frame readings: (food shifts, heart shifts, picture change)."""
    w, h, fps, n, dur = hud.probe(path)
    w, h = hud.reading_size(w, h)
    if layout is None:
        layout = hud.locate(hud.sample_frames(path))
    food, hearts, diffs = [], [], []
    fr = hud.BarReader("food")
    hr = hud.BarReader("heart")
    prev_small = None
    pending = []

    def handle(fb, hb, small):
        nonlocal prev_small
        food.append(fr.read(fb) if fb is not None else None)
        hearts.append(hr.read(hb) if hb is not None else None)
        diffs.append(float(np.mean(np.abs(small - prev_small))) if prev_small is not None else 0.0)
        prev_small = small

    primed = False
    for k, g in enumerate(hud.gray_frames(path, w, h, fps=fps)):
        small = hud.shrink(g, 160, 90)
        fb = hud.cut_band(g, layout, hud.FOOD_BAND) if layout else None
        hb = hud.cut_band(g, layout, hud.HEART_BAND) if layout else None
        if not primed:
            # each icon's still look is learnt from the first frames first
            pending.append((fb, hb, small))
            if len(pending) == 40:
                _prime(fr, hr, pending)
                for item in pending:
                    handle(*item)
                primed, pending = True, []
            continue
        handle(fb, hb, small)
        if progress and n and k % 30 == 0:
            progress(min(k / n, 1.0))
    if not primed:
        _prime(fr, hr, pending)
        for item in pending:
            handle(*item)
    return layout, fps, food, hearts, np.array(diffs)


def _prime(fr, hr, items):
    fb = [i[0] for i in items if i[0] is not None]
    hb = [i[1] for i in items if i[1] is not None]
    if fb:
        fr.prime(fb)
    if hb:
        hr.prime(hb)


def _baselines(readings, kind):
    """Each icon's resting place, in the reader's terms. The reader learns the
    icons from the first frames, which may already be jolted, so it can be off
    by a pixel: food jolts as often up as down (its median rests), hearts only
    jolt down (their lowest common value rests)."""
    out = []
    for i in range(10):
        vals = np.array([r[i] for r in readings if r is not None and r[i] is not None])
        if not len(vals):
            out.append(0)
        elif kind == "food":
            out.append(int(np.median(vals)))
        else:
            common = [v for v in np.unique(vals) if (vals == v).mean() >= 0.15]
            out.append(int(min(common)) if common else 0)
    return out


def _rebase(readings, base):
    return [None if r is None else [None if v is None else v - b for v, b in zip(r, base)]
            for r in readings]


def _drop_blind(readings, fps, share):
    """Forget icons that don't see their jolts. In jolted frames a food icon
    rests only a third of the time, a heart half the time; an icon that reads
    'rest' nearly always there (dark icon on dark ground, blurry video) is
    blind for that stretch and its zeros mean nothing."""
    win = max(int(fps * 10), 30)
    out = list(readings)
    for start in range(0, len(readings), win):
        part = [r for r in readings[start:start + win] if r is not None]
        jolted = [r for r in part if sum(v not in (0, None) for v in r) >= 3]
        if len(jolted) < 8:
            continue
        blind = []
        for i in range(10):
            vals = [r[i] for r in jolted if r[i] is not None]
            if len(vals) >= 5 and np.mean([v == 0 for v in vals]) > share:
                blind.append(i)
        if blind:
            for k in range(start, min(start + win, len(readings))):
                r = out[k]
                if r is not None:
                    out[k] = [None if i in blind else v for i, v in enumerate(r)]
    return out


def make_events(food, hearts, fps):
    """Jolted frames, one event per tick (frames showing the same tick merge)."""
    food = _drop_blind(_rebase(food, _baselines(food, "food")), fps, 0.7)
    hearts = _drop_blind(_rebase(hearts, _baselines(hearts, "heart")), fps, 0.85)
    events = []
    last = None
    for k, (f, hs) in enumerate(zip(food, hearts)):
        fj = f is not None and any(v not in (0, None) for v in f)
        hj = hs is not None and any(v not in (0, None) for v in hs)
        if not (fj or hj):
            last = None
            continue
        calls, values = [], []
        if hj:
            # hearts draw first, the last container first; a jolt only moves a heart down
            hv = [None if v not in (0, 1) else v for v in reversed(hs)]
            calls += [2] * 10
            values += hv
        if fj:
            calls += [3] * 10
            values += [None if v not in (-1, 0, 1) else v + 1 for v in f]
        key = (tuple(calls), tuple(values))
        if last is not None and last[0] == key and last[1] == k - 1:
            last = (key, k)
            continue
        last = (key, k)
        if sum(v is not None for v in values) < 8:
            continue
        events.append(Event(k, k / fps, tuple(calls), values))
    return events


def frozen_seconds(diffs, fps, a, b):
    """Time between frames a and b during which the picture stood still for
    longer than a moment (pause menu, the game hanging, standing still)."""
    still = diffs[a + 1:b + 1] < 0.4
    total, run = 0, 0
    for s in still:
        if s:
            run += 1
        else:
            if run / fps > 0.15:
                total += run
            run = 0
    if run / fps > 0.15:
        total += run
    return total / fps


def tick_window(ev_a, ev_b, diffs, fps):
    dt = ev_b.time - ev_a.time
    active = max(0.0, dt - frozen_seconds(diffs, fps, ev_a.frame, ev_b.frame))
    slack = 2 + 2 * TPS / fps + 0.01 * TPS * dt
    return int(np.floor(TPS * active - slack)), int(np.ceil(TPS * dt + slack))


def _fits(tick, ev):
    ok, known = jolt.matches(tick, list(ev.calls), ev.values)
    return ok == known


def _follow(seg_last, ev, diffs, fps, idx):
    """Tick of ``ev`` if it carries on from ``seg_last``, else None."""
    lo, hi = tick_window(seg_last, ev, diffs, fps)
    lo, hi = seg_last.tick + max(lo, 1), seg_last.tick + hi
    if hi - lo < 300000:
        ticks = np.arange(max(lo, 0), max(hi + 1, 0), dtype=np.int64)
        if not len(ticks):
            return None
        d = jolt.draws(ticks, list(ev.calls))
        ok = np.ones(len(ticks), bool)
        for k, v in enumerate(ev.values):
            if v is not None:
                ok &= d[:, k] == v
        hit = ticks[ok]
    else:
        c = idx.get(ev.calls).lookup(ev.values)
        hit = c[(c >= lo) & (c <= hi)]
    return int(hit[0]) if len(hit) == 1 else None


def _bits(ev):
    return sum(np.log2(b) for b, v in zip(ev.calls, ev.values) if v is not None)


def _chance_bits(chain, evs, diffs, fps):
    """log2 of how many chains this good would turn up by chance among all the
    ticks searched. Must be well below 0 to trust a chain."""
    total = np.log2(jolt.SEARCH_TICKS)
    for k, _ in chain:
        total -= _bits(evs[k])
    for (a, _), (b, _) in zip(chain, chain[1:]):
        lo, hi = tick_window(evs[a], evs[b], diffs, fps)
        total += np.log2(max(hi - max(lo, 1) + 1, 1))
    return total


TRUST = -10   # a chain is trusted if chance would give one 1 time in 1000


def _anchor(evs, diffs, fps, idx):
    """A new run of ticks from pending events: the earliest chain of them that
    fits so well it can't be chance. Returns the chained events or None."""
    evs = evs[-ANCHOR_SPAN:]
    for e in evs:
        if e.cands is None:
            e.cands = idx.get(e.calls).lookup(e.values) if _bits(e) >= 8 else np.empty(0, np.int64)
    n = len(evs)
    for i in range(n):
        for j in range(i + 1, min(n, i + 5)):
            lo, hi = tick_window(evs[i], evs[j], diffs, fps)
            lo = max(lo, 1)
            # pairs that chance alone would make by the dozen aren't worth following
            if _bits(evs[i]) + _bits(evs[j]) - np.log2(hi - lo + 1) < np.log2(jolt.SEARCH_TICKS) - 6:
                continue
            ci, cj = evs[i].cands, evs[j].cands
            if not len(ci) or not len(cj):
                continue
            a = np.searchsorted(ci, cj - hi, "left")
            b = np.searchsorted(ci, cj - lo, "right")
            for k in np.nonzero(b > a)[0]:
                for ti in ci[a[k]:b[k]]:
                    chain = [(i, int(ti)), (j, int(cj[k]))]
                    last = j
                    for m in range(j + 1, n):
                        evs[last].tick = chain[-1][1]
                        t = _follow(evs[last], evs[m], diffs, fps, idx)
                        if t is not None:
                            chain.append((m, t))
                            last = m
                    if _chance_bits(chain, evs, diffs, fps) <= TRUST:
                        out = []
                        for m, t in chain:
                            evs[m].tick = t
                            out.append(evs[m])
                        return out
    return None


ANCHOR_SPAN = 16


def track(events, diffs, fps, idx):
    """Runs of jolts that follow on from each other (one per unbroken stretch)."""
    segments = []
    cur = None
    pending = []
    for ev in events:
        if cur is not None:
            t = _follow(cur[-1], ev, diffs, fps, idx)
            if t is not None:
                ev.tick = t
                cur.append(ev)
                pending = []        # misread jolts in between
                continue
        pending.append(ev)
        if len(pending) >= 2:
            chain = _anchor(pending, diffs, fps, idx)
            if chain:
                pending = [e for e in pending if e.frame > chain[-1].frame]
                first = chain[0]
                lo, hi = tick_window(cur[-1], first, diffs, fps) if cur else (0, -1)
                if cur and lo <= first.tick - cur[-1].tick <= hi:
                    cur.extend(chain)          # the same stretch after all
                else:
                    cur = list(chain)
                    segments.append(cur)
    return segments


def picture_scores(diffs):
    """How much each frame's change stands out from the frames around it."""
    moving = diffs >= 0.4
    scores = np.zeros_like(diffs)
    idx = np.nonzero(moving)[0]
    vals = diffs[idx]
    for n, k in enumerate(idx):
        around = np.concatenate([vals[max(0, n - 8):n], vals[n + 1:n + 9]])
        base = np.median(around) if len(around) else 1.0
        scores[k] = diffs[k] / max(base, 1.0)
    return scores


def analyze(path, progress=None):
    def stage(a, b):
        return (lambda f: progress(a + (b - a) * f)) if progress else None

    layout, fps, food, hearts, diffs = read_video(path, stage(0.0, 0.8))
    n = len(diffs)
    events = make_events(food, hearts, fps) if layout else []
    idx = _Indexes(stage(0.8, 0.95))
    segments = track(events, diffs, fps, idx) if events else []
    scores = picture_scores(diffs)
    cuts = []
    covered = np.zeros(n, bool)
    for seg in segments:
        for a, b in zip(seg, seg[1:]):
            covered[a.frame + 1:b.frame + 1] = True
    # jolt cuts: between the end of one run and the start of the next
    for prev, nxt in zip(segments, segments[1:]):
        a, b = prev[-1], nxt[0]
        lo, hi = a.frame + 1, b.frame
        k = lo + int(np.argmax(scores[lo:hi + 1])) if hi >= lo else b.frame
        missing = (b.tick - a.tick) / TPS - (b.time - a.time)
        cuts.append(Cut(k, k / fps, "jolt", missing))
    # hard picture changes outside the stretches the jolts vouch for
    for k in np.nonzero((scores >= 5) & (diffs >= 18))[0]:
        if covered[k] or any(abs(c.frame - k) < fps for c in cuts):
            continue
        cuts.append(Cut(int(k), k / fps, "picture"))
    cuts.sort(key=lambda c: c.frame)
    if progress:
        progress(1.0)
    return Result(fps, n, cuts, layout, events, segments, float(covered.mean()) if n else 0.0)
