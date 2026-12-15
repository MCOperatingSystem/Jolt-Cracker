# SPDX-License-Identifier: GPL-3.0-or-later
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from joltcracker import analyze, jolt  # noqa: E402

# java.util.Random(tick * 312871): 10 x nextInt(2) then 10 x nextInt(3), from real Java
JAVA = {
    0: "1101101011|2221221022",
    1540: "0000111011|0020202022",
    123456: "1001010011|2220001111",
    16777215: "0111001010|1201211022",
    99999999: "1000001001|0100110020",   # tick * 312871 overflows an int, as in the game
}


class JavaRandom(unittest.TestCase):
    def test_matches_java(self):
        for tick, want in JAVA.items():
            d = jolt.draws(np.array([tick]), [2] * 10 + [3] * 10)[0]
            got = "".join(map(str, d[:10])) + "|" + "".join(map(str, d[10:]))
            self.assertEqual(got, want, tick)


def food_event(tick, time, fps=30.0):
    vals = list(jolt.draws(np.array([tick]), [3] * 10)[0])
    return analyze.Event(int(round(time * fps)), time, tuple([3] * 10), [int(v) for v in vals])


class Tracking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = analyze._Indexes()

    def test_jolt_from_one_recording_is_found(self):
        # food 18: the bar jolts every 55 ticks, the real recording's first jolt (tick 1540)
        self.assertIn(1540, self.idx.get(tuple([3] * 10)).lookup([0, 0, 0, 2, 2, 0, 0, 1, 2, 0]))

    def test_cut_out_second(self):
        fps = 30.0
        diffs = np.full(3000, 5.0)          # the picture keeps moving
        evs = [food_event(2000 + 55 * k, 55 * k / 20) for k in range(6)]
        # 1 second (20 ticks) cut out after the 6th jolt
        t0 = evs[-1].time
        evs += [food_event(2000 + 55 * (6 + k), t0 + (55 * (k + 1) - 20) / 20) for k in range(5)]
        segs = analyze.track(evs, diffs, fps, self.idx)
        self.assertEqual(len(segs), 2)
        a, b = segs[0][-1], segs[1][0]
        self.assertAlmostEqual((b.tick - a.tick) / 20 - (b.time - a.time), 1.0, delta=0.1)

    def test_unbroken_recording_has_no_cut(self):
        diffs = np.full(3000, 5.0)
        evs = [food_event(5000 + 55 * k, 55 * k / 20) for k in range(12)]
        self.assertEqual(len(analyze.track(evs, diffs, 30.0, self.idx)), 1)


class BadFiles(unittest.TestCase):
    """Whatever gets dropped in, the window says something a person understands."""

    def test_not_a_video(self):
        import shutil
        import subprocess
        import tempfile
        from joltcracker import hud
        d = tempfile.mkdtemp()
        text = os.path.join(d, "notes.mp4")
        with open(text, "w") as f:
            f.write("not a video")
        cases = [(d, "folder"), (os.path.join(d, "gone.mp4"), "isn't there"), (text, "isn't a video")]
        if shutil.which("ffmpeg"):
            png = os.path.join(d, "shot.png")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64",
                            "-frames:v", "1", png], check=True)
            cases.append((png, "picture"))
        for path, words in cases:
            with self.assertRaises(hud.VideoError) as cm:
                hud.probe(path)
            self.assertIn(words, str(cm.exception), path)


if __name__ == "__main__":
    unittest.main()
