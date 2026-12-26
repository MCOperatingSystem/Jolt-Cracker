# Jolt Cracker

Drop in a Minecraft video, get it back with every cut marked with ✂ in the top-right corner
(with how much game time is missing, when it can tell).

## How it finds cuts

Jolt cracking was invented by Dart and repeater64 (see their [Jolt Cracker](https://dartjs.com/joltcracker)); this app does it for a whole video by itself.

Minecraft shakes the hunger bar when saturation is 0 (every `3 × food + 1` ticks) and the
hearts when you're at 2 hearts or less (every tick). Which icons move is decided by a random
number generator seeded with the HUD's tick counter (`tick × 312871`), which counts up 20
times a second for as long as the game is open. Jolt Cracker reads how each icon moved, works
out which tick that was, and follows the ticks through the video. In an unbroken recording,
two jolts are exactly as many ticks apart as the video's clock says. If they aren't, footage
was cut out (it tells you how many seconds) or swapped in from elsewhere, even when the cut
looks seamless.

Where there are no jolts (saturation above 0 and more than 2 hearts), it can only catch
obvious jumps in the picture. It says how much of the video the jolts covered.

Works with any Minecraft version since 1.8, any GUI scale, and resized or compressed videos
(tested down to 480p). It needs the vanilla HUD (no HUD mods moving the bars) and doesn't use
any Minecraft files: it learns what the icons look like from the video itself.

## Use

Open Jolt Cracker and drop a video on it, or:

    jolt-cracker video.mp4            # writes "video (cuts marked).mp4"
    jolt-cracker video.mp4 -o out.mp4

## Install

**Windows:** run `jolt-cracker-VERSION-windows-setup.exe` from [Releases](../../releases/latest)
(`windows-arm64-setup.exe` on a PC with an ARM processor, like a Snapdragon laptop). ffmpeg comes with it; the command
line is `jolt-cracker.exe` in the app's folder.

**Mac (not tested):** `jolt-cracker-VERSION-mac-apple-silicon-untested.dmg`, or `mac-intel` for an Intel Mac, from
[Releases](../../releases/latest). Nobody has tried it on a real Mac, so parts of it may not work. macOS 14 or newer; the first
time, allow it in System Settings > Privacy & Security.

**Linux:** Get the `.pkg.tar.zst` (Arch), `.rpm` (Fedora, MC OS) or `.deb` (Debian, Ubuntu) from
[Releases](../../releases/latest), or install it from the MCOS Store. Every merge to `main`
makes a new release by itself.

**Phone:** install it with MCOS Updater, or take `jolt-cracker-VERSION.apk` from
[Releases](../../releases/latest). It's in `phone/`, finds cuts with the same Python as the computer version
and is built with [the MCOS phone kit](https://github.com/Kinggregv2/MCOS-store/tree/main/phone-kit).
It lists the cuts next to a player first; saving a copy with the ✂ marks is a button.

Needs Python 3, NumPy, PyQt6 and ffmpeg.

## Marker art

The marker uses your icon theme's `edit-cut` icon until there's a real drawing. Put a PNG
with transparency at `data/scissors.png` and it's packaged and used instead.
