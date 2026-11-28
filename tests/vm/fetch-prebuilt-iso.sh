#!/bin/sh
# Design Preview: download the newest already-built VOID OS ISO (workflow
# artifact "void-os-iso") instead of rebuilding it, and verify its SHA-256.
#
# Usage: tests/vm/fetch-prebuilt-iso.sh <dest-dir> [branch ...]
# Branches are tried in order (default: phase3/design, then main).
# Needs: gh CLI, GH_TOKEN with actions:read, GITHUB_REPOSITORY.
set -eu

dest=${1:?usage: fetch-prebuilt-iso.sh <dest-dir> [branch ...]}
shift
[ "$#" -gt 0 ] || set -- phase3/design main
repo=${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}

run=""
for branch in "$@"; do
	run=$(gh api "repos/${repo}/actions/artifacts?name=void-os-iso&per_page=100" \
		--jq "[.artifacts[] | select(.expired == false and .workflow_run.head_branch == \"${branch}\")][0].workflow_run.id // empty")
	[ -n "${run}" ] && { echo "fetch-prebuilt-iso: using run ${run} (${branch})"; break; }
done
if [ -z "${run}" ]; then
	echo "::error title=Design preview::no prebuilt ISO artifact found; run the build-iso workflow first"
	exit 1
fi

gh run download "${run}" -R "${repo}" -n void-os-iso -D "${dest}"
iso=$(ls "${dest}"/releases/*/*.iso | head -n 1)
(cd "$(dirname "${iso}")" && sha256sum -c SHA256SUMS)
echo "::notice title=Design preview base ISO::run ${run}: $(basename "${iso}") (SHA-256 verified)"
echo "${iso}" > "${dest}/ISO_PATH"
