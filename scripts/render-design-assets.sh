#!/bin/sh
# Render the VOID OS design assets (SVG sources -> PNG) into a root tree.
#
# Usage: scripts/render-design-assets.sh <root>
#   <root> must already contain usr/share/backgrounds/void-os/void-os-dark.svg
#   and usr/share/icons/hicolor/scalable/apps/*.svg (copied from branding/).
#
# Used by build/build.sh (full ISO build) and by tests/vm/make-design-overlay.sh
# (Design Preview), so both render exactly the same assets.
set -eu

root=${1:?usage: render-design-assets.sh <root>}
REPO=$(cd "$(dirname "$0")/.." && pwd)
command -v rsvg-convert >/dev/null || { echo "render-design-assets: rsvg-convert missing (librsvg2-bin)" >&2; exit 1; }

rsvg-convert -w 3840 -h 2160 -o "${root}/usr/share/backgrounds/void-os/void-os-dark.png" \
	"${root}/usr/share/backgrounds/void-os/void-os-dark.svg"

for size in 48 64 128 256; do
	mkdir -p "${root}/usr/share/icons/hicolor/${size}x${size}/apps"
	for svg in "${root}"/usr/share/icons/hicolor/scalable/apps/*.svg; do
		rsvg-convert -w "${size}" -h "${size}" -o \
			"${root}/usr/share/icons/hicolor/${size}x${size}/apps/$(basename "${svg%.svg}").png" "${svg}"
	done
done

# User avatar (replaces Debian's default face on the lock screen).
mkdir -p "${root}/var/lib/AccountsService/icons" "${root}/var/lib/AccountsService/users"
rsvg-convert -w 256 -h 256 -o "${root}/var/lib/AccountsService/icons/void" "${REPO}/branding/logo/void-os-avatar.svg"
printf '[User]\nIcon=/var/lib/AccountsService/icons/void\nSystemAccount=false\n' \
	> "${root}/var/lib/AccountsService/users/void"
