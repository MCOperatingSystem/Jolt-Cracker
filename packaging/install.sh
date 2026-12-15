#!/usr/bin/bash
# Puts Jolt Cracker's files under DESTDIR (shared by the .rpm, .deb and Arch builds).
#   install.sh DESTDIR VERSION
set -euo pipefail
dest=$1 version=$2
src=$(cd "$(dirname "$0")/.." && pwd)
install -Dm755 "$src/bin/jolt-cracker" "$dest/usr/bin/jolt-cracker"
install -dm755 "$dest/usr/lib/jolt-cracker/joltcracker"
install -m644 "$src"/src/joltcracker/*.py "$dest/usr/lib/jolt-cracker/joltcracker/"
install -Dm644 "$src/data/jolt-cracker.desktop" "$dest/usr/share/applications/jolt-cracker.desktop"
install -dm755 "$dest/usr/share/jolt-cracker"
echo "$version" > "$dest/usr/share/jolt-cracker/version"
# the scissors marker: data/scissors.png once there is one (until then the icon theme's)
if [[ -f $src/data/scissors.png ]]; then
    install -m644 "$src/data/scissors.png" "$dest/usr/share/jolt-cracker/scissors.png"
fi
