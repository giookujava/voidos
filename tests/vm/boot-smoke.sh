#!/bin/sh
# Boot a VOID OS ISO in QEMU and assert security state via void-status.
#
# Usage: tests/vm/boot-smoke.sh <iso> [online|offline|desktop]
#   online   user-mode NIC; expects Tor to bootstrap (needs Internet access)
#   offline  no NIC (Network Failure Test); expects Tor NOT protected and the
#            overall status NOT protected - VOID OS must never claim
#            protection it cannot verify.
#   desktop  real default target: GDM autologin -> GNOME Shell must start
#
# The kernel command line comes from kernel/cmdline.conf (the same source as
# the boot menu) plus serial-console options, so the test boots what users
# boot. void-status writes one summary line per minute to the journal, which
# is forwarded to the serial console and parsed here.
#
# Requires: qemu-system-x86_64, xorriso. KVM strongly recommended.
set -eu

ISO=${1:?usage: boot-smoke.sh <iso> [online|offline]}
MODE=${2:-online}
TIMEOUT=${VOID_TEST_TIMEOUT:-900}
REPO=$(cd "$(dirname "$0")/../.." && pwd)

work=$(mktemp -d)
qpid=""
cleanup() { [ -n "${qpid}" ] && kill "${qpid}" 2>/dev/null; rm -rf "${work}"; }
trap cleanup EXIT INT TERM

die() { # message, exit status — also a GitHub annotation in CI
	echo "boot-smoke: $1" >&2
	[ "${GITHUB_ACTIONS:-}" = "true" ] && echo "::error title=boot-smoke ${MODE}::$1"
	exit "$2"
}

# live-build may name the kernel/initrd with the kernel version
# (live/vmlinuz-6.12…-amd64); find the real paths inside the ISO.
listing=$(xorriso -indev "${ISO}" -find /live -type f 2>/dev/null | tr -d "'") ||
	die "cannot read ${ISO} with xorriso" 2
kpath=$(printf '%s\n' "${listing}" | grep -E '^/live/vmlinuz' | head -n 1)
ipath=$(printf '%s\n' "${listing}" | grep -E '^/live/initrd' | head -n 1)
[ -n "${kpath}" ] && [ -n "${ipath}" ] ||
	die "no kernel/initrd under /live in the ISO; found: $(printf '%s' "${listing}" | tr '\n' ' ')" 2
echo "boot-smoke: kernel ${kpath}, initrd ${ipath}"
xorriso -osirrox on -indev "${ISO}" -extract "${kpath}" "${work}/vmlinuz" \
	-extract "${ipath}" "${work}/initrd.img" >/dev/null 2>&1 ||
	die "cannot extract ${kpath} / ${ipath} from ${ISO}" 2

append=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "${REPO}/kernel/cmdline.conf" | tr -s '[:space:]' ' ')
append="${append} console=ttyS0,115200 systemd.journald.forward_to_console=1"
# online/offline stop at multi-user.target; desktop boots the real default
# (graphical.target: GDM autologin -> GNOME Shell).
[ "${MODE}" = "desktop" ] || append="${append} systemd.unit=multi-user.target"
append=$(printf '%s' "${append}" | sed 's/ quiet / /')

accel=""
[ -w /dev/kvm ] && accel="-enable-kvm -cpu host"
case "${MODE}" in
	online)  nic="-nic user,model=virtio-net-pci" ;;
	offline) nic="-nic none" ;;
	desktop) nic="-nic user,model=virtio-net-pci -vga std" ;;
	*) echo "boot-smoke: unknown mode ${MODE}" >&2; exit 2 ;;
esac

log="${work}/serial.log"
# shellcheck disable=SC2086
qemu-system-x86_64 ${accel} -m 4096 -smp 2 -display none \
	-cdrom "${ISO}" -kernel "${work}/vmlinuz" -initrd "${work}/initrd.img" \
	-append "${append}" ${nic} -serial "file:${log}" &
qpid=$!

