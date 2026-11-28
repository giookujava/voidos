# VOID OS Threat Model

Version 0.1 (Phase 1) — **Experimental. Not independently audited.**

This document states what VOID OS tries to protect, against whom, how, and —
just as important — what it does **not** protect against. VOID OS does not
make anyone "100 % anonymous" and is not "unhackable". Statements in the UI
and documentation must stay consistent with this file.

## 1. Assets

| ID | Asset | Why it matters |
| --- | --- | --- |
| AS1 | Real IP address / physical location | Primary deanonymisation vector |
| AS2 | Content and destinations of network traffic | Reveals activity and contacts |
| AS3 | Local files, documents, clipboard | Personal / sensitive data |
| AS4 | Credentials (KeePassXC database, session passwords) | Account takeover |
| AS5 | Encrypted Persistent Storage contents | Long-lived personal data |
| AS6 | Device identifiers (MAC address, hostname, time zone, hardware IDs) | Link sessions to a person or device |
| AS7 | Traces on the host computer (disk writes, swap, logs) | Forensic evidence of use |
| AS8 | Integrity of the VOID OS image and updates | Everything else depends on it |

## 2. Adversaries

| ID | Adversary | Capabilities assumed |
| --- | --- | --- |
| A1 | Local network observer (Wi-Fi operator, ISP, workplace network) | Sees and modifies all local traffic, runs DHCP/DNS, may block Tor |
| A2 | Destination websites and trackers | Fingerprinting, cookies, correlation across sites |
| A3 | Remote attacker exploiting an application (e.g. a malicious website exploiting the browser) | Code execution as the session user |
| A4 | Physical access while the computer is off (stolen / seized USB stick or computer) | Unlimited offline analysis |
| A5 | Physical access while VOID OS is running | Use of an unlocked session, cold-boot, DMA ports |
| A6 | Malicious Tor relays (guard or exit) | Exit sees unencrypted traffic; colluding relays attempt correlation |
| A7 | Supply-chain attacker | Compromised mirror, package, Tor Browser download or build host |
| A8 | Global passive adversary | Observes large parts of the Internet simultaneously |
| A9 | Compromised hardware / firmware (BIOS/UEFI implant, hardware keylogger, Intel ME/AMD PSP abuse) | Below the operating system |

## 3. Trust boundaries

```
 ┌───────────────────────────── untrusted ─────────────────────────────┐
 │ Internet · local network (A1) · Tor relays (A6) · websites (A2)     │
 └─────────────────────────────────▲───────────────────────────────────┘
                                   │  only Tor protocol, only from user debian-tor
 ┌───────────── TB1: nftables fail-closed firewall (network/) ─────────┐
 │  tor daemon (user debian-tor, AppArmor system_tor)                   │
 │    ▲ SOCKS 127.0.0.1:9050/9150, DNSPort 127.0.0.1:53                 │
 ├───────────── TB2: user ↔ system (no sudo, root locked) ─────────────┤
 │  session user "void": Tor Browser, KeePassXC, Files, Terminal …      │
 │    TB3: application sandboxes (Firefox sandbox; AppArmor profiles)   │
 ├───────────── TB4: RAM ↔ disk ───────────────────────────────────────┤
 │  overlay root in RAM (amnesic) │ optional LUKS2 persistence volume   │
 ├───────────── TB5: OS ↔ boot chain ──────────────────────────────────┤
 │  shim → GRUB → Linux (Debian-signed, Secure Boot capable)            │
 ├───────────── TB6: OS ↔ hardware / firmware (TRUSTED, unverifiable) ─┤
 └──────────────────────────────────────────────────────────────────────┘
```

## 4. Threats and mitigations

Status: **Implemented** (in the build, verified only after the VM tests pass),
**Planned**, **Not mitigated** (accepted / out of scope).

