#!/bin/sh
# VOID OS static checks. Run from the repository root:
#   sh tests/static/run-static-checks.sh
# Checks that need tools which are missing are reported as SKIPPED (never as
# passed). Any FAILED check makes the script exit non-zero.
set -u

REPO=$(cd "$(dirname "$0")/../.." && pwd)
cd "${REPO}" || exit 1

pass=0; fail=0; skip=0
ok()   { pass=$((pass + 1)); printf 'PASS    %s\n' "$1"; }
bad()  {
	fail=$((fail + 1)); printf 'FAILED  %s\n' "$1"
	# In GitHub Actions also emit an annotation (visible without log access).
	[ "${GITHUB_ACTIONS:-}" = "true" ] && printf '::error title=static check::%s\n' "$1"
	return 0
}
skip() { skip=$((skip + 1)); printf 'SKIPPED %s (%s)\n' "$1" "$2"; }

# All POSIX shell scripts in the repository (by shebang).
shell_files=$(grep -rlE '^#!/bin/(ba)?sh' --exclude-dir=.git --exclude-dir=work --exclude-dir=cache . | sort)

# 1. Shell syntax
syntax_ok=1
for f in ${shell_files}; do
	if ! sh -n "${f}"; then bad "sh -n ${f}"; syntax_ok=0; fi
done
[ "${syntax_ok}" -eq 1 ] && ok "shell syntax ($(echo "${shell_files}" | wc -w) files)"

# 2. ShellCheck
if command -v shellcheck >/dev/null 2>&1; then
	sc_out=$(mktemp)
	# shellcheck disable=SC2086
	if shellcheck -s sh -S warning -f gcc ${shell_files} > "${sc_out}"; then
		ok "shellcheck"
	else
		cat "${sc_out}"
		if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
			# file:line:col: level: message [SCxxxx] -> GitHub annotation
			sed -E 's#^\./([^:]+):([0-9]+):([0-9]+): [a-z]+: (.*)$#::error file=\1,line=\2,col=\3,title=shellcheck::\4#' "${sc_out}"
		fi
		bad "shellcheck ($(wc -l < "${sc_out}") finding(s))"
	fi
	rm -f "${sc_out}"
else
	skip "shellcheck" "shellcheck not installed"
fi

# 3. Python byte-compilation
if python3 -c 'pass' >/dev/null 2>&1; then
	py_files=$(find applications scripts tests \( -name '*.py' -o -name 'void-status' \) -type f | sort)
	# compile() only parses; nothing is written to disk.
	# shellcheck disable=SC2086
	if python3 -I -c 'import sys
for f in sys.argv[1:]:
    compile(open(f, encoding="utf-8").read(), f, "exec")' ${py_files}; then
		ok "python compile"
	else
		bad "python compile"
	fi
else
	skip "python compile" "python3 not installed"
fi

# 4. nftables ruleset syntax (check mode, nothing is applied)
if command -v nft >/dev/null 2>&1 && [ "$(id -u)" -eq 0 ]; then
	if getent passwd debian-tor >/dev/null; then
		if nft -c -f network/includes.chroot/etc/nftables.conf; then ok "nft -c nftables.conf"; else bad "nft -c nftables.conf"; fi
	else
		skip "nft -c nftables.conf" "user debian-tor missing (install tor)"
	fi
else
	skip "nft -c nftables.conf" "needs nft and root"
fi

# 5. torrc
if command -v tor >/dev/null 2>&1; then
	# Validate VOID OS's torrc on its own (Debian's service defaults are
	# exercised by the VM boot test, where tor really starts).
	tmpdata=$(mktemp -d)
	if tor --verify-config --defaults-torrc /dev/null -f network/includes.chroot/etc/tor/torrc \
		DataDirectory "${tmpdata}" >/dev/null; then
		ok "tor --verify-config"
	else
		bad "tor --verify-config"
	fi
	rm -rf "${tmpdata}"
else
	skip "tor --verify-config" "tor not installed"
fi

# 6. dconf keyfiles
if command -v dconf >/dev/null 2>&1; then
	out=$(mktemp)
	if dconf compile "${out}" desktop/includes.chroot/etc/dconf/db/local.d; then ok "dconf compile"; else bad "dconf compile"; fi
	rm -f "${out}"
else
	skip "dconf compile" "dconf-cli not installed"
