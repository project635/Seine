# Seine Live — LUKS-encrypted persistence

The Seine live USB stores its loot (captured handshakes, PMKIDs, cracked
passwords) on an **encrypted persistence partition**, so results survive
reboots and are safe if the drive is lost. This covers flashing the ISO,
adding the encrypted volume, booting, and recovery.

> **Authorized / own-network use only.** Encrypted loot is still loot.

## 1. Build the ISO

On a Kali host, as root:

```bash
packaging/deb/build-deb.sh         # build the .deb first (wires dependencies)
sudo packaging/iso/build-iso.sh    # -> packaging/iso/seine-live-<date>.iso
```

## 2. Flash it to the USB

Identify the USB carefully with `lsblk`, then (this ERASES the USB):

```bash
sudo dd if=packaging/iso/seine-live-<date>.iso of=/dev/sdX bs=4M status=progress oflag=sync
```

`/dev/sdX` is the whole USB disk (e.g. `/dev/sdb`), not a partition. The ISO is
isohybrid, so `dd` is all that's needed.

## 3. Add the encrypted persistence partition

The flashed ISO leaves the rest of the USB unused. Two ways:

**Option A — let the helper create the partition (simplest):**
```bash
sudo packaging/iso/setup-persistence.sh --new /dev/sdX
```
It carves a partition from the remaining free space, then encrypts and formats
it.

**Option B — create the partition yourself, then format it:**
```bash
# e.g. with gparted or:
sudo parted /dev/sdX mkpart primary ext4 <start> 100%
sudo packaging/iso/setup-persistence.sh /dev/sdX3
```

Either way, `cryptsetup` prompts for a new passphrase — **the script never sees
it.** The volume ends up labelled `persistence` with a `persistence.conf`
containing `/ union`.

### What the helper does
1. Refuses to touch the disk backing your running system.
2. Shows the layout and requires you to type the device path + `ERASE`.
3. `cryptsetup luksFormat` (your passphrase) → `luksOpen` →
   `mkfs.ext4 -L persistence` → writes `/ union` to `persistence.conf` →
   closes the volume.

## 4. Boot

Boot the USB. The ISO's default boot entry already carries the kernel params:

```
boot=live components persistence persistence-encryption=luks
```

The live system finds the `persistence`-labelled LUKS volume and prompts for
your passphrase to unlock it. Seine then boots straight into Easy mode, and its
workdir lives on the encrypted volume.

If you ever need a **clean (non-persistent) boot**, pick the plain "live" entry
or remove the `persistence` params at the boot prompt — the encrypted volume is
left untouched.

## 5. Where loot lives

Inside the live system the persistence volume is mounted union-style over `/`,
so Seine's default workdir (`./seine-session` under root's home, or whatever
`--workdir` you pass) persists. Captures, the loot store (`loot/loot.json`),
and reports all survive reboots — encrypted at rest.

## Recovery / maintenance

**Read the loot on another Linux machine:**
```bash
sudo cryptsetup luksOpen /dev/sdX3 seine_persist
sudo mount /dev/mapper/seine_persist /mnt
# ... copy what you need from /mnt ...
sudo umount /mnt && sudo cryptsetup luksClose seine_persist
```

**Forgot the passphrase:** there is no backdoor. Re-run
`setup-persistence.sh` to wipe and recreate the volume (loot is lost).

**Add a second passphrase / key:** `sudo cryptsetup luksAddKey /dev/sdX3`.

**Wipe loot but keep the USB bootable:** re-run `setup-persistence.sh` on the
same partition — it reformats the encrypted volume only; the live partition is
untouched.

## Notes & limits
- Persistence needs the kernel params above; they are baked into the default
  boot entry by `build-iso.sh`.
- The helper's `--new` mode edits the partition table — low risk, but back up
  anything else on that USB first.
- This is standard Debian/Kali live persistence; nothing Seine-specific is
  required to unlock the volume on another machine.
