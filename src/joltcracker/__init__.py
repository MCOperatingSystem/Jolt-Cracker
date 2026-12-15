# SPDX-License-Identifier: GPL-3.0-or-later
"""Jolt Cracker: finds the cuts in Minecraft videos."""
import os

__version__ = "0.0.0"
_vf = "/usr/share/jolt-cracker/version"
if os.path.exists(_vf):
    with open(_vf) as f:
        __version__ = f.read().strip() or __version__
