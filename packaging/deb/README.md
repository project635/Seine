# Phase 2 — Debian package (`seine.deb`)

A `.deb` that installs Seine and declares the wireless toolchain as apt
dependencies, so `apt install ./seine_*.deb` pulls everything in on Debian/Kali.

## Build
```bash
./build-deb.sh           # offline; needs only dpkg-deb
# -> packaging/deb/seine_<version>_all.deb
```
`build-deb.sh` builds the package with `dpkg-deb` directly (no debhelper or
network): it stages the Python package into `dist-packages`, drops a
`/usr/bin/seine` entrypoint, and writes the control file with dependencies.

## Install / verify
```bash
sudo apt install ./seine_0.1.0_all.deb     # resolves deps on Debian/Kali
seine doctor
```

## Declared dependencies
`python3 (>=3.11)`, `python3-rich`, `python3-textual`, `aircrack-ng`,
`hcxtools`, `hcxdumptool`, `reaver`, `bully`, `cowpatty`, `hashcat`, `iw`,
`wireless-tools`.

## Notes
- The built `.deb` is a release artifact — gitignored, ship it via GitHub
  Releases rather than committing it.
- The Phase 3 live ISO installs this same `.deb` (see `../iso/build-iso.sh`),
  so dependency wiring lives in one place.
- A debhelper/`dh-virtualenv` build is a possible future alternative; the
  offline `dpkg-deb` path is simpler and needs no build toolchain.
