#!/bin/sh
# Design Preview: pack the CURRENT design files of this branch into an ext4
# image that live-boot overlays on a prebuilt ISO (boot option `persistence`,
# union mounts). No ISO rebuild needed for file-level design changes.
#
# PREVIEW ONLY: the overlay is unencrypted and is never part of a release.
# Design changes that need new Debian packages still require the full build.
#
# Usage: sudo tests/vm/make-design-overlay.sh <image>   (root: files owned by root)
set -eu

out=${1:?usage: make-design-overlay.sh <image>}
REPO=$(cd "$(dirname "$0")/../.." && pwd)
[ "$(id -u)" -eq 0 ] || { echo "make-design-overlay: run as root (file ownership)" >&2; exit 2; }

st=$(mktemp -d)
trap 'rm -rf "${st}"' EXIT

# dconf: sources + compiled system database
mkdir -p "${st}/etc/dconf"
cp -R "${REPO}/desktop/includes.chroot/etc/dconf/." "${st}/etc/dconf/"
dconf compile "${st}/etc/dconf/db/local" "${REPO}/desktop/includes.chroot/etc/dconf/db/local.d"

# GNOME Shell extensions (VOID privacy indicator)
mkdir -p "${st}/usr/share/gnome-shell/extensions"
cp -R "${REPO}/desktop/includes.chroot/usr/share/gnome-shell/extensions/." "${st}/usr/share/gnome-shell/extensions/"

# Branding: wallpaper, icons, pixmaps, then the same rendering as the full build
cp -R "${REPO}/branding/includes.chroot/usr/." "${st}/usr/"
sh "${REPO}/scripts/render-design-assets.sh" "${st}"

# The ISO's hicolor icon cache does not list the new icons: hide it in the
# overlay (overlayfs whiteout) so GTK scans the directory instead.
mknod "${st}/usr/share/icons/hicolor/icon-theme.cache" c 0 0

cat > "${st}/persistence.conf" <<'EOF'
/etc/dconf union
/usr/share/backgrounds union
/usr/share/icons/hicolor union
/usr/share/pixmaps union
/usr/share/gnome-shell/extensions union
/var/lib/AccountsService union
EOF

chown -R root:root "${st}"
chmod 0600 "${st}/var/lib/AccountsService/users/void"

# A partitioned disk (GPT, one partition labelled "persistence"), the layout
# live-boot documents for persistence volumes.
rm -f "${out}"
truncate -s 512M "${out}"
parted -s "${out}" mklabel gpt mkpart persistence ext4 1MiB 100%
loop=$(losetup -fP --show "${out}")
trap 'losetup -d "${loop}" 2>/dev/null || true; rm -rf "${st}"' EXIT
mkfs.ext4 -q -F -L persistence -d "${st}" "${loop}p1"
losetup -d "${loop}"
trap 'rm -rf "${st}"' EXIT
echo "make-design-overlay: ${out} ($(du -sh "${st}" | cut -f1) of design files)"
