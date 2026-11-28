#!/bin/sh
# Boot the VOID OS ISO through the REAL firmware + bootloader chain and check
# its network behaviour from outside the VM.
#
# Usage: tests/vm/firmware-boot.sh <iso> bios|uefi|uefi-sb
#   bios     SeaBIOS -> GRUB (i386-pc) -> kernel
#   uefi     OVMF -> GRUB (EFI) -> kernel
#   uefi-sb  OVMF with Secure Boot and Microsoft keys -> shim -> GRUB -> kernel
#
# Unlike tests/vm/boot-smoke.sh (which passes the kernel directly), this boots
# from the ISO's own boot loader with the default (amnesic) menu entry.
# Evidence of a successful boot and the leak checks come from a pcap of the
# VM's NIC (tests/vm/pcap-leak-check.py): DHCP + Tor TCP must appear, and no
# DNS / IPv6 / non-DHCP UDP / ICMP / hardware MAC may appear.
#
# Requires: qemu-system-x86_64, python3; for UEFI the OVMF firmware files.
set -eu

ISO=${1:?usage: firmware-boot.sh <iso> bios|uefi|uefi-sb}
MODE=${2:?usage: firmware-boot.sh <iso> bios|uefi|uefi-sb}
WAIT=${VOID_TEST_WAIT:-420}
REPO=$(cd "$(dirname "$0")/../.." && pwd)
HWMAC=52:54:00:12:34:56

work=$(mktemp -d)
qpid=""
cleanup() { [ -n "${qpid}" ] && kill "${qpid}" 2>/dev/null; rm -rf "${work}"; }
trap cleanup EXIT INT TERM

ovmf() { # first existing file from the arguments
	for f in "$@"; do [ -f "${f}" ] && { echo "${f}"; return 0; }; done
	return 1
}

machine="-machine q35"
firmware=""
case "${MODE}" in
	bios) ;;
	uefi)
		code=$(ovmf /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd) ||
			{ echo "SKIPPED uefi: OVMF firmware not installed"; exit 77; }
		vars=$(ovmf /usr/share/OVMF/OVMF_VARS_4M.fd /usr/share/OVMF/OVMF_VARS.fd)
		cp "${vars}" "${work}/vars.fd"
		firmware="-drive if=pflash,format=raw,readonly=on,file=${code} -drive if=pflash,format=raw,file=${work}/vars.fd"
		;;
	uefi-sb)
		code=$(ovmf /usr/share/OVMF/OVMF_CODE_4M.secboot.fd /usr/share/OVMF/OVMF_CODE.secboot.fd) ||
			{ echo "SKIPPED uefi-sb: Secure Boot OVMF not installed"; exit 77; }
		vars=$(ovmf /usr/share/OVMF/OVMF_VARS_4M.ms.fd /usr/share/OVMF/OVMF_VARS.ms.fd) ||
			{ echo "SKIPPED uefi-sb: OVMF variables with Microsoft keys not installed"; exit 77; }
		cp "${vars}" "${work}/vars.fd"
		machine="-machine q35,smm=on -global driver=cfi.pflash01,property=secure,value=on"
		firmware="-drive if=pflash,format=raw,unit=0,readonly=on,file=${code} -drive if=pflash,format=raw,unit=1,file=${work}/vars.fd"
		;;
	*) echo "firmware-boot: unknown mode ${MODE}" >&2; exit 2 ;;
esac

accel=""
[ -w /dev/kvm ] && accel="-enable-kvm -cpu host"

# Press Enter in the boot menu (default entry = amnesic live) in case the
# menu has no timeout; later key presses are harmless.
{
	for t in 25 20 20; do sleep "${t}"; echo "sendkey ret"; done
	sleep "${WAIT}"
	echo "quit"
} | {
	# shellcheck disable=SC2086
	qemu-system-x86_64 ${machine} ${accel} -m 4096 -smp 2 ${firmware} \
		-cdrom "${ISO}" -boot d -display none -vga std \
		-netdev user,id=n0 -device virtio-net-pci,netdev=n0,mac=${HWMAC} \
		-object filter-dump,id=d0,netdev=n0,file="${work}/net.pcap" \
		-monitor stdio -serial "file:${work}/serial.log" >/dev/null
} &
qpid=$!
echo "firmware-boot: ${MODE}: booting, capturing network for ~$((WAIT + 65)) s"
wait "${qpid}" || true
qpid=""

annotate() { # level title text — GitHub annotation (readable without log access)
	[ "${GITHUB_ACTIONS:-}" = "true" ] || return 0
	printf '%s' "$3" | cut -c1-200 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}' > "${work}/ann.txt"
	echo "::$1 title=$2::$(cat "${work}/ann.txt")"
}

if [ ! -s "${work}/net.pcap" ]; then
	echo "FAILED  ${MODE}: no network capture (VM did not start?)"
	annotate error "firmware-boot ${MODE} FAILED" "no network capture (VM did not start?)"
	exit 1
fi
echo "firmware-boot: ${MODE}: external network checks"
rc=0
out=$(python3 -I "${REPO}/tests/vm/pcap-leak-check.py" "${work}/net.pcap" "${HWMAC}") || rc=$?
printf '%s\n' "${out}"
if [ "${rc}" -eq 0 ]; then
	echo "firmware-boot: ${MODE} PASSED"
	annotate notice "firmware-boot ${MODE} PASSED" "$(printf '%s\n' "${out}" | head -n 12)"
else
	echo "firmware-boot: ${MODE} FAILED"
	annotate error "firmware-boot ${MODE} FAILED" "$(printf '%s\n' "${out}" | head -n 12)"
	exit 1
fi
