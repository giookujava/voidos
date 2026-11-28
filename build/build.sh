#!/bin/sh
# Build the VOID OS ISO.
#
# Runs as root on Debian trixie (natively, in WSL2, or in the container from
# build/Containerfile via build/container-build.sh). See BUILD.md.
#
# Environment:
#   VOID_VERSION            release version (default: 0.1.0-experimental)
#   VOID_CHANNEL            experimental | stable (default: experimental)
#   VOID_SKIP_TOR_BROWSER=1 build without Tor Browser (offline/dev builds only)
#   VOID_MIRROR             Debian mirror for the build (default deb.debian.org)
#   VOID_OUTPUT_UID/GID     chown release artefacts to this user (container builds)
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK="${REPO}/build/work"
CACHE="${REPO}/build/cache"
OUT="${REPO}/releases"

: "${VOID_VERSION:=0.1.0-experimental}"
: "${VOID_CHANNEL:=experimental}"
: "${VOID_DEBIAN_SUITE:=trixie}"
export VOID_VERSION VOID_CHANNEL VOID_DEBIAN_SUITE

# Module overlay order. Later modules may override files from earlier ones.
MODULES="config/live-build kernel security network storage desktop branding applications"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'build.sh: ERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "must run as root (live-build needs it)"
command -v lb >/dev/null || die "live-build is not installed (apt install live-build)"
grep -q "VERSION_CODENAME=${VOID_DEBIAN_SUITE}" /etc/os-release 2>/dev/null ||
	echo "build.sh: warning: build host is not Debian ${VOID_DEBIAN_SUITE}; use build/container-build.sh for reproducible results" >&2

# --------------------------------------------------------------------------- gates
log "Running unit tests (a failing test stops the build)"
python3 -I -m unittest discover -s "${REPO}/tests/unit" -t "${REPO}/tests/unit"

log "Running static checks"
sh "${REPO}/tests/static/run-static-checks.sh"

# --------------------------------------------------------------------------- work tree
log "Assembling live-build tree in ${WORK}"
if [ -d "${WORK}" ]; then
	(cd "${WORK}" && lb clean --purge >/dev/null 2>&1) || true
	rm -rf "${WORK}"