| # | Threat | Adv. | Mitigation | Status |
| --- | --- | --- | --- | --- |
| T1 | An application connects directly, revealing the real IP | A1, A3 | nftables output policy drop; only `debian-tor` may send; reject for everyone else | Implemented |
| T2 | Tor crashes and traffic falls back to the clear | A1 | No fallback route exists: the firewall is the kill switch. NetworkManager and Tor `Requires=nftables.service` (no network if the firewall fails to load) | Implemented |
| T3 | DNS queries leak to the local resolver | A1 | `/etc/resolv.conf` → Tor DNSPort; NetworkManager `dns=none`; firewall blocks port 53 egress | Implemented |
| T4 | IPv6 bypasses the IPv4 rules | A1 | `ipv6.disable=1`; `inet` table drops all IPv6 egress; NetworkManager `ipv6.method=disabled` | Implemented |
| T5 | Linking sessions through the MAC address / hostname / time zone | A1, A2 | Random MAC per connection, hostname `localhost`, no DHCP hostname, UTC | Implemented |
| T6 | Captive-portal / connectivity checks leak outside Tor | A1 | NetworkManager connectivity check disabled; no "unsafe browser" | Implemented (captive portals unsupported) |
| T7 | Browser fingerprinting and tracking | A2 | Official, unmodified Tor Browser; default settings untouched; no extra extensions | Implemented (bundled at build time) |
| T8 | Browser exploit leads to code execution | A3 | Firefox content sandbox; AppArmor; no sudo, root locked, `ptrace_scope=2` | Partially — **no Tor Browser AppArmor profile yet** |
| T9 | Compromised app as the user exfiltrates data through Tor | A3 | Not preventable once code runs as the user; limited by stream isolation and the absence of root | **Not mitigated** |
| T10 | Compromised app as root reveals the real IP (e.g. by changing firewall rules) | A3 | Least privilege: no sudo, no setuid helpers added by VOID OS, kernel hardening | Partially — a kernel/root exploit defeats the single-host design (see §6) |
| T11 | Privilege escalation to root | A3 | No sudo, locked root, hardened sysctls, minimal packages, masked services | Implemented (best effort) |
| T12 | Forensic recovery after shutdown | A4 | Amnesic overlay in RAM, no swap (masked), journald volatile, no core dumps, internal disks never auto-mounted | Implemented |
| T13 | Reading Persistent Storage from a seized stick | A4 | LUKS2 (Argon2id), opt-in only, separate boot entry | Implemented at boot level; management tool Planned |
| T14 | Weak / lost persistence passphrase | A4 | Passphrase policy and loss warning in the storage tool | Planned |
| T15 | Unattended unlocked session | A5 | Automatic screen lock after 5 min | Implemented — **but the Phase 1 session password is the known live-config default (KI-1)** |
| T16 | Cold-boot attack on RAM | A5 | `init_on_free=1` limits stale data; RAM wipe on shutdown | Planned (RAM wipe); partially mitigated |
| T17 | DMA attack through external ports | A5 | FireWire modules disabled; IOMMU strict mode | Partially (Thunderbolt depends on firmware IOMMU support) |
| T18 | Malicious Debian package / mirror | A7 | APT signature verification (Debian archive keys), Secure Boot chain from Debian | Implemented (inherited from Debian) |
| T19 | Tampered Tor Browser download | A7 | Signature must verify against pinned key `EF6E 286D DA85 EA2A 4BA7 DE68 4E2C 6E87 9329 8290` or the build aborts | Implemented |
| T20 | Tampered VOID OS ISO | A7 | SHA-256 + OpenPGP signature on releases; boot-time medium checksum entry | Implemented (signing key ceremony Planned) |
| T21 | Compromised build host | A7 | Containerised build, SBOM, build logs; reproducible builds | Planned (reproducibility) |
| T22 | Runtime tampering with system files | A3, A5 | Read-only squashfs base; dm-verity | Planned (dm-verity) |
| T23 | Exit relay reads / modifies unencrypted traffic | A6 | Tor Browser HTTPS-Only mode (default) | Partially — plain HTTP sites remain exposed |
| T24 | Traffic correlation by an adversary seeing both ends | A6, A8 | Tor's design (guards) | **Not mitigated** (fundamental Tor limit) |
| T25 | Censorship / blocking of Tor | A1 | obfs4 and Snowflake pluggable transports installed | Partially — bridge configuration UI Planned |
| T26 | Hardware / firmware compromise | A9 | None possible from the OS | **Not mitigated** (out of scope) |
| T27 | Telemetry or crash reports leak identifying data | A2 | No telemetry, GNOME reporting locked off, no crash reporters, no software store | Implemented |
| T28 | Sensitive data written to logs | A3, A4 | Logs only in RAM; VOID OS tools never log secrets | Implemented |
| T29 | Clock skew breaks Tor or fingerprints the system | A1 | Time sync over Tor | Planned (no NTP is used; wrong clocks may prevent bootstrap) |
| T30 | Rollback to an older, validly signed but vulnerable Tor Browser | A7 | Minimum-version pin + version/tarball-name match in `fetch-tor-browser.sh` | Implemented on `phase2/security` |
| T31 | Swap or partitions on internal disks auto-activated by systemd | A4 | `systemd.swap=0`, `systemd.gpt_auto=0`, `swap.target` masked; verified by `void-status` | Implemented on `phase2/security` |
| T32 | Background processes of the user access camera / microphone / removable media | A3 | No `audio`/`video`/`plugdev` membership; device ACLs only for the active session (logind) | Implemented on `phase2/security` |
| T33 | Known, fixed CVEs shipped in the image | A3, A7 | Build-time scan against the Debian Security Tracker; report shipped with each ISO | Implemented on `phase2/security` |
| T34 | Kernel LPE through unprivileged user namespaces | A3 | None yet (Firefox sandbox needs them) | **Not mitigated** — see docs/security-review-2026-11.md SR-08 |
| T35 | The UEFI firmware's own network stack (network boot / PXE) sends packets — observed: IPv6 — with the **hardware MAC** before VOID OS starts | A1 | Outside the OS's control. User guidance: disable network boot / PXE in the firmware settings. VM firmware test separates pre-OS frames from OS frames | **Not mitigated by the OS** (observed in OVMF, 2026-11-28) |

