# VOID OS Architecture

Status: Phase 1 (Foundation). Experimental.

## 1. Overview

VOID OS is an amnesic, Tor-only live operating system built from **Debian
stable (trixie)** with **live-build**. It boots from a USB stick on x86-64
computers (BIOS and UEFI), runs entirely from RAM, never touches internal
disks, and sends all network traffic through **Tor**, enforced by a
fail-closed **nftables** firewall.

```
 USB stick (iso-hybrid)
 ├─ EFI: shim (Microsoft-signed) → GRUB (Debian-signed) → Linux (Debian-signed)
 ├─ BIOS: GRUB (i386-pc)
 └─ /live/filesystem.squashfs  (read-only system image, xz)
        │
        ▼
 initramfs (live-boot) ── optional: unlock LUKS2 persistence (cryptsetup)
        │
        ▼
 overlayfs:  lower = squashfs (ro)   upper = tmpfs in RAM (amnesic)
        │
        ▼
 systemd
  ├─ nftables.service      fail-closed firewall            (network/)
  ├─ void-resolv.service   /etc/resolv.conf → Tor DNSPort  (network/)
  ├─ tor@default.service   Requires=nftables               (network/)
  ├─ NetworkManager        Requires=nftables, random MAC   (network/)
  ├─ apparmor.service                                       (security/)
  ├─ void-status.timer     real checks every 60 s → /run/void/status.json
  └─ gdm3 → GNOME (Wayland), session user "void", no sudo   (desktop/)
```

## 2. Repository layout and build composition

`build/build.sh` assembles a live-build tree from independent modules, in this
order (later modules may override earlier ones):

| Directory | Contributes | Content |
| --- | --- | --- |
| `config/` | `auto/`, base package list, boot menu | live-build configuration (`config/auto/config`) |
| `kernel/` | kernel command line, module blacklist | `cmdline.conf` (single source for the boot menu *and* VM tests) |
| `security/` | sysctl, journald, coredump, account policy, service masking | hardening |
| `network/` | nftables, torrc, NetworkManager, resolver, unit drop-ins | fail-closed networking |
| `storage/` | cryptsetup in initramfs | LUKS2 persistence |
| `desktop/` | GNOME packages, dconf defaults | privacy defaults, screen lock |
| `branding/` | os-release, palette, logo | identity |
| `applications/` | apps, Tor Browser launcher, `void-status` | user-facing tools |
| `scripts/` | Tor Browser fetch/verify, SBOM, release signing | build tooling |
| `tests/` | unit, static, VM, in-system security tests | verification |
| `docs/` | user and research documentation | |
| `releases/` | build output (not committed) | ISO, SBOM, checksums |

Each module may contain `package-lists/`, `hooks/normal/`, `includes.chroot/`,
`includes.binary/` and `bootloaders/`, mirroring live-build's `config/` layout.

## 3. Network architecture

```
 application (user void) ──SOCKS5──▶ 127.0.0.1:9150 ┐
 apt / torsocks          ──SOCKS5──▶ 127.0.0.1:9050 ├─▶ tor (user debian-tor) ─▶ Internet
 libc resolver           ──DNS─────▶ 127.0.0.1:53   ┘          ▲
                                                               │ the only allowed egress
 anything else ──────────────────────────────────────▶ ✗ REJECT (nftables)
```

* **Fail-closed by construction.** The output chain's default policy is drop.
  Only packets owned by user `debian-tor` (plus DHCPv4) leave the machine.
  There is no "VPN-style" kill switch to fail — if Tor stops, nothing else can
  take over.
* **Boot ordering.** `NetworkManager.service` and `tor@default.service` have
  `Requires=nftables.service`: if the ruleset fails to load, no interface is
  configured.
* **Stream isolation.** Port 9050 isolates by destination address and port;
  port 9150 (Tor Browser) isolates by SOCKS credentials, which Tor Browser sets
  per first-party domain.
* **DNS.** Resolved by Tor's DNSPort. NetworkManager never writes resolv.conf.
* **IPv6.** Disabled in the kernel and dropped by the firewall.
* **Identifiers.** Random MAC per connection, hostname `localhost`, UTC.
* **Monitoring.** `void-status` checks the live ruleset, Tor's bootstrap state
  via the control socket and the resolver every 60 seconds (§6).
* **Not used:** public proxies, VPNs, transparent proxying (TransPort),
  NTP outside Tor.
