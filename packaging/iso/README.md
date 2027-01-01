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
  hooks/normal/0300-seine-wordlists...     mount SEINEWL + persistence wl dir
  includes.chroot/opt/                     payload staged here at build time
wordlists/                                 curated lists baked into the image
build-iso.sh                               lb config + overlay + lb build
setup-persistence.sh                       create the encrypted loot volume
setup-wordlist-partition.sh                create the plain SEINEWL drop zone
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

## Wordlists

The image bakes **only our curated lists** into `/opt/seine/wordlists/`
(read-only): `trawl-base`, `trawl-wild-100k`, `trawl-extra-100k`,
`probable-10k`, plus a generated `trawl-curated.txt` (base+wild+extra,
order-preserving dedupe) as the single-file default. No rockyou, no stock Kali
lists.

Seine searches these directories, curated-first:
1. `/opt/seine/wordlists` — baked curated (read-only)
2. `/mnt/seine-wordlists` and `/mnt/seine-wordlists/wordlists` — a plain exFAT
   partition labelled `SEINEWL`, auto-mounted read-only at boot
3. `/var/lib/seine/wordlists` — your lists on the encrypted persistence volume

**Default is auto-merge:** every discovered list is run in curated-first order
(hashcat reads multiple dictionaries in sequence, so weak keys are tried first).
Pick a single list instead in Pro mode — `l` in the TUI, or the Wordlists
dropdown in the web GUI.

**Add your own lists two ways:**
- *Drag-and-drop from any OS* — make the plain data partition once, then copy
  `.txt` files onto it (top level or `wordlists/`). Not encrypted.
  ```bash
  sudo ./setup-wordlist-partition.sh --new /dev/sdX     # or: ... /dev/sdX4
  ```
- *Encrypted* — drop `.txt` into `/var/lib/seine/wordlists` on the running
  system; it persists on the LUKS volume.

## Boot flow
Default boot entry carries `boot=live components persistence
persistence-encryption=luks` → unlock prompt → Seine Easy mode on tty1, with a
drop-to-shell escape (exit Seine, or use Alt-F2).
