# VOID OS

**Privacy by Design.**

VOID OS is an amnesic live operating system that runs from a USB stick and
routes all network traffic through Tor. It is built from Debian stable with
live-build, uses GNOME on Wayland, and ships the official Tor Browser.

> **⚠ EXPERIMENTAL BUILD — not audited, not yet boot-tested.**
> Do not rely on VOID OS where your safety depends on anonymity. VOID OS does
> not make you "100 % anonymous" and is not "unhackable". Read
> [THREAT-MODEL.md](THREAT-MODEL.md) and [SECURITY.md](SECURITY.md).

## What VOID OS does

| | |
| --- | --- |
| **Amnesic** | Runs from RAM; nothing is written to the computer's disks; logs, swap and core dumps never reach a disk. Windows or any other installed system is left untouched. |
| **Tor-only network** | A fail-closed firewall lets only the Tor daemon reach the network. No fallback path, so no IP leak if Tor fails (the firewall *is* the kill switch). DNS goes through Tor, IPv6 is disabled, the MAC address is randomised. |
| **Least privilege** | No sudo, root locked, hardened kernel settings, AppArmor, a minimal set of services and applications. |
| **Optional encrypted storage** | Persistent Storage is off by default; when enabled it is a LUKS2 volume on the USB stick. |
| **Honest status** | `void-status` reports only what it actually verified. Anything it cannot check is shown as *Unverified* or *Not available* — never as *Protected*. |
| **No telemetry** | No analytics, crash reporting, software store or online accounts. |

## Applications

Tor Browser · KeePassXC · Files (Nautilus) · Terminal (Console) · Text Editor ·
PDF viewer (Evince) · Calculator · System Monitor · Network settings ·
`void-status` (Privacy Dashboard and Persistent Storage Manager follow in
Phase 4).

## Quick start

Build (Linux, Debian trixie or any host with Podman/Docker):

```sh
sh build/container-build.sh        # → releases/<version>/void-os-<version>-amd64.iso
```

Details, Windows options and CI: [BUILD.md](BUILD.md).
Write to USB from Windows: [docs/usb-windows.md](docs/usb-windows.md).

Inside VOID OS:

```sh
void-status          # privacy status (refreshed every 60 s)
void-status --json   # machine-readable
```

## Repository

```
build/         build entry point, container, work tree (generated)
config/        live-build configuration and boot menu
kernel/        kernel command line, module blacklist
security/      hardening (sysctl, journald, accounts, services)
network/       firewall, Tor, NetworkManager, DNS
storage/       encrypted persistence
desktop/       GNOME packages and privacy defaults
branding/      palette, logo, os-release
applications/  pre-installed apps, Tor Browser launcher, void-status
scripts/       Tor Browser verification, SBOM, release signing
tests/         unit, static, VM and in-system security tests
docs/          user docs and research notes
releases/      build output
```

## Documentation

[ARCHITECTURE.md](ARCHITECTURE.md) · [THREAT-MODEL.md](THREAT-MODEL.md) ·
[SECURITY.md](SECURITY.md) · [BUILD.md](BUILD.md) · [TESTING.md](TESTING.md) ·
[ROADMAP.md](ROADMAP.md) · [CHANGELOG.md](CHANGELOG.md)

## Credits and licensing

VOID OS is licensed under the GNU GPL v3 or later ([LICENSE](LICENSE)). It
builds on Debian, live-build, the Tor Project's Tor and Tor Browser, GNOME,
KeePassXC and many other free software projects, each under its own license.
Its design is informed by Tails and Whonix; no code is copied from them.
VOID OS is not affiliated with or endorsed by the Tor Project, Debian, Tails,
Whonix or Void Linux.
