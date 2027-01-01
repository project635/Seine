#!/usr/bin/env bash
#
# Seine - Phase 3 standalone live ISO builder.
#
# Builds a Kali-based live image that boots straight into Seine Easy mode and
# supports LUKS-encrypted persistence for loot. The live-build config lives as
# real files in ./config/ (reviewable, version-controlled); this script copies
# that tree into a fresh live-build workspace, stages the Seine payload, and
# runs the build.
#
# REQUIREMENTS: run on a Kali/Debian host, as root, with live-build installed
# and several GB of free disk + network to the Kali mirrors. It cannot run in
# CI or a generic container (needs root + live-build), and the resulting ISO
# must be boot-tested on real hardware.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
WORK="${HERE}/work"
STAMP="$(date +%Y%m%d)"
OUT="seine-live-${STAMP}.iso"

[ "$(id -u)" -eq 0 ] || { echo "Run as root."; exit 1; }
command -v lb >/dev/null || { echo "live-build missing: apt install live-build"; exit 1; }

echo "[*] Fresh live-build workspace: ${WORK}"
rm -rf "${WORK}"; mkdir -p "${WORK}"; cd "${WORK}"

# 1) Base config: Kali rolling, non-free firmware, persistence boot params.
echo "[*] lb config"
lb config \
  --distribution kali-rolling \
  --archive-areas "main contrib non-free non-free-firmware" \
  --debian-installer none \
  --bootappend-live "boot=live components persistence persistence-encryption=luks" \
  --iso-application "Seine Live" \
  --iso-publisher "project635" \
  --iso-volume "SEINE_${STAMP}"

# 2) Overlay our reviewable config tree (package lists, hooks, includes).
echo "[*] Applying config/ overlay"
cp -r "${HERE}/config/." "${WORK}/config/"
chmod +x config/hooks/normal/*.hook.chroot

# 3) Stage the Seine payload: prefer the Phase 2 .deb, else a source copy.
mkdir -p config/includes.chroot/opt
if ls "${REPO_ROOT}"/packaging/deb/seine_*.deb >/dev/null 2>&1; then
    echo "[*] Staging Seine .deb (deps wired via apt)"
    cp "$(ls -t "${REPO_ROOT}"/packaging/deb/seine_*.deb | head -1)" \
       config/includes.chroot/opt/seine.deb
else
    echo "[!] No .deb found - staging source (run packaging/deb/build-deb.sh for dep wiring)"
    mkdir -p config/includes.chroot/opt/seine-src
    cp -r "${REPO_ROOT}/seine" "${REPO_ROOT}/pyproject.toml" "${REPO_ROOT}/README.md" \
          config/includes.chroot/opt/seine-src/
fi

# 3b) Stage curated wordlists + generate the base-first merged default.
echo "[*] Staging curated wordlists"
WL_DST="config/includes.chroot/opt/seine/wordlists"
mkdir -p "${WL_DST}"
cp "${HERE}"/wordlists/*.txt "${WL_DST}/"
# trawl-curated.txt = base + wild + extra, order-preserving dedupe (the
# single-file default Seine uses when not auto-merging every list).
LC_ALL=C cat "${HERE}/wordlists/trawl-base.txt" \
            "${HERE}/wordlists/trawl-wild-100k.txt" \
            "${HERE}/wordlists/trawl-extra-100k.txt" \
  | awk '!seen[$0]++' > "${WL_DST}/trawl-curated.txt"
echo "    baked: $(ls "${WL_DST}" | tr '\n' ' ')"
echo "    curated default: $(wc -l < "${WL_DST}/trawl-curated.txt") lines"

# 4) Build.
echo "[*] lb build (this takes a while)..."
lb build

if [ -f live-image-amd64.hybrid.iso ]; then
    mv live-image-amd64.hybrid.iso "${HERE}/${OUT}"
    echo "[✓] ISO: packaging/iso/${OUT}"
    echo "    Next: flash it, then add encrypted persistence with setup-persistence.sh"
    echo "    (see PERSISTENCE.md)."
else
    echo "[x] Build finished but no ISO produced - check lb build output above." >&2
    exit 1
fi
