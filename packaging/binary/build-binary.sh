#!/usr/bin/env bash
#
# Build a single self-contained `seine` executable with PyInstaller.
#
# The binary bundles Python + Seine + Textual/Rich, so it runs on any Linux
# with NO Python install. It does NOT bundle the system wireless tools
# (aircrack-ng, hcxdumptool, reaver, hashcat) - those must be present on the
# host (they are on Kali and on the Seine live ISO). `seine doctor` reports
# anything missing.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_ROOT}"

command -v pyinstaller >/dev/null || { echo "pip install pyinstaller"; exit 1; }

pyinstaller \
  --onefile \
  --name seine \
  --paths "${REPO_ROOT}" \
  --collect-all textual \
  --collect-all rich \
  --collect-all fastapi \
  --collect-all uvicorn \
  --collect-submodules seine \
  --add-data "${REPO_ROOT}/seine/web/static:seine/web/static" \
  --distpath "${HERE}/dist" \
  --workpath "${HERE}/build" \
  --specpath "${HERE}" \
  --noconfirm \
  "${HERE}/seine_main.py"

echo
echo "[✓] Binary at packaging/binary/dist/seine"
echo "    Smoke test: packaging/binary/dist/seine --sim doctor"
