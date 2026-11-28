#!/bin/sh
# Encrypted Persistent Storage test (LUKS2), run as root on the CI host.
#
# 1. Creates a test disk with a GPT partition, LUKS2-formats it with a random
#    test passphrase and creates ext4 labelled "persistence" + persistence.conf
#    and a marker file.
# 2. Boots the ISO's kernel with the persistence boot options of the boot menu
#    entry ("persistence persistence-encryption=luks"), answers the initramfs
#    passphrase prompt on the serial console.
# 3. Requires void-status to report persistence=protected (LUKS2) and
#    encryption=protected.
#
# The passphrase is a throw-away test value generated here; it is never logged.
set -eu

ISO=${1:?usage: persistence-test.sh <iso>}
TIMEOUT=${VOID_TEST_TIMEOUT:-900}
REPO=$(cd "$(dirname "$0")/../.." && pwd)
[ "$(id -u)" -eq 0 ] || { echo "persistence-test: must run as root" >&2; exit 2; }

work=$(mktemp -d)
loop=""
qpid=""
cleanup() {
	[ -n "${qpid}" ] && kill "${qpid}" 2>/dev/null || true
	cryptsetup close void-test-persistence 2>/dev/null || true
	[ -n "${loop}" ] && losetup -d "${loop}" 2>/dev/null || true
	rm -rf "${work}"
}
trap cleanup EXIT INT TERM

annotate() { [ "${GITHUB_ACTIONS:-}" = "true" ] && echo "::$1 title=$2::$3" || true; }

pass=$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c1-24)

# --- 1. test disk ---------------------------------------------------------------
truncate -s 1G "${work}/disk.img"
parted -s "${work}/disk.img" mklabel gpt mkpart primary 1MiB 100%
loop=$(losetup -fP --show "${work}/disk.img")
printf '%s' "${pass}" | cryptsetup luksFormat --batch-mode --type luks2 --key-file=- "${loop}p1"
printf '%s' "${pass}" | cryptsetup open --key-file=- "${loop}p1" void-test-persistence
mkfs.ext4 -q -L persistence /dev/mapper/void-test-persistence
mkdir "${work}/mnt"
mount /dev/mapper/void-test-persistence "${work}/mnt"
echo "/home/void/Persistent source=Persistent" > "${work}/mnt/persistence.conf"
mkdir -p "${work}/mnt/Persistent"
umount "${work}/mnt"
cryptsetup close void-test-persistence
losetup -d "${loop}"; loop=""
echo "persistence-test: LUKS2 test volume created"

# --- 2. boot ------------------------------------------------------------------------
listing=$(xorriso -indev "${ISO}" -find /live -type f 2>/dev/null | tr -d "'")
kpath=$(printf '%s\n' "${listing}" | grep -E '^/live/vmlinuz' | head -n 1)
ipath=$(printf '%s\n' "${listing}" | grep -E '^/live/initrd' | head -n 1)
xorriso -osirrox on -indev "${ISO}" -extract "${kpath}" "${work}/vmlinuz" \
	-extract "${ipath}" "${work}/initrd.img" >/dev/null 2>&1

append=$(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "${REPO}/kernel/cmdline.conf" | tr -s '[:space:]' ' ')
append="${append} persistence persistence-encryption=luks console=ttyS0,115200 systemd.journald.forward_to_console=1 systemd.unit=multi-user.target"
append=$(printf '%s' "${append}" | sed 's/ quiet / /')

accel=""
[ -w /dev/kvm ] && accel="-enable-kvm -cpu host"
# shellcheck disable=SC2086
qemu-system-x86_64 ${accel} -m 4096 -smp 2 -display none -nic none \
	-cdrom "${ISO}" -kernel "${work}/vmlinuz" -initrd "${work}/initrd.img" \
	-append "${append}" -drive "file=${work}/disk.img,format=raw,if=virtio" \
	-serial "unix:${work}/serial.sock,server=on,wait=off" &
qpid=$!

rc=0
python3 -I "${REPO}/tests/vm/serial-driver.py" --socket "${work}/serial.sock" \
	--log "${work}/serial.log" --timeout "${TIMEOUT}" \
	--respond "(passphrase|unlock)[^\\n]*:\\s*\$=>${pass}" \
	--until 'void-status: overall=[^\r\n]* session_password=[a-z_]+' || rc=$?

summary=$(grep -ao 'void-status: overall=[^[:cntrl:]]*' "${work}/serial.log" | tail -n 1 || true)
if [ "${rc}" -ne 0 ] || [ -z "${summary}" ]; then
	echo "FAILED  no void-status report (passphrase prompt not answered or boot failed)"
	tail -n 30 "${work}/serial.log" | tr -d '\r' || true
	annotate error "persistence-test FAILED" "no void-status report; see job log"
	exit 1
fi
echo "persistence-test: ${summary}"
annotate notice "persistence-test (void-status inside the VM)" "${summary}"

fail=0
for want in persistence=protected encryption=protected swap=protected; do
	printf '%s\n' "${summary}" | tr ' ' '\n' | grep -qx "${want}" && echo "PASS    ${want}" ||
		{ echo "FAILED  expected ${want}"; fail=1; }
done
[ "${fail}" -eq 0 ] && echo "persistence-test PASSED" || { annotate error "persistence-test FAILED" "${summary}"; exit 1; }
