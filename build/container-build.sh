#!/bin/sh
# Build VOID OS inside a Debian trixie container (Podman or Docker).
#
# live-build needs to mount /proc, create device nodes and chroot, so the
# container runs --privileged. Only run this on a machine you control.
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
IMAGE=void-os-builder:trixie

if command -v podman >/dev/null 2>&1; then
	engine=podman
elif command -v docker >/dev/null 2>&1; then
	engine=docker
else
	echo "container-build.sh: install Podman or Docker first (see BUILD.md)" >&2
	exit 1
fi

"${engine}" build -t "${IMAGE}" -f "${REPO}/build/Containerfile" "${REPO}/build"

"${engine}" run --rm --privileged \
	-v "${REPO}:/src" -w /src \
	-e VOID_VERSION -e VOID_CHANNEL -e VOID_SKIP_TOR_BROWSER -e VOID_MIRROR -e GITHUB_ACTIONS \
	-e VOID_OUTPUT_UID="$(id -u)" -e VOID_OUTPUT_GID="$(id -g)" \
	"${IMAGE}" sh build/build.sh
