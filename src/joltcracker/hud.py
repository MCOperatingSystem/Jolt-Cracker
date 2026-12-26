# SPDX-License-Identifier: GPL-3.0-or-later
"""Finding Minecraft's HUD in a video and reading how far each icon jolted.

All sizes are in GUI pixels: the HUD is drawn at ``scale`` screen pixels per
GUI pixel (the game's GUI scale, times any resizing the video went through).
Layout (vanilla, every version since 1.8):
  hotbar   182 x 22, centred, its top ``hotbar_top``
  hearts   10 x 9x9 icons at x = centre - 91 + 8*j, y = hotbar_top - 17
  food     10 x 9x9 icons at x = centre + 91 - 9 - 8*i, y = hotbar_top - 17
Nothing of Minecraft's own art is used: each icon's look is learnt from the
video itself.
"""
import json
import os
import subprocess
from collections import deque
from dataclasses import dataclass

import numpy as np

FFMPEG, FFPROBE = "ffmpeg", "ffprobe"
SAMPLES = 100    # frames the HUD is looked for in
MAX_HEIGHT = None  # taller videos are read at this height (the phone app: less memory)

C = 3            # canonical pixels per GUI pixel the bars are resampled to
MAXSHIFT = 2     # GUI pixels searched up and down
CAP = 40.0 ** 2
BAND_H = 9 + 2 * (MAXSHIFT + 1)
TOP = MAXSHIFT + 1                    # icon's top row inside the band
FOOD_BAND = (8, 85)                   # band x0 (from centre) and width
HEART_BAND = (-93, 85)


@dataclass
class Layout:
    scale: float        # screen pixels per GUI pixel
    centre: float       # screen x of the hotbar's middle
    hotbar_top: float   # screen y of the hotbar's top
    score: float = 0.0

    def band(self, x0, width):
        """Screen rectangle (x, y, w, h) of a bar band."""
        p = self.scale
        y = self.hotbar_top - 17 * p - TOP * p
        return (self.centre + x0 * p, y, width * p, BAND_H * p)


def _box_means(ii, H, W, ys, xs, y0, x0, h, w):
    """Mean of a box (offsets y0, x0, size h, w) anchored at every (ys, xs)."""
    Y0 = np.clip(ys + y0, 0, H)[:, None]
    Y1 = np.clip(ys + y0 + h, 0, H)[:, None]
    X0 = np.clip(xs + x0, 0, W)[None, :]
    X1 = np.clip(xs + x0 + w, 0, W)[None, :]
    area = np.maximum((Y1 - Y0) * (X1 - X0), 1)
    return (ii[Y1, X1] - ii[Y0, X1] - ii[Y1, X0] + ii[Y0, X0]) / area


class VideoError(ValueError):
    """A problem with the file the player picked, in words for the window."""


def probe(path):
    """(width, height, fps, frame count, duration) of the video."""
    if os.path.isdir(path):
        raise VideoError("That's a folder. Drop one video file (like an .mp4) instead.")
    if not os.path.isfile(path):
        raise VideoError("That file isn't there any more. Was it moved or deleted?")
    try:
        r = subprocess.run(
            [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,avg_frame_rate,r_frame_rate,nb_frames:format=duration",
             "-of", "json", path], capture_output=True, text=True)
    except FileNotFoundError:
        raise VideoError("ffmpeg isn't installed, and Jolt Cracker needs it to read videos. "
                         "Install the ffmpeg package (MC OS Store or your system's software "
                         "app), then try again.") from None
    try:
        j = json.loads(r.stdout or "{}")
        st = j["streams"][0]
    except (ValueError, KeyError, IndexError):
        j, st = {}, None
    if r.returncode != 0 or st is None:
        raise VideoError("That file isn't a video Jolt Cracker can read. Drop a Minecraft "
                         "recording, like an .mp4 or .mkv.")
    try:
        num, den = (st.get("avg_frame_rate") or st["r_frame_rate"]).split("/")
        fps = float(num) / float(den) if float(den) else 30.0
        if not fps:
            num, den = st["r_frame_rate"].split("/")
            fps = float(num) / float(den)
        dur = float(j.get("format", {}).get("duration") or 0)
        n = int(st.get("nb_frames") or 0) or int(round(dur * fps))
        w, h = int(st["width"]), int(st["height"])
    except (KeyError, ValueError, ZeroDivisionError):
        raise VideoError("That video's file looks damaged, so it can't be read. Try "
                         "saving or exporting it again.") from None
    if n <= 1 or (dur and dur < 1):
        raise VideoError("That's a picture or a very short clip. Jolt Cracker needs a video "
                         "of a few seconds or more.")
    return w, h, fps, n, dur


