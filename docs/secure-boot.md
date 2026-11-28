# Secure Boot assessment

## Design

`config/auto/config` sets `--uefi-secure-boot enable`. live-build then puts
Debian's signed boot chain on the image:

```
UEFI firmware (Microsoft UEFI CA)
  → shim (signed by Microsoft, embeds Debian's key)
    → GRUB (signed by Debian)
      → Linux kernel (signed by Debian)
        → kernel modules (signed, enforced under Secure Boot)
```

VOID OS does not ship its own bootloader or kernel builds, so no own signing
key is needed and nothing is unsigned in the boot path. Under Secure Boot the
Debian kernel automatically enables *lockdown* (integrity mode), which blocks
unsigned modules, `/dev/mem` writes and kexec of unsigned kernels.

## What it does and does not protect

* **Does:** prevents booting a modified bootloader or kernel from the VOID OS
  stick; blocks unsigned kernel modules.
* **Does not:** verify the squashfs system image (planned dm-verity, KI-6),
  protect against a compromised firmware (THREAT-MODEL A9) or against someone
  replacing the whole stick with another validly-signed Debian-based image.
  Always verify the ISO signature before writing it.

## Compatibility notes

* Most PCs that ship with Windows 10/11 trust the Microsoft UEFI CA used for
  shim. Some PCs (notably several Lenovo models and "Secured-core" PCs) only
  trust the Windows CA by default; enable *"Allow Microsoft 3rd-party UEFI CA"*
  in the firmware settings instead of turning Secure Boot off.
* SBAT revocations: firmware updates can revoke old shim versions. A current
  VOID OS release (current Debian shim) is required.
* Kernel parameters from the boot menu do not affect Secure Boot.

## To verify (Phase 5 hardware tests)

- [ ] Boot with Secure Boot on (UEFI) on at least three vendors
- [ ] `mokutil --sb-state` reports enabled; `/sys/kernel/security/lockdown` shows `[integrity]`
- [ ] Unsigned module load is refused