## 5. Assumptions

1. The hardware and firmware are not compromised (A9 is out of scope).
2. The user boots a genuine VOID OS image whose signature they verified.
3. The Debian archive signing keys and the Tor Browser signing key are not
   compromised.
4. The user does not deanonymise themselves (logging into personal accounts,
   sharing identifying files, mixing identities in one session).
5. Tor provides the anonymity properties described in its design documents;
   VOID OS does not modify Tor's security mechanisms.

## 6. Known architectural limitations

* **Single-host design (like Tails, unlike Whonix).** Tor and the applications
  share one kernel. If an attacker obtains root or a kernel exploit, they can
  disable the firewall and learn the real IP. Whonix avoids this by putting
  applications in a separate VM that never knows the real IP. VOID OS accepts
  this trade-off to run directly from a USB stick on ordinary hardware.
* **Using VOID OS is visible.** A1 can see that Tor is used (bridges reduce
  this); anyone with the USB stick can see it is VOID OS and whether an
  encrypted persistence partition exists.
* **Amnesia is not anti-forensics of the host.** VOID OS does not write to
  internal disks, but firmware, the USB stick and network logs can retain
  traces.
* **Experimental status.** Until the release criteria in SECURITY.md are met,
  every protection above must be treated as unverified.

## 7. Review

* 2026-11 internal review: docs/security-review-2026-11.md (findings SR-01 … SR-18).


The threat model is reviewed at the end of every phase and before every
release. Changes are recorded in CHANGELOG.md.