* **IP rotation:** see `docs/ip-rotation-evaluation.md` — Tor's own circuit
  rotation and stream isolation are used; forced rotation is not enabled.

## 4. Tor Browser integration

* The **official** Tor Browser tarball is downloaded at build time and its
  OpenPGP signature is verified against the pinned Tor Browser Developers key
  (`scripts/fetch-tor-browser.sh`). The build aborts on any mismatch.
* Installed read-only in `/opt/tor-browser`; the profile lives in
  `~/.tor-browser` (RAM).
* Launched by `/usr/local/bin/tor-browser` with `TOR_SKIP_LAUNCH=1` and
  `TOR_SOCKS_PORT=9150`, so it uses the system Tor (its bundled tor could not
  reach the network anyway). No preferences, extensions or themes are changed.
* Consequence: Tor Browser has no control-port access, so the circuit display
  and "New Tor Circuit for this Site" are unavailable. "New Identity" still
  produces new circuits because of `IsolateSOCKSAuth`.
* Updates: the install is read-only; a new Tor Browser arrives with a new
  VOID OS release.

## 5. Storage architecture

| Data | Where | Survives reboot |
| --- | --- | --- |
| System | squashfs on the stick (read-only) | yes (immutable) |
| Session changes | tmpfs overlay in RAM | **no** |
| Logs | journald `Storage=volatile` | **no** |
| Swap | none (`swap.target` masked) | — |
| Core dumps | disabled | — |
| Persistent Storage | LUKS2 partition on the stick, opt-in boot entry | yes, encrypted |
| Internal disks | never auto-mounted; mounting needs admin rights the user does not have | untouched |

See `storage/README.md`.

## 6. Status and dashboard architecture

```
 void-status.timer (60 s) ─▶ void-status.service (root, systemd-sandboxed)
                                 │ real checks: nft ruleset, Tor control socket,
                                 │ /proc, /sys, resolv.conf, release metadata
                                 ▼
                         /run/void/status.json  (0644, schema 1)
                                 │
       ┌─────────────────────────┼──────────────────────────┐
       ▼                         ▼                          ▼
  `void-status` CLI      Privacy Dashboard (Phase 4)   top-bar indicator (Phase 3)
```

Rules enforced in code (`void_status/model.py`, tested in `tests/unit/`):

* A status is `protected` only when the check verified it.
* A check that cannot run reports `unverified`; a missing feature reports
  `not_available`.
* The headline is `protected` only if firewall, Tor, DNS, IPv6 and swap are all
  `protected`.
* A report older than 180 s is shown as `unverified`.
* A crashing check yields `unverified`, never `protected`.

## 7. Languages and privilege separation (plan for Phases 2–4)

| Component | Language | Privilege |
| --- | --- | --- |
| Status probe (`void-status`) | Python 3, stdlib only | root, sandboxed oneshot |
| GTK4/libadwaita apps (Dashboard, Network, Security Center, Storage, Updates, Welcome) | Python + PyGObject | unprivileged |
| Privileged helpers (persistence creation, per-session admin password, bridge configuration) | **Rust** | root, invoked via polkit/D-Bus with a minimal, typed interface |

Privileged code is kept small, written in a memory-safe language and receives
only validated, typed requests. No VOID OS component implements its own
cryptography; LUKS2 (cryptsetup), Tor and OpenPGP (GnuPG) are used.

## 8. Comparison with Tails and Whonix

See `docs/research-tails-whonix.md`. Summary of decisions:

| Topic | Tails | Whonix | VOID OS |
| --- | --- | --- | --- |
| Isolation model | single host, firewall | gateway VM + workstation VM | single host, firewall (Tails-like) |
| Base | Debian | Debian | Debian trixie |
| Persistence | own LUKS-based system | VM disk | live-boot LUKS2 persistence |
| Tor Browser | bundled, AppArmor-confined | bundled | official tarball, signature-pinned; AppArmor profile planned |
| Status UI | Tor connection assistant | Whonix check | `void-status` + Dashboard driven only by real checks |

## 9. Secure Boot

`--uefi-secure-boot enable` makes live-build use Debian's signed shim, GRUB and
kernel. Assessment and caveats: `docs/secure-boot.md`.

## 10. Updates

A live system cannot keep package upgrades across reboots. Security updates
are delivered as **new signed VOID OS releases**. The Update Manager (Phase 4)
will check a signed release manifest over Tor and guide the user through
verifying and writing the new image. The dashboard warns when the running
build is older than 45 days.
