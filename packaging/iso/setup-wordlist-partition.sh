#!/usr/bin/env bash
#
# Seine - create the plain USB wordlists partition (label SEINEWL).
#
# This is the drag-and-drop drop zone: a plain exFAT partition you can write to
# from Windows / macOS / Linux with no unlocking. At boot the live image
# auto-mounts it read-only at /mnt/seine-wordlists and Seine folds any *.txt in
# its top level (or a wordlists/ subfolder) into the candidate set.
#
# Run it AFTER flashing seine-live-*.iso (and, if you want it, after
# setup-persistence.sh). exFAT is chosen for cross-OS drag-and-drop; the data is
# NOT encrypted - keep secrets on the LUKS persistence volume instead.
#
# !!! DESTRUCTIVE: the target partition is ERASED. There is no undo. !!!
#
# Usage:
#   sudo ./setup-wordlist-partition.sh /dev/sdX4        # format an existing free partition
#   sudo ./setup-wordlist-partition.sh --new /dev/sdX   # carve one from free space, then format
set -euo pipefail

LABEL="SEINEWL"

die() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "missing tool: $1 (apt install $2)"; }

[ "$(id -u)" -eq 0 ] || die "run as root"
need mkfs.exfat exfatprogs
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

# safety: never touch the disk the running system is on
ROOT_SRC="$(findmnt -no SOURCE / || true)"
case "${ROOT_SRC}" in
    "${TARGET}"*) die "${TARGET} appears to back the running root filesystem - refusing" ;;
esac

echo "Current layout:"
PARENT="${TARGET%%[0-9]*}"
lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT "${PARENT}" || lsblk "${TARGET}"
echo

if [ "${MODE}" = "new" ]; then
    echo "ABOUT TO CREATE a new partition on ${TARGET} from free space, then ERASE"
    echo "and format it exFAT. Existing partitions are left in place, but"
    echo "partition-table edits are risky. Make sure ${TARGET} is your Seine USB."
    read -r -p "Type the disk path to confirm (${TARGET}): " c1
    [ "${c1}" = "${TARGET}" ] || die "confirmation did not match"
    read -r -p 'Type ERASE to proceed: ' c2
    [ "${c2}" = "ERASE" ] || die "not confirmed"

    sgdisk -n 0:0:0 -t 0:0700 -c 0:seine-wordlists "${TARGET}"
    partprobe "${TARGET}"; sleep 2
    PART="$(lsblk -lnro NAME "${TARGET}" | tail -1)"
    PART="/dev/${PART}"
    echo "[*] Created ${PART}"
else
    PART="${TARGET}"
    [ "${PART}" != "${PART%%[0-9]}" ] || die "${PART} looks like a whole disk, not a partition (use --new to create one)"
fi

if findmnt -no TARGET "${PART}" >/dev/null 2>&1; then
    die "${PART} is mounted - unmount it first"
fi

echo
echo "================  FINAL CONFIRMATION  ================"
echo " Target partition : ${PART}"
echo " Action           : format exFAT, label '${LABEL}'"
echo " Result           : ALL DATA ON ${PART} IS PERMANENTLY ERASED"
echo "======================================================"
read -r -p "Type the partition path to confirm (${PART}): " p1
[ "${p1}" = "${PART}" ] || die "confirmation did not match"
read -r -p 'Type ERASE to proceed: ' p2
[ "${p2}" = "ERASE" ] || die "not confirmed"

echo "[*] Formatting ${PART} as exFAT, label ${LABEL}"
mkfs.exfat -n "${LABEL}" "${PART}"

echo "[*] Seeding a wordlists/ folder"
MNT="$(mktemp -d)"
mount "${PART}" "${MNT}"
mkdir -p "${MNT}/wordlists"
# NB: written as .md (not .txt) so Seine's discovery never treats this note as
# a wordlist - discovery only picks up *.txt / *.lst.
cat > "${MNT}/README.md" <<'EOF'
# Seine wordlists drop zone

Copy any `.txt` / `.lst` wordlists onto this partition - either at the top level
or inside the `wordlists/` folder; Seine scans both.

On the next boot Seine auto-mounts this partition read-only and folds those
lists into its cracking set, AFTER the baked curated lists (curated-first
ordering). Pick a single list instead via Pro mode (`l` in the TUI, or the
Wordlists dropdown in the web GUI).

This partition is NOT encrypted - do not store anything sensitive here. For
private lists, use the LUKS persistence volume (/var/lib/seine/wordlists).
EOF
sync
umount "${MNT}"; rmdir "${MNT}"

echo
echo "[✓] Wordlists partition ready on ${PART} (label ${LABEL})."
echo "    Drop .txt files onto it from any OS; Seine picks them up next boot."