def gray_frames(path, width, height, args=(), fps=None):
    """Every frame (after ffmpeg input ``args``) as a gray uint8 array. With
    ``fps``, frames come at that steady rate (frame k shows time k / fps)."""
    rate = ["-fps_mode", "cfr", "-r", f"{fps}"] if fps else []
    cmd = [FFMPEG, "-v", "error", "-nostdin", *args, "-i", path, "-map", "0:v:0", *rate,
           "-s", f"{width}x{height}", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=width * height * 4)
    size = width * height
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, np.uint8).reshape(height, width)
    finally:
        proc.stdout.close()
        proc.kill()
        proc.wait()


def reading_size(w, h):
    if MAX_HEIGHT and h > MAX_HEIGHT:
        return round(w * MAX_HEIGHT / h / 2) * 2, MAX_HEIGHT
    return w, h


def sample_frames(path, count=None):
    """About ``count`` frames from all over the video (key frames: quick)."""
    count = count or SAMPLES
    w, h, fps, n, dur = probe(path)
    w, h = reading_size(w, h)
    frames, every = [], 1
    for k, f in enumerate(gray_frames(path, w, h, ["-skip_frame", "nokey"])):
        if k % every == 0:
            frames.append(f)
            if len(frames) >= 4 * count:        # a long video: every other one will do
                frames, every = frames[::2], every * 2
    if len(frames) < 30:
        step = max(1, n // count)
        frames = [f.copy() for k, f in enumerate(gray_frames(path, w, h)) if k % step == 0]
    if len(frames) > count:
        frames = [frames[int(k)] for k in np.linspace(0, len(frames) - 1, count)]
    return frames


def _integral(img):
    ii = np.zeros((img.shape[0] + 1, img.shape[1] + 1))
    ii[1:, 1:] = img.cumsum(0).cumsum(1)
    return ii


class _Maps:
    """What the layout search looks at, for a part of the picture."""

    def __init__(self, frames, top):
        S = np.stack(frames)[:, top:].astype(np.int16)
        self.top = top
        self.h, self.w = S.shape[1:]
        self.med = np.median(S, 0).astype(np.float32)
        # still, allowing for a jolt of a few pixels up or down (with low health or
        # an empty hunger bar the icons jolt every tick)
        dev = np.abs(S - self.med)
        r = max(2, (self.h + top) // 200)
        for dy in range(-r, r + 1):
            if dy:
                dev = np.minimum(dev, np.abs(S - np.roll(self.med, dy, 0)))
        self.static = _integral((np.median(dev, 0) < 5).astype(np.float64))
        self._period = {}

    def period(self, shift):
        """Integral of how much the still picture differs from itself moved left."""
        if shift not in self._period:
            d = np.abs(self.med - np.roll(self.med, -shift, 1))
            self._period[shift] = _integral(d.astype(np.float64))
        return self._period[shift]

    def score(self, p, ys, xs):
        """Score of the layout at GUI scale p, hotbar top ys, centre xs (grids)."""
        r = lambda v: int(round(v * p))

        def bm(ii, y0, x0, bh, bw):
            return _box_means(ii, self.h, self.w, ys, xs, r(y0), r(x0), max(r(bh), 1), max(r(bw), 1))

        st = self.static
        hotbar = bm(st, 1, -90, 20, 180)
        food = bm(st, -16, 12, 7, 78)
        hearts = bm(st, -16, -90, 7, 78)
        # places that show the world: beside the hotbar, between the bars, above the middle
        world = (bm(st, 2, -91 - 40, 18, 32) + bm(st, 2, 91 + 8, 18, 32)
                 + bm(st, -16, -7, 7, 14) + bm(st, -48, -20, 20, 40)) / 4
        still = (hotbar + food + hearts) / 3 - world

        # the hotbar repeats every 20 GUI pixels (its slots), the bars every 8 (their icons)
        def rep(y0, x0, bh, bw, pitch):
            full = bm(self.period(r(pitch)), y0, x0, bh, bw - pitch)
            half = bm(self.period(r(pitch / 2)), y0, x0, bh, bw - pitch)
            return (half - full) / (half + full + 4)

        repeat = (rep(0, -91, 22, 182, 20) + rep(-17, 10, 9, 81, 8) + rep(-17, -91, 9, 81, 8)) / 3
        return still + repeat


def locate(frames):
    """Where the HUD is: a hotbar with the two bars above it, the part of the
    picture that stays put and repeats like they do. None if there's no HUD."""
    if len(frames) < 8:
        return None
    H, W = frames[0].shape
    maps = _Maps(frames, H // 3)
    h = maps.h
    best = None
    xs = np.arange(int(W * 0.3), int(W * 0.7))
    p = 1.0
    while 182 * p < W * 0.9 and 70 * p < h:
        # the whole hotbar on screen, the bars above it too
        ys = np.arange(int(np.ceil(48 * p)), int(h - 22 * p))
        score = maps.score(p, ys, xs)
        k = np.unravel_index(np.argmax(score), score.shape)
        if best is None or score[k] > best.score:
            best = Layout(p, float(xs[k[1]]), float(ys[k[0]] + maps.top), float(score[k]))
        p *= 1.015
    if best is None or best.score < 0.5:
        return None
    # the game's own layout at a whole GUI scale, if the video wasn't resized
    for gs in range(1, 9):
        gw, gh = -(-W // gs), -(-H // gs)
        cand = Layout(float(gs), float((gw // 2) * gs), float((gh - 22) * gs))
        if abs(gs - best.scale) / gs < 0.06:
            cand.score = _score_at(maps, cand)
            if cand.score > 0.9 * best.score:
                return cand
    return snap(maps, refine(maps, best))


def _score_at(maps, lay):
    ys = np.array([int(round(lay.hotbar_top)) - maps.top])
    xs = np.array([int(round(lay.centre))])
    return float(maps.score(lay.scale, ys, xs)[0, 0])


def refine(maps, lay):
    """Fine search around the found layout, a quarter screen pixel at a time."""
    best = lay
    best.score = _score_at(maps, lay)
    for _ in range(2):
        start = best
        for dp in np.linspace(-0.02, 0.02, 9):
            for dx in np.arange(-2, 2.01, 0.5):
                for dy in np.arange(-2, 2.01, 0.5):
                    cand = Layout(start.scale * (1 + dp), start.centre + dx, start.hotbar_top + dy)
                    cand.score = _score_at(maps, cand)
                    if cand.score > best.score:
                        best = cand
    return best


# the hotbar's outline and slot walls, in GUI pixels from its top left corner
_HOTBAR_VERTICAL = [0, 182] + [20 * k + 3 for k in range(9)] + [20 * k - 1 for k in range(1, 10)]
_HOTBAR_HORIZONTAL = [0, 21]


def _edge_score(gx, gy, top, lay):
    """How strongly the hotbar's outline and slot walls show where the layout
    puts them (the picture's gradients, sampled along those lines). gx[:, i]
    is the step between pixels i and i+1, the edge at screen x = i + 1."""
    p = lay.scale
    x0 = lay.centre - 91 * p - 1
    y0 = lay.hotbar_top - top - 1
    t = np.linspace(0.2, 0.8, 8)
    ys, xs = [], []
    for e in _HOTBAR_VERTICAL:
        ys.append(y0 + 1 + 20 * p * t)
        xs.append(np.full(len(t), x0 + e * p))
    vy = np.concatenate(ys).astype(np.float32)[None, :]
    vx = np.concatenate(xs).astype(np.float32)[None, :]
    u = np.linspace(0.02, 0.98, 60)
    hy = np.concatenate([np.full(len(u), y0 + e * p) for e in _HOTBAR_HORIZONTAL]).astype(np.float32)[None, :]
    hx = np.concatenate([x0 + 1 + 182 * p * u for _ in _HOTBAR_HORIZONTAL]).astype(np.float32)[None, :]
    v = sample_points(gx, vx[0], vy[0])
    h = sample_points(gy, hx[0], hy[0])
    return float(v.mean() + h.mean())


def snap(maps, lay):
    """Line the layout up with the hotbar's outline to a fraction of a pixel."""
    med = maps.med
    gx = np.zeros_like(med)
    gy = np.zeros_like(med)
    gx[:, :-1] = np.abs(med[:, 1:] - med[:, :-1])     # edge between x and x+1 sits at x+0.5
    gy[:-1, :] = np.abs(med[1:, :] - med[:-1, :])
    best, bs = lay, -1.0
    p = lay.scale
    for dp in np.linspace(-0.04, 0.04, 17):
        for dx in np.arange(-6, 6.01, 0.5) * p:
            for dy in np.arange(-4, 4.01, 0.5) * p:
                c = Layout(p * (1 + dp), lay.centre + dx, lay.hotbar_top + dy, lay.score)
                sc = _edge_score(gx, gy, maps.top, c)
                if sc > bs:
                    best, bs = c, sc
    for step in (0.25, 0.125):
        improved = True
        while improved:
            improved = False
            for dp, dx, dy in ((step / 182, 0, 0), (-step / 182, 0, 0), (0, step, 0),
                               (0, -step, 0), (0, 0, step), (0, 0, -step)):
                c = Layout(best.scale * (1 + 2 * dp), best.centre + dx, best.hotbar_top + dy, best.score)
                sc = _edge_score(gx, gy, maps.top, c)
                if sc > bs:
                    best, bs, improved = c, sc, True
    return best


def cut_band(gray, lay, band):
    """A bar band, resampled to C pixels per GUI pixel (float32)."""
    x, y, w, h = lay.band(*band)
    H, W = gray.shape
    if x < 0 or y < 0 or x + w > W or y + h > H:
        return None
    outw, outh = band[1] * C, BAND_H * C
    sx, sy = w / outw, h / outh
    xs = x + sx * (np.arange(outw) + 0.5) - 0.5
    ys = y + sy * (np.arange(outh) + 0.5) - 0.5
    return sample_grid(gray, xs, ys)


def _weights(coords, size):
    c = np.clip(coords, 0, size - 1)
    i0 = np.minimum(np.floor(c).astype(np.int64), size - 2) if size > 1 else np.zeros(len(c), np.int64)
    f = (c - i0).astype(np.float32)
    return i0, f


def sample_grid(img, xs, ys):
    """Bilinear samples of img at every (ys[j], xs[i]) (pixel centres at whole numbers)."""
    xi, xf = _weights(np.asarray(xs, np.float64), img.shape[1])
    yi, yf = _weights(np.asarray(ys, np.float64), img.shape[0])
    rows = img[yi].astype(np.float32) * (1 - yf)[:, None] + img[yi + 1].astype(np.float32) * yf[:, None]
    return rows[:, xi] * (1 - xf)[None, :] + rows[:, xi + 1] * xf[None, :]


def sample_points(img, xs, ys):
    """Bilinear samples of img at the points (ys[k], xs[k]); 0 off the picture."""
    xs = np.asarray(xs, np.float64)
    ys = np.asarray(ys, np.float64)
    inside = (xs >= 0) & (ys >= 0) & (xs <= img.shape[1] - 1) & (ys <= img.shape[0] - 1)
    xi, xf = _weights(xs, img.shape[1])
    yi, yf = _weights(ys, img.shape[0])
    v = (img[yi, xi] * (1 - xf) * (1 - yf) + img[yi, xi + 1] * xf * (1 - yf)
         + img[yi + 1, xi] * (1 - xf) * yf + img[yi + 1, xi + 1] * xf * yf)
    return np.where(inside, v, 0)


def shrink(gray, w, h):
    """Block-average the picture down to about w x h (for comparing frames)."""
    H, W = gray.shape
    fy, fx = max(1, H // h), max(1, W // w)
    g = gray[:(H // fy) * fy, :(W // fx) * fx].astype(np.float32)
    return g.reshape(H // fy, fy, W // fx, fx).mean((1, 3))


def icon_columns(kind, i):
    """Canonical columns of icon i inside its band (its inner 7 GUI pixels)."""
    if kind == "food":
        x = 74 - 8 * i
    else:
        x = 2 + 8 * i
    return slice((x + 1) * C, (x + 8) * C)


class BarReader:
    """Reads the 10 icons' jolts of one bar, frame after frame.

    Each icon's still look is learnt from the recent frames (with the jolts
    taken out), then every frame's icon is matched against it moved up and
    down by whole GUI pixels.
    """

    HISTORY = 60

    def __init__(self, kind):
        self.kind = kind
        self.band = FOOD_BAND if kind == "food" else HEART_BAND
        self.hist = deque(maxlen=self.HISTORY)
        self.ref = None
        self.mask = None
        self.since = 0

    def _patches(self, band, shifts):
        out = []
        for i in range(10):
            s = TOP + shifts[i]
            out.append(band[s * C:(s + 9) * C, icon_columns(self.kind, i)])
        return np.stack(out)

    def _update_ref(self):
        A = np.stack(self.hist)
        self.ref = np.median(A, 0)
        mad = np.median(np.abs(A - self.ref), 0)
        self.mask = (mad < 10).astype(np.float32)

    def prime(self, bands):
        """Learn each icon's still look from the first frames, even if the
        icons jolt in every one of them: line them all up on one frame, take
        the median, line up again."""
        bands = [b for b in bands if b is not None]
        if not bands:
            return
        P = np.stack([self._patches(b, [0] * 10) for b in bands])   # (n, 10, h, w)
        ref = np.median(P, 0)
        k = int(np.argmin(((P - ref) ** 2).sum((1, 2, 3))))
        ref = P[k]
        for _ in range(3):
            aligned = []
            for b in bands:
                errs = []
                cands = [self._patches(b, [s] * 10) for s in range(-MAXSHIFT, MAXSHIFT + 1)]
                for c in cands:
                    errs.append(((c - ref) ** 2).sum((1, 2)))
                best = np.argmin(np.stack(errs, 1), 1)
                aligned.append(np.stack([cands[best[i]][i] for i in range(10)]))
            A = np.stack(aligned)
            ref = np.median(A, 0)
        self.hist.extend(list(A))
        self._update_ref()

    def read(self, band):
        """Shift of each icon in GUI pixels (down = +), None where unsure.
        Returns None if the bar isn't there."""
        if band is None or self.ref is None:
            return None
        errs = []
        for s in range(-MAXSHIFT, MAXSHIFT + 1):
            P = self._patches(band, [s] * 10)
            # capped: where the world shows through, every shift is equally wrong
            d = np.minimum((P - self.ref) ** 2, CAP) * self.mask
            errs.append(d.sum((1, 2)) / np.maximum(self.mask.sum((1, 2)), 1))
        E = np.stack(errs, 1)           # (10, shifts)
        order = np.argsort(E, 1)
        best = order[:, 0]
        e0 = E[np.arange(10), best]
        e1 = E[np.arange(10), order[:, 1]]
        sure = (e1 - e0 > 0.06 * CAP) | ((e0 < 0.6 * e1) & (e1 - e0 > 15))
        if sure.sum() < 5:
            return None
        shifts = [int(b) - MAXSHIFT if ok else None for b, ok in zip(best, sure)]
        if all(s is not None for s in shifts):
            self.hist.append(self._patches(band, [s for s in shifts]))
            self.since += 1
            if self.since >= 10:
                self.since = 0
                self._update_ref()
        return shifts