fi
mkdir -p "${WORK}" "${CACHE}" "${OUT}"
cp -R "${REPO}/config/auto" "${WORK}/auto"
chmod 0755 "${WORK}"/auto/*

# Kernel command line from kernel/cmdline.conf (comments and blank lines removed).
VOID_BOOTAPPEND=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "${REPO}/kernel/cmdline.conf" | tr -s '[:space:]' ' ' | sed 's/ $//')
export VOID_BOOTAPPEND
echo "kernel command line: ${VOID_BOOTAPPEND}"

(cd "${WORK}" && lb config)

# Persist package downloads between builds.
if [ -d "${CACHE}/live-build" ]; then
	cp -R "${CACHE}/live-build" "${WORK}/cache"
fi

# Stock grub templates first, then the VOID OS overlay (config/live-build/bootloaders).
mkdir -p "${WORK}/config/bootloaders"
cp -R /usr/share/live/build/bootloaders/grub-pc "${WORK}/config/bootloaders/grub-pc"

for module in ${MODULES}; do
	src="${REPO}/${module}"
	for part in package-lists hooks includes.chroot includes.binary bootloaders; do
		if [ -d "${src}/${part}" ]; then
			mkdir -p "${WORK}/config/${part}"
			cp -R "${src}/${part}/." "${WORK}/config/${part}/"
		fi
	done
done
find "${WORK}/config/hooks" -type f -name '*.hook.*' -exec chmod 0755 {} +

# Design assets: render SVG sources to PNG at build time so the wallpaper,
# icons and avatar do not depend on an SVG loader at runtime.
log "Rendering design assets (SVG -> PNG)"
command -v rsvg-convert >/dev/null || die "rsvg-convert missing (librsvg2-bin; see build/Containerfile)"
inc="${WORK}/config/includes.chroot"
rsvg-convert -w 3840 -h 2160 -o "${inc}/usr/share/backgrounds/void-os/void-os-dark.png" \
	"${inc}/usr/share/backgrounds/void-os/void-os-dark.svg"
for size in 48 64 128 256; do
	mkdir -p "${inc}/usr/share/icons/hicolor/${size}x${size}/apps"
	for svg in "${inc}"/usr/share/icons/hicolor/scalable/apps/*.svg; do
		rsvg-convert -w "${size}" -h "${size}" -o \
			"${inc}/usr/share/icons/hicolor/${size}x${size}/apps/$(basename "${svg%.svg}").png" "${svg}"
	done
done
# User avatar (replaces Debian's default face on the lock screen).
mkdir -p "${inc}/var/lib/AccountsService/icons" "${inc}/var/lib/AccountsService/users"
rsvg-convert -w 256 -h 256 -o "${inc}/var/lib/AccountsService/icons/void" "${REPO}/branding/logo/void-os-avatar.svg"
printf '[User]\nIcon=/var/lib/AccountsService/icons/void\nSystemAccount=false\n' \
	> "${inc}/var/lib/AccountsService/users/void"

# Documentation inside the image.
mkdir -p "${WORK}/config/includes.chroot/usr/share/doc/void-os"
for doc in README.md ARCHITECTURE.md SECURITY.md THREAT-MODEL.md CHANGELOG.md LICENSE; do
	cp "${REPO}/${doc}" "${WORK}/config/includes.chroot/usr/share/doc/void-os/"
done
# In-system leak tests (run manually as the session user, see TESTING.md).
mkdir -p "${WORK}/config/includes.chroot/usr/share/doc/void-os/tests"
cp "${REPO}/tests/security/in-vm-leak-test.sh" "${WORK}/config/includes.chroot/usr/share/doc/void-os/tests/"

# --------------------------------------------------------------------------- Tor Browser
TB_VERSION="not included"
if [ "${VOID_SKIP_TOR_BROWSER:-0}" = "1" ]; then
	echo "build.sh: WARNING: building WITHOUT Tor Browser (VOID_SKIP_TOR_BROWSER=1)" >&2
else
	log "Fetching and verifying the official Tor Browser"
	sh "${REPO}/scripts/fetch-tor-browser.sh" "${CACHE}/tor-browser" "${WORK}/config/includes.chroot/opt"
	TB_VERSION=$(sed -n 's/^TB_VERSION=//p' "${CACHE}/tor-browser/tor-browser.meta")
fi

# --------------------------------------------------------------------------- release metadata
BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
GIT_COMMIT=$(git -C "${REPO}" rev-parse --short HEAD 2>/dev/null || echo unknown)
cat > "${WORK}/config/includes.chroot/etc/void-release" <<EOF
VOID_NAME="VOID OS"
VOID_VERSION="${VOID_VERSION}"
VOID_CHANNEL="${VOID_CHANNEL}"
VOID_BUILD_DATE="${BUILD_DATE}"
VOID_DEBIAN_SUITE="${VOID_DEBIAN_SUITE}"
VOID_GIT_COMMIT="${GIT_COMMIT}"
VOID_TOR_BROWSER_VERSION="${TB_VERSION}"
EOF

# --------------------------------------------------------------------------- build
log "Running live-build (this takes a while)"
(cd "${WORK}" && lb build)

iso=$(ls "${WORK}"/*.iso | head -n 1)
[ -f "${iso}" ] || die "no ISO produced"

log "Post-build verification"
# 1. No unsubstituted bootloader placeholders (comment lines are ignored).
leftover=$(grep -nE '@[A-Z_]+@' "${WORK}/binary/boot/grub/grub.cfg" | grep -vE '^[0-9]+:[[:space:]]*#' || true)
if [ -n "${leftover}" ]; then
	printf '%s\n' "${leftover}" >&2
	die "unsubstituted placeholders in grub.cfg"
fi
# 2. Things that must never be in the image.
for forbidden in sudo openssh-server avahi-daemon cups; do
	if chroot "${WORK}/chroot" dpkg-query -W -f='${Status}' "${forbidden}" 2>/dev/null | grep -q 'install ok installed'; then
		die "forbidden package in image: ${forbidden}"
	fi
done
# 3. Things that must be in the image (security fixes SR-01, SR-06).
for required in intel-microcode amd64-microcode zenity nftables tor apparmor cryptsetup-initramfs; do
	chroot "${WORK}/chroot" dpkg-query -W -f='${Status}' "${required}" 2>/dev/null | grep -q 'install ok installed' ||
		die "required package missing from image: ${required}"
done
for unit in nftables.service tor.service void-resolv.service void-session-token.service void-status.timer apparmor.service; do
	chroot "${WORK}/chroot" systemctl is-enabled "${unit}" >/dev/null 2>&1 ||
		die "unit not enabled in image: ${unit}"
done
# 3b. setuid/setgid inventory (published with every build; review changes).
suid=$(cd "${WORK}/chroot" && find . -xdev -type f \( -perm -4000 -o -perm -2000 \) -printf '%m %u %p\n' 2>/dev/null | sed 's#\./#/#' | sort)
printf '%s\n' "${suid}" > "${WORK}/setuid-inventory.txt"
echo "setuid/setgid programs in the image:"; printf '%s\n' "${suid}"
if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
	echo "::notice title=setuid/setgid inventory ($(printf '%s\n' "${suid}" | grep -c .) files)::$(printf '%s\n' "${suid}" | tr '\n' ';')"
fi
if printf '%s\n' "${suid}" | grep -qE ' /usr/bin/(sudo|doas|pkexec)$'; then
	die "sudo/doas/pkexec must not be setuid in the image"
fi
# 4. Tor Browser must be able to load all its libraries (catches missing
#    runtime dependencies, which --apt-recommends false makes likely).
if [ -d "${WORK}/chroot/opt/tor-browser/Browser" ]; then
	missing=$(chroot "${WORK}/chroot" sh -c '
		cd /opt/tor-browser/Browser || exit 1
		for f in firefox.real firefox libxul.so; do
			[ -f "$f" ] || continue
			head -c 4 "$f" | grep -q "ELF" || continue
			LD_LIBRARY_PATH=/opt/tor-browser/Browser ldd "$f"
		done' 2>&1 | grep 'not found' | sort -u || true)
	if [ -n "${missing}" ]; then
		printf '%s\n' "${missing}" >&2
		die "Tor Browser has unresolved shared libraries (add the Debian packages that provide them)"
	fi
	echo "Tor Browser: all shared libraries resolve"
fi

# --------------------------------------------------------------------------- artefacts
name="void-os-${VOID_VERSION}-amd64"
dest="${OUT}/${VOID_VERSION}"
mkdir -p "${dest}"
mv "${iso}" "${dest}/${name}.iso"
cp "${WORK}"/chroot.packages.live "${dest}/${name}.packages" 2>/dev/null || true
python3 -I "${REPO}/scripts/generate-sbom.py" "${WORK}/chroot/var/lib/dpkg/status" \
	"${WORK}/config/includes.chroot/etc/void-release" "${dest}/${name}.cdx.json" \
	"${CACHE}/tor-browser/tor-browser.meta"
log "Dependency vulnerability scan (Debian Security Tracker)"
tracker="${CACHE}/debian-security-tracker.json"
if curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "${tracker}" \
	https://security-tracker.debian.org/tracker/data/json; then
	if python3 -I "${REPO}/scripts/check-vulnerabilities.py" "${WORK}/chroot/var/lib/dpkg/status" \
		"${tracker}" "${VOID_DEBIAN_SUITE}" "${dest}/${name}.vulnerabilities.md"; then
		:
	else
		# Not fatal for experimental builds, but a release requires zero
		# "fix available but not in the image" entries (SECURITY.md).
		echo "build.sh: WARNING: security fixes exist that are not in this image; see ${name}.vulnerabilities.md" >&2
	fi
else
	echo "build.sh: WARNING: could not download the Debian Security Tracker data; vulnerability scan NOT performed" >&2
	echo "Vulnerability scan not performed: tracker data unavailable at build time." > "${dest}/${name}.vulnerabilities.md"
fi

(cd "${dest}" && sha256sum "${name}.iso" "${name}.cdx.json" > SHA256SUMS)
cp "${WORK}/config/includes.chroot/etc/void-release" "${dest}/void-release"

# Keep the package cache for the next build.
rm -rf "${CACHE}/live-build"
[ -d "${WORK}/cache" ] && cp -R "${WORK}/cache" "${CACHE}/live-build"

if [ -n "${VOID_OUTPUT_UID:-}" ]; then
	chown -R "${VOID_OUTPUT_UID}:${VOID_OUTPUT_GID:-${VOID_OUTPUT_UID}}" "${OUT}" "${REPO}/build/logs" 2>/dev/null || true
fi

log "Done"
cat "${dest}/SHA256SUMS"
echo "ISO: ${dest}/${name}.iso"
echo "This is an EXPERIMENTAL, unaudited build. See SECURITY.md."
