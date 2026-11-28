#!/bin/sh
# Download the official Tor Browser (Linux x86_64), verify its OpenPGP
# signature against the pinned Tor Browser Developers signing key, and extract
# it to <dest-dir>/tor-browser.
#
# Usage: scripts/fetch-tor-browser.sh <cache-dir> <dest-dir>
#
# Trust: the signing key is fetched through WKD (as documented by the Tor
# Project: https://support.torproject.org/tbb/how-to-verify-signature/) and
# accepted ONLY if its primary fingerprint equals TB_KEY_FPR below. A
# signature that is not made by that key aborts the build.
set -eu

TB_KEY_FPR="EF6E286DDA85EA2A4BA7DE684E2C6E8793298290"
TB_KEY_UID="torbrowser@torproject.org"
INDEX_URL="https://aus1.torproject.org/torbrowser/update_3/release/downloads.json"

cache=${1:?usage: fetch-tor-browser.sh <cache-dir> <dest-dir>}
dest=${2:?usage: fetch-tor-browser.sh <cache-dir> <dest-dir>}
mkdir -p "${cache}" "${dest}"

fetch() {
	curl --proto '=https' --tlsv1.2 --fail --silent --show-error --location \
		--retry 3 --output "$2" "$1"
}

echo "fetch-tor-browser: reading release index"
fetch "${INDEX_URL}" "${cache}/downloads.json"

# Extract version, tarball URL and signature URL for linux-x86_64.
TB_VERSION=""; TB_URL=""; TB_SIG_URL=""
min_version=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "$(dirname "$0")/tor-browser-min-version" | head -n 1)
eval "$(python3 -I - "${cache}/downloads.json" "${min_version}" <<'PY'
import json, re, sys, urllib.parse
data = json.load(open(sys.argv[1]))
minimum = sys.argv[2]
entry = data["downloads"]["linux-x86_64"]["ALL"]
version, binary, sig = data["version"], entry["binary"], entry["sig"]
for url in (binary, sig):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in ("dist.torproject.org", "archive.torproject.org"):
        sys.exit(f"unexpected download URL: {url}")
if not re.fullmatch(r"[0-9]+(\.[0-9]+)*", version):
    sys.exit(f"unexpected version string: {version}")
# Rollback protection: a valid signature does not prove the release is
# current. Refuse anything older than the pinned minimum version.
def key(v):
    return [int(x) for x in v.split(".")]
if key(version) < key(minimum):
    sys.exit(f"Tor Browser {version} is older than the minimum {minimum} (rollback?)")
# The tarball name must carry the same version as the index.
if f"-{version}.tar.xz" not in binary or not sig.startswith(binary):
    sys.exit(f"download URL does not match version {version}: {binary}")
print(f"TB_VERSION='{version}'")
print(f"TB_URL='{binary}'")
print(f"TB_SIG_URL='{sig}'")
PY
)"
: "${TB_VERSION:?could not parse the Tor Browser release index}"

tarball="${cache}/$(basename "${TB_URL}")"
signature="${tarball}.asc"
echo "fetch-tor-browser: Tor Browser ${TB_VERSION}"
[ -s "${tarball}" ] || fetch "${TB_URL}" "${tarball}"
fetch "${TB_SIG_URL}" "${signature}"

GNUPGHOME=$(mktemp -d)
export GNUPGHOME
trap 'rm -rf "${GNUPGHOME}"' EXIT

gpg --batch --quiet --auto-key-locate nodefault,wkd --locate-keys "${TB_KEY_UID}" >/dev/null
fpr=$(gpg --batch --with-colons --fingerprint "${TB_KEY_UID}" | awk -F: '$1 == "fpr" { print $10; exit }')
if [ "${fpr}" != "${TB_KEY_FPR}" ]; then
	echo "fetch-tor-browser: signing key fingerprint mismatch (${fpr})" >&2
	exit 1
fi

# VALIDSIG's last field is the fingerprint of the primary key that made the
# signature (a subkey may have signed).
status=$(gpg --batch --status-fd 1 --verify "${signature}" "${tarball}" 2>/dev/null || true)
# Reject expired, revoked, bad or unverifiable signatures outright.
if printf '%s\n' "${status}" | grep -Eq '^\[GNUPG:\] (EXPSIG|EXPKEYSIG|REVKEYSIG|BADSIG|ERRSIG|NO_PUBKEY) '; then
	echo "fetch-tor-browser: SIGNATURE REJECTED:" >&2
	printf '%s\n' "${status}" | grep -E '^\[GNUPG:\] (EXPSIG|EXPKEYSIG|REVKEYSIG|BADSIG|ERRSIG|NO_PUBKEY) ' >&2
	exit 1
fi
if ! printf '%s\n' "${status}" | grep -Eq '^\[GNUPG:\] GOODSIG ' ||
	! printf '%s\n' "${status}" | grep -Eq "^\[GNUPG:\] VALIDSIG .* ${TB_KEY_FPR}\$"; then
	echo "fetch-tor-browser: SIGNATURE VERIFICATION FAILED for ${tarball}" >&2
	exit 1
fi
echo "fetch-tor-browser: signature OK (primary key ${TB_KEY_FPR})"

rm -rf "${dest}/tor-browser"
tar -xJf "${tarball}" -C "${dest}"
[ -d "${dest}/tor-browser/Browser" ] || { echo "fetch-tor-browser: unexpected archive layout" >&2; exit 1; }

sha256=$(sha256sum "${tarball}" | cut -d' ' -f1)
cat > "${cache}/tor-browser.meta" <<EOF
TB_VERSION=${TB_VERSION}
TB_URL=${TB_URL}
TB_SHA256=${sha256}
TB_SIGNING_KEY=${TB_KEY_FPR}
EOF
echo "fetch-tor-browser: extracted to ${dest}/tor-browser"
