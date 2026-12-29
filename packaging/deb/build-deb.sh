#!/usr/bin/env bash
#
# Build the Seine .deb offline with dpkg-deb (no debhelper/network needed).
#
# Installs the Python package to dist-packages, drops a /usr/bin/seine
# entrypoint, and declares the wireless toolchain as apt dependencies so
# `apt install ./seine_*.deb` pulls everything in on Debian/Kali.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
VERSION="$(grep -m1 '^version' "${REPO_ROOT}/pyproject.toml" | cut -d'"' -f2)"
PKG="seine_${VERSION}_all"
ROOT="${HERE}/build/${PKG}"

echo "[*] Staging ${PKG}"
rm -rf "${HERE}/build"; mkdir -p "${ROOT}"

# --- Python package ------------------------------------------------------
DIST="${ROOT}/usr/lib/python3/dist-packages"
mkdir -p "${DIST}"
cp -r "${REPO_ROOT}/seine" "${DIST}/"
find "${DIST}" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# --- entrypoint ----------------------------------------------------------
mkdir -p "${ROOT}/usr/bin"
cat > "${ROOT}/usr/bin/seine" <<'BIN'
#!/usr/bin/env python3
import sys
from seine.__main__ import main
sys.exit(main())
BIN
chmod 0755 "${ROOT}/usr/bin/seine"

# --- control -------------------------------------------------------------
mkdir -p "${ROOT}/DEBIAN"
cat > "${ROOT}/DEBIAN/control" <<CTRL
Package: seine
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Maintainer: project635 <noreply@project635>
Depends: python3 (>= 3.11), python3-rich, python3-textual,
 aircrack-ng, hcxtools, hcxdumptool, reaver, bully, cowpatty, hashcat,
 iw, wireless-tools
Description: Seine - guided WiFi auditing/cracking tool (Trawl toolkit)
 A one-key Auto-Pwn front end over the wireless toolchain: scan, PMKID,
 handshake capture, WPS Pixie-Dust, and cracking handoff, with an Easy/Pro
 TUI. Authorized / own-network use only.
CTRL

echo "[*] Building package"
dpkg-deb --root-owner-group --build "${ROOT}" "${HERE}/${PKG}.deb"
echo "[✓] packaging/deb/${PKG}.deb"
