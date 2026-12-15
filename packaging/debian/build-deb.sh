#!/usr/bin/bash
# Builds Jolt Cracker's .deb (Debian, Ubuntu) into out/.  Usage: build-deb.sh VERSION
set -euo pipefail
version=$1
root=$(mktemp -d)
chmod 755 "$root"
packaging/install.sh "$root" "$version"
install -Dm644 LICENSE "$root/usr/share/doc/jolt-cracker/copyright"
mkdir -p "$root/DEBIAN"
cat > "$root/DEBIAN/control" <<CONTROL
Package: jolt-cracker
Version: $version-1
Architecture: all
Maintainer: MC OS <noreply@github.com>
Depends: python3, python3-numpy, python3-pyqt6, ffmpeg
Section: video
Priority: optional
Homepage: https://github.com/MCOperatingSystem/Jolt-Cracker
Description: Find the cuts in Minecraft videos
 Drop in a Minecraft video and get it back with every cut marked with
 scissors in the corner. The hunger and heart icons jolt in a pattern set by
 the game's tick counter; Jolt Cracker reads the jolts back to ticks, so
 footage cut out or swapped in shows up even where the picture looks seamless.
CONTROL
mkdir -p out
dpkg-deb --root-owner-group --build "$root" "out/jolt-cracker_${version}-1_all.deb"
rm -rf "$root"