echo "boot-smoke: booting (${MODE}), timeout ${TIMEOUT}s"
deadline=$(( $(date +%s) + TIMEOUT ))
summary=""
while [ "$(date +%s)" -lt "${deadline}" ]; do
	sleep 10
	kill -0 "${qpid}" 2>/dev/null || { echo "boot-smoke: QEMU exited early" >&2; break; }
	summary=$(grep -o 'void-status: overall=.*' "${log}" 2>/dev/null | tail -n 1 || true)
	[ -z "${summary}" ] && continue
	if [ "${MODE}" = "offline" ]; then
		# Give Tor time to fail; two reports are enough.
		[ "$(grep -c 'void-status: overall=' "${log}")" -ge 2 ] && break
	elif [ "${MODE}" = "desktop" ]; then
		grep -aq 'GNOME Shell started' "${log}" && break
	else
		printf '%s' "${summary}" | grep -q 'tor=protected' && break
	fi
done

state() { printf '%s\n' "${summary}" | tr ' ' '\n' | sed -n "s/^$1=//p"; }

fail=0
expect() { # id expected
	actual=$(state "$1")
	if [ "${actual}" = "$2" ]; then echo "PASS   $1=${actual}"; else echo "FAILED $1=${actual:-missing} (expected $2)"; fail=1; fi
}
expect_not() {
	actual=$(state "$1")
	if [ -n "${actual}" ] && [ "${actual}" != "$2" ]; then echo "PASS   $1=${actual} (not $2)"; else echo "FAILED $1=${actual:-missing} (must not be $2)"; fail=1; fi
}

if [ -z "${summary}" ]; then
	echo "FAILED no void-status report on the serial console"
	tail -n 40 "${log}" 2>/dev/null || true
	if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
		tail -n 25 "${log}" 2>/dev/null | sed -e 's/\r//g' -e 's/\x1b\[[0-9;]*[A-Za-z]//g' | cut -c1-160 \
			| sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}' > "${work}/tail.txt"
		echo "::error title=boot-smoke ${MODE}: no void-status report (serial tail)::$(cat "${work}/tail.txt")"
	fi
	exit 1
fi
echo "boot-smoke: ${summary}"
# Publish the measured states (visible without log access).
[ "${GITHUB_ACTIONS:-}" = "true" ] && echo "::notice title=boot-smoke ${MODE} (void-status inside the VM)::${summary}"

expect firewall protected
expect ipv6 protected
expect swap protected
expect live protected
expect encryption protected
# SR-05 / SR-01: least privilege, and the default live password is gone
# (nobody has set a session password in an unattended VM, so: warning).
expect privileges protected
expect session_password warning
if [ "${MODE}" = "desktop" ]; then
	for evidence in 'Started gdm.service' 'session .* of user void' 'GNOME Shell started'; do
		if grep -aqE "${evidence}" "${log}"; then
			echo "PASS   desktop: ${evidence}"
		else
			echo "FAILED desktop: no '${evidence}' in the journal"; fail=1
		fi
	done
	shell_errors=$(grep -aE 'gnome-shell.*(Failed|failed|error|Error)' "${log}" | tr -d '\r' | cut -c1-160 | head -n 5 || true)
	[ -n "${shell_errors}" ] && printf 'INFO   gnome-shell messages:\n%s\n' "${shell_errors}"
elif [ "${MODE}" = "offline" ]; then
	expect_not tor protected
	expect_not overall protected
else
	expect tor protected
	expect dns protected
fi

if [ "${fail}" -eq 0 ]; then
	echo "boot-smoke: ${MODE} PASSED"
else
	echo "boot-smoke: ${MODE} FAILED"
	if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
		details=$( { grep -ao 'void-status-detail: [^[:cntrl:]]*' "${log}"; grep -a 'privileges' "${log}" | grep -v 'void-status: overall=' ; } | tr -d '\r' | sort -u | tail -n 12 | cut -c1-220 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
		echo "::error title=boot-smoke ${MODE} FAILED::${summary}%0A${details}"
	fi
fi
exit "${fail}"
