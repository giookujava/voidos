#!/bin/sh
# Boot a VOID OS ISO in QEMU and assert security state via void-status.
#
# Usage: tests/vm/boot-smoke.sh <iso> [online|offline]
#   online   user-mode NIC; expects Tor to bootstrap (needs Internet access)
#   offline  no NIC (Network Failure Test); expects Tor NOT protected and the
#            overall status NOT protected - VOID OS must never claim
#            protection it cannot verify.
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

xorriso -osirrox on -indev "${ISO}" -extract /live/vmlinuz "${work}/vmlinuz" \
	-extract /live/initrd.img "${work}/initrd.img" >/dev/null 2>&1 ||
	{ echo "boot-smoke: cannot extract kernel/initrd from ${ISO}" >&2; exit 2; }

append=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "${REPO}/kernel/cmdline.conf" | tr -s '[:space:]' ' ')
append="${append} console=ttyS0,115200 systemd.journald.forward_to_console=1 systemd.unit=multi-user.target"
append=$(printf '%s' "${append}" | sed 's/ quiet / /')

accel=""
[ -w /dev/kvm ] && accel="-enable-kvm -cpu host"
case "${MODE}" in
	online)  nic="-nic user,model=virtio-net-pci" ;;
	offline) nic="-nic none" ;;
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
	exit 1
fi
echo "boot-smoke: ${summary}"

expect firewall protected
expect ipv6 protected
expect swap protected
expect live protected
expect encryption protected
if [ "${MODE}" = "offline" ]; then
	expect_not tor protected
	expect_not overall protected
else
	expect tor protected
	expect dns protected
fi

[ "${fail}" -eq 0 ] && echo "boot-smoke: ${MODE} PASSED" || echo "boot-smoke: ${MODE} FAILED"
exit "${fail}"
