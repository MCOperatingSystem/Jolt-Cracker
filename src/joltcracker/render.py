# SPDX-License-Identifier: GPL-3.0-or-later
"""Writing the video back out with each cut marked in the top right corner."""
import os
import subprocess
import sys

import numpy as np

from . import hud

SHOW_SECONDS = 2.0
# a drawing of scissors put here (PNG with transparency) is used for the marker
MARKER_FILES = [
    os.path.expanduser("~/.local/share/jolt-cracker/scissors.png"),
    "/usr/share/jolt-cracker/scissors.png",
    os.path.join(os.path.dirname(__file__), "data", "scissors.png"),
]


def _qt():
    from PyQt6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None:
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _qt.app = QGuiApplication([])


def label_for(cut):
    if cut.kind == "jolt" and cut.missing is not None:
        if cut.missing >= 0.25:
            return f"{cut.missing:.1f} s cut out"
        if cut.missing <= -0.25:
            return "spliced"
    return "cut"


def marker(height, text):
    """RGBA image of the scissors with ``text`` under it."""
    _qt()
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap

    size = max(24, height // 9)
    font = QFont()
    font.setPixelSize(max(10, size // 4))
    font.setBold(True)
    from PyQt6.QtGui import QFontMetrics
    tw = QFontMetrics(font).horizontalAdvance(text)
    w = max(size, tw) + size // 3
    h = size + size // 3 + font.pixelSize()
    img = QImage(w, h, QImage.Format.Format_RGBA8888)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawRoundedRect(QRectF(0, 0, w, h), size / 6, size / 6)
    icon_rect = QRectF((w - size * 0.8) / 2, size * 0.1, size * 0.8, size * 0.8)
    pix = None
    for f in MARKER_FILES:
        if os.path.exists(f):
            pix = QPixmap(f)
            break
    if pix is None or pix.isNull():
        icon = QIcon.fromTheme("edit-cut")
        # (Windows' and Mac's own are thin dark outlines that can't be seen on a video)
        if not icon.isNull() and sys.platform not in ("win32", "darwin"):
            pix = icon.pixmap(int(size * 0.8), int(size * 0.8))
    if pix is not None and not pix.isNull():
        p.drawPixmap(icon_rect.toRect(), pix)
    else:
        f2 = QFont()
        f2.setPixelSize(int(size * 0.75))
        p.setFont(f2)
        p.setPen(QPen(QColor("white")))
        p.drawText(icon_rect, int(Qt.AlignmentFlag.AlignCenter), "✂")
    p.setFont(font)
    p.setPen(QPen(QColor("white")))
    p.drawText(QRectF(0, size, w, h - size), int(Qt.AlignmentFlag.AlignCenter), text)
    p.end()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w].copy()
    return arr


def _blend(frame, mk, x, y):
    h, w = mk.shape[:2]
    region = frame[y:y + h, x:x + w].astype(np.float32)
    a = mk[:, :, 3:4].astype(np.float32) / 255.0
    frame[y:y + h, x:x + w] = (region * (1 - a) + mk[:, :, :3] * a).astype(np.uint8)


def _video_codec(crf):
    """The best H.264 encoder this ffmpeg has (Fedora's ffmpeg-free has no x264)."""
    try:
        enc = subprocess.run([hud.FFMPEG, "-hide_banner", "-encoders"],
                             capture_output=True, text=True).stdout
    except OSError:
        enc = ""
    if " libx264 " in enc:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p"]
    if " libopenh264 " in enc:
        return ["-c:v", "libopenh264", "-b:v", "8M", "-pix_fmt", "yuv420p"]
    return ["-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]


def write(path, out, cuts, progress=None, crf=18):
    """Copy the video to ``out`` with the cuts marked (sound kept)."""
    w, h, fps, n, dur = hud.probe(path)
    marks = [(c.frame, c.frame + int(SHOW_SECONDS * fps), marker(h, label_for(c))) for c in cuts]
    margin = max(4, h // 40)
    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0", "-fps_mode", "cfr",
         "-r", f"{fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, bufsize=w * h * 3 * 2)
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-", "-i", path,
         "-map", "0:v", "-map", "1:a?", *_video_codec(crf),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out],
        stdin=subprocess.PIPE)
    size = w * h * 3
    k = 0
    try:
        while True:
            buf = dec.stdout.read(size)
            if len(buf) < size:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            showing = [m for m in marks if m[0] <= k < m[1]]
            if showing:
                frame = frame.copy()
                y = margin
                for _, _, mk in showing:
                    mh, mw = mk.shape[:2]
                    if y + mh > h:
                        break
                    _blend(frame, mk, w - mw - margin, y)
                    y += mh + margin // 2
            enc.stdin.write(frame.tobytes())
            k += 1
            if progress and n and k % 30 == 0:
                progress(min(k / n, 1.0))
    finally:
        dec.stdout.close()
        dec.wait()
        enc.stdin.close()
        enc.wait()
    if enc.returncode:
        from .hud import VideoError
        raise VideoError("The marked video couldn't be saved. Is the disk full? Free up some "
                         "space and try again.")
    return out
