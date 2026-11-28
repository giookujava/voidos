# storage/ — Encrypted Persistent Storage

Status: **boot support implemented, management tool not yet implemented
(Phase 2/4).** Persistent Storage is **off by default**.

## Design

VOID OS uses live-boot's native persistence support instead of a custom
mechanism:

| Aspect | Decision |
| --- | --- |
| Container | A partition on the VOID OS USB stick, after the ISO image |
| Encryption | LUKS2 (cryptsetup defaults: AES-XTS, Argon2id key derivation) |
| Inner filesystem | ext4, label `persistence` |
| Activation | Only when the user picks *"Live with Encrypted Persistent Storage"* in the boot menu (`persistence persistence-encryption=luks`) |
| Unlock | Passphrase prompt in the initramfs (cryptsetup) |
| What persists | Defined by `persistence.conf` inside the volume; VOID OS will ship a minimal default (only `~/Persistent`) |
| Default boot entry | Amnesic — never touches the persistence partition |

Because `persistence-encryption=luks` is set, live-boot refuses unencrypted
persistence volumes on that boot entry.

## Planned tool: `void-persistence` (Phase 2: CLI, Phase 4: GTK UI)

The privileged part will be a small Rust helper (see ARCHITECTURE.md §7) that:

1. Detects the device VOID OS booted from and **refuses every other disk**
   (internal disks are never touched).
2. Shows the target device, size and free space, and requires explicit
   confirmation before writing anything.
3. Creates a partition in the free space after the ISO image, formats it with
   `cryptsetup luksFormat --type luks2`, creates ext4 labelled `persistence`
   and writes `persistence.conf`.
4. Enforces a passphrase policy (minimum length / strength estimate) and tells
   the user plainly: **there is no password recovery. A lost passphrase means
   the data is lost.**
5. Offers encrypted backup (LUKS2 container image or `tar | gpg --symmetric`).

## Manual creation (advanced, until the tool exists)

> This erases data if pointed at the wrong device. Double-check the device
> name with `lsblk` and only use the VOID OS stick.

```sh
# as root on another Linux system, VOID OS stick = /dev/sdX
parted /dev/sdX --script mkpart primary ext4 <END_OF_ISO> 100%
cryptsetup luksFormat --type luks2 /dev/sdX3
cryptsetup open /dev/sdX3 void-persistence
mkfs.ext4 -L persistence /dev/mapper/void-persistence
mount /dev/mapper/void-persistence /mnt
echo "/home/void/Persistent source=Persistent" > /mnt/persistence.conf
umount /mnt && cryptsetup close void-persistence
```

## Risks to explain to users

* **No recovery:** the passphrase is the only key. Nobody (including the
  VOID OS project) can recover the data.
* **Deniability:** the existence of an encrypted partition is visible to anyone
  who inspects the stick. LUKS does not hide that data exists.
* **Physical access while unlocked:** while the system runs, the decrypted data
  is accessible; lock the screen and shut down when leaving the computer.
* **Wear / failure:** USB sticks fail. Keep an encrypted backup.
