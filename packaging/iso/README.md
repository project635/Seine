# Phase 3 — Standalone live ISO with LUKS persistence

A bootable Kali-based live image that boots straight into Seine (Easy mode) and
stores loot on an encrypted persistence partition.

> **Must run on a Kali/Debian host, as root**, with `live-build` installed +
> several GB free disk and network to the Kali mirrors. It cannot build in the
> cloud sandbox or on standard CI — use a Kali builder (bare metal or VM) — and
> the ISO must be boot-tested on real hardware.

## Layout
```
config/                                    reviewable live-build config
  package-lists/seine.list.chroot          wireless stack + firmware + deps
  hooks/normal/0100-seine-install...       install Seine (.deb preferred)
  hooks/normal/0200-seine-autostart...     autologin tty1 -> seine ui + MOTD
  includes.chroot/opt/                     payload staged here at build time
build-iso.sh                               lb config + overlay + lb build
setup-persistence.sh                       create the encrypted loot volume
PERSISTENCE.md                             full flash/persistence/recovery guide
```

## Build
```bash
../deb/build-deb.sh          # build the .deb first (wires dependencies)
sudo ./build-iso.sh          # -> seine-live-<date>.iso
```
`build-iso.sh` runs `lb config` (Kali rolling, non-free firmware, persistence
boot params), overlays the `config/` tree, stages the Seine `.deb` into the
image, and runs `lb build`.

## Make the USB
After flashing the ISO, add encrypted persistence:
```bash
sudo ./setup-persistence.sh --new /dev/sdX     # or: ./setup-persistence.sh /dev/sdX3
```
Full walkthrough, boot flow, and recovery: **PERSISTENCE.md**.

## Boot flow
Default boot entry carries `boot=live components persistence
persistence-encryption=luks` → unlock prompt → Seine Easy mode on tty1, with a
drop-to-shell escape (exit Seine, or use Alt-F2).
