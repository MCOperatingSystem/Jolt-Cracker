# SPDX-License-Identifier: GPL-3.0-or-later
"""A made-up recording for test.mjs, with a hunger bar that jolts like Minecraft's and 3 seconds
missing after 12 of its 24: test-video.py OUT.mp4   (nothing in it is Minecraft's)"""
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../src"))
from joltcracker import jolt  # noqa: E402

W, H, S, FPS = 854, 480, 2, 30
rng = np.random.default_rng(4)
world = np.kron(rng.integers(40, 200, (H // 8 + 1, 400), np.uint8), np.ones((8, 8), np.uint8))[:H]
icon = np.full((9, 9), 30, np.uint8)
icon[1:8, 1:8] = 170
icon[2:5, 2:4] = 250
icon[5:7, 4:7] = 90
bar = np.full((22, 182), 25, np.uint8)
for i in range(9):
    bar[2:20, 20 * i + 3:20 * i + 19] = 125
bar[[0, -1]] = 230
big = lambda a: np.kron(a, np.ones((S, S), np.uint8))  # noqa: E731
gw, gh = -(-W // S), -(-H // S)
cx, top = gw // 2, gh - 22
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                        "-f", "lavfi", "-i", "sine=300:duration=24", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", sys.argv[1]], stdin=subprocess.PIPE)
for k in range(24 * FPS):
    t = k / FPS
    tick = int(2000 + t * 20 + (60 if t >= 12 else 0))
    f = world[:, k * 3:k * 3 + W].copy()
    y = (top) * S
    f[y:y + 22 * S, (cx - 91) * S:(cx + 91) * S] = big(bar)
    shift = jolt.draws(np.array([tick]), [3] * 10)[0] - 1 if tick % 10 == 0 else np.zeros(10, int)     # (3 food: every 10 ticks)
    for i in range(10):
        for x, d in ((cx + 91 - 9 - 8 * i, int(shift[i])), (cx - 91 + 8 * i, 0)):
            yy = (top - 17 + d) * S
            f[yy:yy + 9 * S, x * S:(x + 9) * S] = big(icon)
    enc.stdin.write(f.tobytes())
enc.stdin.close()
sys.exit(enc.wait())