fi

# 7. No secrets in the repository
# (The pattern is assembled so that this script does not match itself.)
begin="-----BEGIN"
grep -rIlE --exclude-dir=.git --exclude-dir=work --exclude-dir=cache \
	-e "${begin} ([A-Z]+ )?PRIVATE KEY-----" -e "${begin} PGP PRIVATE KEY BLOCK-----" . > /tmp/void-keyscan.$$ 2>&1
rc=$?
if [ "${rc}" -eq 1 ]; then
	ok "no private keys in repository"
elif [ "${rc}" -eq 0 ]; then
	bad "private key material found: $(tr '\n' ' ' < /tmp/void-keyscan.$$)"
else
	bad "secret scan could not run: $(cat /tmp/void-keyscan.$$)"
fi
rm -f /tmp/void-keyscan.$$

# 8. No CRLF line endings in files executed on Linux
crlf=$(grep -rlI "$(printf '\r')" config kernel security network storage desktop branding applications scripts build tests 2>/dev/null || true)
if [ -n "${crlf}" ]; then bad "CRLF line endings: ${crlf}"; else ok "LF line endings"; fi

# 9. Every live-build hook has a shebang and 'set -e'
hooks_ok=1
for h in */hooks/normal/*.hook.chroot; do
	[ -f "${h}" ] || continue
	head -n 1 "${h}" | grep -q '^#!/bin/sh' || { bad "hook without /bin/sh shebang: ${h}"; hooks_ok=0; }
	grep -q '^set -e' "${h}" || { bad "hook without set -e: ${h}"; hooks_ok=0; }
done
[ "${hooks_ok}" -eq 1 ] && ok "hook conventions"

# 10. The amnesic default boot entry must not enable persistence
first_entry=$(awk '/^menuentry/{n++} n==1' config/live-build/bootloaders/grub-pc/grub.cfg)
if printf '%s' "${first_entry}" | grep -q 'persistence'; then
	bad "default boot entry enables persistence"
else
	ok "default boot entry is amnesic"
fi

# 11. Boot parameters that void-status verifies must really be on the command line
checks_py=applications/includes.chroot/usr/lib/void-status/void_status/checks.py
expected=$(sed -n '/^_EXPECTED_CMDLINE/,/)/p' "${checks_py}" | grep -o '"[^"]*"' | tr -d '"')
cmdline_params=$(sed -e 's/#.*//' kernel/cmdline.conf)
cmd_ok=1
for p in ${expected}; do
	printf '%s\n' ${cmdline_params} | grep -qx -- "${p}" || { bad "kernel/cmdline.conf lacks ${p} (checked by void-status)"; cmd_ok=0; }
done
[ -n "${expected}" ] || { bad "could not read _EXPECTED_CMDLINE from ${checks_py}"; cmd_ok=0; }
[ "${cmd_ok}" -eq 1 ] && ok "cmdline.conf matches void-status expectations"

# 12. VOID OS never adds setuid/setgid programs
if grep -rnE 'chmod[[:space:]]+(-[A-Za-z]+[[:space:]]+)*([ugoa]*\+[rwx]*s|[0-7]?[2467][0-7]{3})([[:space:]]|$)' \
	--include='*.hook.chroot' --include='*.sh' . ; then
	bad "setuid/setgid chmod found"
else
	ok "no setuid/setgid added"
fi

# 13. Every GitHub Action is pinned to a full commit SHA (supply chain, SR-10)
unpinned=$(grep -nE '^[[:space:]]*-?[[:space:]]*uses:' .github/workflows/*.yml |
	grep -vE 'uses:[[:space:]]*[^@[:space:]]+@[0-9a-f]{40}([[:space:]]|$)' || true)
if [ -n "${unpinned}" ]; then
	bad "GitHub Actions not pinned to a commit SHA: ${unpinned}"
else
	ok "GitHub Actions pinned to commit SHAs"
fi

# 14. The container base image is pinned by digest
if grep -qE '^ARG BASE=[^ ]+@sha256:[0-9a-f]{64}$' build/Containerfile; then
	ok "base image pinned by digest"
else
	bad "build/Containerfile base image not pinned by digest"
fi

printf '\nstatic checks: %d passed, %d failed, %d skipped\n' "${pass}" "${fail}" "${skip}"
[ "${fail}" -eq 0 ]
