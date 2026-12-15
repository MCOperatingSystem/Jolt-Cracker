# SPDX-License-Identifier: GPL-3.0-or-later
"""jolt-cracker VIDEO [-o OUT]: marks the cuts in a Minecraft video.
With no video, opens the window."""
import argparse
import os
import sys

from . import __version__


def out_name(path):
    base, _ = os.path.splitext(path)
    return base + " (cuts marked).mp4"


def describe(cut):
    m, s = divmod(cut.time, 60)
    where = f"{int(m)}:{s:05.2f}"
    if cut.kind == "jolt":
        if cut.missing is not None and cut.missing >= 0.25:
            return f"{where}  cut: about {cut.missing:.1f} s of game missing (hunger/heart jolts)"
        return f"{where}  cut: footage from elsewhere (hunger/heart jolts don't line up)"
    return f"{where}  cut: the picture jumps"


def run(path, out, quiet=False):
    from . import analyze, render

    def bar(label):
        def f(x):
            if not quiet:
                print(f"\r{label} {int(x * 100):3d}%", end="", file=sys.stderr, flush=True)
        return f

    res = analyze.analyze(path, bar("Looking for cuts"))
    if not quiet:
        print(file=sys.stderr)
    render.write(path, out, res.cuts, bar("Writing video   "))
    if not quiet:
        print(file=sys.stderr)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="jolt-cracker", description=__doc__.split("\n")[0])
    ap.add_argument("video", nargs="?", help="the video (mp4 or anything ffmpeg reads)")
    ap.add_argument("-o", "--output", help="where to write the marked video")
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)
    if not args.video:
        from . import gui
        return gui.main()
    out = args.output or out_name(args.video)
    res = run(args.video, out)
    if res.layout is None:
        print("No Minecraft HUD found: only checked for jumps in the picture.")
    else:
        print(f"Hunger/heart jolts checked {res.covered * 100:.0f}% of the video.")
    if res.cuts:
        print(f"{len(res.cuts)} cut(s):")
        for c in res.cuts:
            print("  " + describe(c))
    else:
        print("No cuts found.")
    print(f"Marked video: {out}")
    return 0
