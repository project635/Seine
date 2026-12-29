#!/usr/bin/env bash
#
# Seine - set up a LUKS-encrypted persistence volume on the live USB.
#
# Run this AFTER flashing seine-live-*.iso to the USB. It formats a partition
# as an encrypted ext4 volume labelled `persistence` and writes the
# persistence.conf that live-build looks for, so Seine's loot (handshakes,
# PMKIDs, cracked passwords) survives reboots and is encrypted at rest.
#
# cryptsetup itself prompts for the passphrase - this script never sees or
# stores it.
#
# !!! DESTRUCTIVE: the target partition is ERASED. There is no undo. !!!
#
# Usage:
#   sudo ./setup-persistence.sh /dev/sdX3          # format an existing free partition
#   sudo ./setup-persistence.sh --new /dev/sdX     # create a partition from free space, then format
set -euo pipefail

MAPPER="seine_persist"

die() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "missing tool: $1 (apt install $2)"; }

[ "$(id -u)" -eq 0 ] || die "run as root"
need cryptsetup cryptsetup
need mkfs.ext4 e2fsprogs
need lsblk util-linux

MODE="format"
if [ "${1:-}" = "--new" ]; then
    MODE="new"; shift
    need sgdisk gdisk
    need partprobe parted
fi
TARGET="${1:-}"
[ -n "${TARGET}" ] || die "no device given (see usage at top of script)"
[ -b "${TARGET}" ] || die "${TARGET} is not a block device"

# --- safety: never touch the disk the running system is on ----------------
ROOT_SRC="$(findmnt -no SOURCE / || true)"
case "${ROOT_SRC}" in
    "${TARGET}"*) die "${TARGET} appears to back the running root filesystem - refusing" ;;
esac

echo "Current layout:"
PARENT="${TARGET%%[0-9]*}"
lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT "${PARENT}" || lsblk "${TARGET}"
echo

if [ "${MODE}" = "new" ]; then
    # TARGET is a whole disk; create one partition spanning the largest free gap.
    echo "ABOUT TO CREATE a new partition on ${TARGET} using available free space,"
    echo "then ERASE and encrypt it. Existing partitions are left in place, but"
    echo "partition-table edits are risky. Make sure ${TARGET} is your Seine USB."
    read -r -p "Type the disk path to confirm (${TARGET}): " c1
    [ "${c1}" = "${TARGET}" ] || die "confirmation did not match"
    read -r -p 'Type ERASE to proceed: ' c2
    [ "${c2}" = "ERASE" ] || die "not confirmed"

    sgdisk -n 0:0:0 -t 0:8300 -c 0:seine-persistence "${TARGET}"
    partprobe "${TARGET}"; sleep 2
    # newest partition number on this disk
    PART="$(lsblk -lnro NAME "${TARGET}" | tail -1)"
    PART="/dev/${PART}"
    echo "[*] Created ${PART}"
else
    PART="${TARGET}"
    [ "${PART}" != "${PART%%[0-9]}" ] || die "${PART} looks like a whole disk, not a partition (use --new to create one)"
fi

# refuse if mounted
if findmnt -no TARGET "${PART}" >/dev/null 2>&1; then
    die "${PART} is mounted - unmount it first"
fi

echo
echo "================  FINAL CONFIRMATION  ================"
echo " Target partition : ${PART}"
echo " Action           : LUKS-encrypt, format ext4, label 'persistence'"
echo " Result           : ALL DATA ON ${PART} IS PERMANENTLY ERASED"
echo "======================================================"
read -r -p "Type the partition path to confirm (${PART}): " p1
[ "${p1}" = "${PART}" ] || die "confirmation did not match"
read -r -p 'Type ERASE to proceed: ' p2
[ "${p2}" = "ERASE" ] || die "not confirmed"

echo "[*] luksFormat ${PART} (cryptsetup will prompt for a new passphrase)"
cryptsetup luksFormat "${PART}"

echo "[*] Opening volume"
cryptsetup luksOpen "${PART}" "${MAPPER}"
trap 'cryptsetup luksClose "${MAPPER}" 2>/dev/null || true' EXIT

echo "[*] Creating ext4 filesystem labelled 'persistence'"
mkfs.ext4 -q -L persistence "/dev/mapper/${MAPPER}"

echo "[*] Writing persistence.conf"
MNT="$(mktemp -d)"
mount "/dev/mapper/${MAPPER}" "${MNT}"
echo "/ union" > "${MNT}/persistence.conf"
umount "${MNT}"; rmdir "${MNT}"

echo "[*] Closing volume"
cryptsetup luksClose "${MAPPER}"
trap - EXIT

echo
echo "[✓] Encrypted persistence ready on ${PART}."
echo "    Boot the USB; at the live boot you'll be prompted to unlock it."
echo "    Seine's workdir (loot) now persists, encrypted at rest."
