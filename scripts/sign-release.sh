#!/bin/sh
# Sign a VOID OS release directory.
#
# Usage: VOID_SIGNING_KEY=<fingerprint> scripts/sign-release.sh releases/<version>
#
# The private key is never stored in this repository. It must live in the
# release manager's own GnuPG keyring (ideally on a hardware token).
set -eu

dir=${1:?usage: sign-release.sh <release-dir>}
key=${VOID_SIGNING_KEY:?set VOID_SIGNING_KEY to the release signing key fingerprint}

cd "${dir}"
ls ./*.iso >/dev/null 2>&1 || { echo "sign-release: no ISO in ${dir}" >&2; exit 1; }

sha256sum ./*.iso ./*.cdx.json > SHA256SUMS
gpg --batch --yes --local-user "${key}" --armor --detach-sign --output SHA256SUMS.asc SHA256SUMS
for iso in ./*.iso; do
	gpg --batch --yes --local-user "${key}" --armor --detach-sign --output "${iso}.asc" "${iso}"
done

gpg --batch --verify SHA256SUMS.asc SHA256SUMS
echo "sign-release: signed with ${key}"
