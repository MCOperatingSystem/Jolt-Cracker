# SPDX-License-Identifier: GPL-3.0-or-later
"""The phone app's side of Jolt Cracker: analyze.py and hud.py find the cuts like on a computer.
The marks are drawn by the screens (there's no Qt here) and put on the video by FFmpeg alone."""

import base64
import os
import shutil
import subprocess
import threading

import phone
from joltcracker import analyze, hud, render

hud.FFMPEG, hud.FFPROBE = phone.program("ffmpeg"), phone.program("ffprobe")
hud.SAMPLES, hud.MAX_HEIGHT = 40, 1080      # (a phone has less memory)

KEEP = os.path.join(phone.files, "video")
_stop = threading.Event()
_now = {}


class Stopped(Exception):
    pass


def _tell(what, part):
    if _stop.is_set():
        raise Stopped
    phone.busy(what, part)
    phone.emit("progress", {"what": what, "part": part})


def find(path, name):
    """The cuts in a video (a copy in the cache; the last one is kept for playing it)."""
    _stop.clear()
    if not path.startswith(KEEP):
        shutil.rmtree(KEEP, ignore_errors=True)
        os.makedirs(KEEP)
        to = os.path.join(KEEP, "video" + os.path.splitext(name)[1])
        shutil.move(path, to)
        path = to
    try:
        _tell("Looking for the hunger bar", None)
        w, h, fps, n, dur = hud.probe(path)
        r = analyze.analyze(path, lambda p: _tell("Looking for cuts", p))
    except Stopped:
        return None
    except hud.VideoError as e:
        raise phone.Problem(str(e).replace("Drop a", "Pick a").replace("Drop one", "Pick one")) from e
    finally:
        phone.busy(None)
    _now.update(path=path, name=os.path.splitext(name)[0], cuts=r.cuts, height=h, fps=fps, seconds=dur or n / fps)
    return {"name": _now["name"], "seconds": _now["seconds"], "height": h, "width": w, "hud": r.layout is not None, "covered": r.covered,
            "cuts": [{"time": c.time, "kind": c.kind, "missing": c.missing, "label": render.label_for(c)} for c in r.cuts]}


def stop():
    _stop.set()


def serve(path, query):
    return ("video/mp4", _now["path"]) if path == "video" and _now else None


def save(marks):
    """Writes the video with its cuts marked. marks: {label: a picture as a data: address}"""
    _stop.clear()
    out = os.path.join(phone.cache, _now["name"] + " (cuts marked).mp4")
    margin = max(4, _now["height"] // 40)
    tall = max(24, _now["height"] // 9) * 1.6 + margin
    inputs, steps, last = [], [], "[0:v:0]"
    # one overlay for every label at every height; marks shown together go under each other
    shows, busy = {}, []
    for c in _now["cuts"]:
        busy = [b for b in busy if b[0] > c.time]
        line = next(i for i in range(99) if i not in [b[1] for b in busy])
        busy.append((c.time + render.SHOW_SECONDS, line))
        shows.setdefault((render.label_for(c), line), []).append(f"between(t,{c.time - .001:.3f},{c.time + render.SHOW_SECONDS:.3f})")
    for k, ((label, line), when) in enumerate(shows.items(), 1):
        png = os.path.join(phone.cache, f"mark-{k}.png")
        with open(png, "wb") as f:
            f.write(base64.b64decode(marks[label].split(",", 1)[1]))
        inputs += ["-i", png]
        steps.append(f"{last}[{k}:v]overlay=W-w-{margin}:{margin + int(line * tall)}:enable='{'+'.join(when)}'[v{k}]")
        last = f"[v{k}]"
    job = subprocess.Popen([hud.FFMPEG, "-v", "error", "-nostdin", "-y", "-i", _now["path"], *inputs, "-filter_complex", ";".join(steps) + f";{last}format=yuv420p[out]",
                            "-map", "[out]", "-map", "0:a?", *render._video_codec(20), "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", "-progress", "pipe:1", out],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    said = []
    threading.Thread(target=lambda: said.extend(job.stderr), daemon=True).start()
    try:
        for line in job.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.isdigit():
                _tell("Saving the video", min(int(value) / 1e6 / _now["seconds"], 1))
        if job.wait():
            print("".join(said))
            raise phone.Problem("The video couldn't be saved. Is there enough free space on the phone?")
        return phone.save(out, os.path.basename(out), "video/mp4")
    except Stopped:
        return None
    finally:
        if job.poll() is None:
            job.kill()
            job.wait()
        if os.path.exists(out):
            os.remove(out)
        phone.busy(None)
