# SPDX-License-Identifier: GPL-3.0-or-later
"""The window: drop a video in, get it back with the cuts marked."""
import os
import sys
import traceback

from PyQt6.QtCore import QObject, QThread, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                             QMainWindow, QProgressBar, QPushButton, QVBoxLayout, QWidget)

from . import __version__, cli
from .dark_mode import apply_color_scheme

VIDEO_TYPES = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".flv", ".m4v")


class Worker(QObject):
    progress = pyqtSignal(str, float)
    done = pyqtSignal(object, str)
    failed = pyqtSignal(str)

    def __init__(self, path, out):
        super().__init__()
        self.path, self.out = path, out

    def run(self):
        try:
            from . import analyze, render
            res = analyze.analyze(self.path, lambda x: self.progress.emit("Looking for cuts…", x))
            render.write(self.path, self.out, res.cuts,
                         lambda x: self.progress.emit("Writing the marked video…", x))
            self.done.emit(res, self.out)
        except Exception as e:  # shown in the window
            from .hud import VideoError
            if isinstance(e, VideoError):
                self.failed.emit(str(e))
                return
            traceback.print_exc()
            if isinstance(e, OSError) and e.errno == 28:
                self.failed.emit("The disk is full, so the marked video couldn't be saved. "
                                 "Free up some space and try again.")
                return
            self.failed.emit("Couldn't read that video: " + (str(e) or e.__class__.__name__))


class DropArea(QLabel):
    dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__("Drop a Minecraft video here\nor click to pick one")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumHeight(180)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._style(False)

    def _style(self, hot):
        self.setStyleSheet(
            "QLabel { border: 2px dashed %s; border-radius: 12px; font-size: 16px; padding: 20px; }"
            % ("palette(highlight)" if hot else "palette(mid)"))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._style(True)

    def dragLeaveEvent(self, e):
        self._style(False)

    def dropEvent(self, e):
        self._style(False)
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.dropped.emit(url.toLocalFile())
                break

    def mousePressEvent(self, e):
        path, _ = QFileDialog.getOpenFileName(
            self, "Pick a video", os.path.expanduser("~/Videos"),
            "Videos (%s);;All files (*)" % " ".join("*" + t for t in VIDEO_TYPES))
        if path:
            self.dropped.emit(path)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Jolt Cracker")
        self.setWindowIcon(QIcon.fromTheme("edit-cut"))
        self.resize(560, 460)
        self.thread = None
        self.out = None

        self.drop = DropArea()
        self.drop.dropped.connect(self.start)
        self.status = QLabel("Finds cuts in Minecraft videos from the hunger and heart jolts, "
                             "and gives the video back with ✂ where each cut is.")
        self.status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.list = QListWidget()
        self.list.hide()
        self.open_btn = QPushButton(QIcon.fromTheme("media-playback-start"), "Play marked video")
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.out)))
        self.folder_btn = QPushButton(QIcon.fromTheme("folder-open"), "Show in folder")
        self.folder_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.out))))
        for b in (self.open_btn, self.folder_btn):
            b.hide()
        buttons = QHBoxLayout()
        buttons.addWidget(self.open_btn)
        buttons.addWidget(self.folder_btn)

        lay = QVBoxLayout()
        lay.addWidget(self.drop)
        lay.addWidget(self.status)
        lay.addWidget(self.bar)
        lay.addWidget(self.list, 1)
        lay.addLayout(buttons)
        w = QWidget()
        w.setLayout(lay)
        self.setCentralWidget(w)

    def start(self, path):
        if self.thread is not None:
            return
        self.out = cli.out_name(path)
        if not os.access(os.path.dirname(os.path.abspath(path)), os.W_OK):
            # e.g. a video on a read-only USB stick or a phone: save next to the user's videos
            videos = os.path.expanduser("~/Videos")
            os.makedirs(videos, exist_ok=True)
            self.out = os.path.join(videos, os.path.basename(self.out))
        self.list.clear()
        self.list.hide()
        for b in (self.open_btn, self.folder_btn):
            b.hide()
        self.drop.setEnabled(False)
        self.drop.setText(os.path.basename(path))
        self.bar.setValue(0)
        self.bar.show()
        self.status.setText("Finding the HUD…")
        self.thread = QThread()
        self.worker = Worker(path, self.out)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.thread.start()

    def _finish(self):
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        self.bar.hide()
        self.drop.setEnabled(True)
        self.drop.setText("Drop another video here\nor click to pick one")

    def on_progress(self, text, x):
        self.status.setText(text)
        self.bar.setValue(int(x * 1000))

    def on_done(self, res, out):
        self._finish()
        if res.layout is None:
            head = "No Minecraft HUD found, so only jumps in the picture were checked. "
        else:
            head = f"Hunger/heart jolts checked {res.covered * 100:.0f}% of the video. "
        if res.cuts:
            head += f"{len(res.cuts)} cut(s) found and marked with ✂."
            self.list.addItems([cli.describe(c) for c in res.cuts])
            self.list.show()
        else:
            head += "No cuts found."
        self.status.setText(head)
        for b in (self.open_btn, self.folder_btn):
            b.show()

    def on_failed(self, msg):
        self._finish()
        self.status.setText(msg)

    def closeEvent(self, e):
        # closing mid-video: let the reading stop instead of crashing on the way out
        if self.thread is not None:
            self.hide()
            os._exit(0)
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    apply_color_scheme(app)
    app.setApplicationName("Jolt Cracker")
    app.setDesktopFileName("jolt-cracker")
    app.setApplicationVersion(__version__)
    win = Window()
    win.show()
    return app.exec()
