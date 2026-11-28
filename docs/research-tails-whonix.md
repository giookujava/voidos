# Research notes: Tails and Whonix

Purpose: record which architectural ideas VOID OS adopts, adapts or rejects.
No code from either project is copied; where VOID OS later reuses code, the
original license (Tails: GPL-3.0; Whonix: mostly GPL-3.0+ / AGPL) and
attribution must be kept.

## Tails

| Decision in Tails | VOID OS |
| --- | --- |
| Amnesic live system on Debian, booted from USB | **Adopted** (live-build + live-boot) |
| Firewall: only the Tor user may connect to the network; no transparent proxy; apps must use SOCKS | **Adopted** (nftables, `meta skuid debian-tor`) |
| Stream isolation via separate SOCKS ports per application class | **Adopted** (9050 general, 9150 Tor Browser) |
| Tor Browser runs against the system Tor and is AppArmor-confined | Adopted; AppArmor profile still **to do** (KI-2) |
| Control port filter (onion-grater) so Tor Browser can use limited control commands | **Deferred** (KI-7) |
| Welcome Screen sets admin password / language / persistence before the session | **Planned** (Phase 3) |
| Persistent Storage: LUKS on the USB stick with selectable features | **Adapted**: live-boot's native LUKS persistence; feature selection via `persistence.conf` |
| MAC address spoofing by default | **Adopted** (NetworkManager random cloned MAC) |
| Time sync after Tor bootstrap (htpdate-like over Tor) | **Planned** (KI-3) |
| Memory erasure on shutdown | **Planned** (KI-5) |
| Unsafe Browser for captive portals | **Rejected for now** (adds a non-Tor path) |
| Upgrades shipped as signed incremental images | **Adapted**: full signed ISO releases first |

## Whonix

| Decision in Whonix | VOID OS |
| --- | --- |
| Two VMs: Gateway (runs Tor) and Workstation (apps, never knows the real IP) | **Not adopted** — VOID OS must boot directly on hardware from USB. Consequence documented in THREAT-MODEL.md §6: a root/kernel compromise can reveal the IP. |
| Kernel / sysctl hardening (security-misc) | **Adapted** (our own sysctl set, reviewed independently) |
| Stream isolation by default | Adopted |
| "whonixcheck"-style system status | **Adapted**: `void-status`, strict "verified or not protected" semantics |
| sdwdate (time sync over Tor onions) | Considered for KI-3 |

## Possible future direction

A "hardened mode" that runs applications in a VM/micro-VM behind a Tor
gateway on the same machine (Whonix-like split) could remove the single-host
limitation on capable hardware. Not planned before Phase 6.
