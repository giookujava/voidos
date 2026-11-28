# Security Policy

## Status

**VOID OS is an EXPERIMENTAL BUILD.** It has not been independently audited
and the Phase 1 image has not yet passed its VM test suite. Do not rely on it
where your safety depends on anonymity. For that, use
[Tails](https://tails.net/) or [Whonix](https://www.whonix.org/) today.

VOID OS does not claim to be "unhackable" or to provide "complete anonymity".
See THREAT-MODEL.md for what it protects against and what it does not.

## Principles (non-negotiable)

* No telemetry, analytics, crash reporting or advertising trackers.
* No backdoors, hidden accounts or hidden administrative access. The build
  fails if a second UID-0 account or `sudo` appears in the image.
* No secret keys in the source tree (checked by `tests/static`).
* No home-grown cryptography: LUKS2/cryptsetup, Tor, GnuPG only.
* Tor's security mechanisms and Tor Browser's privacy defaults are not
  changed without an independent technical review.
* Security is preferred over speed, features and visual design.
* Failed tests are reported, never hidden.

## Reporting a vulnerability

A private reporting channel (security contact and OpenPGP key) must be set up
before the first public release. Until then, report issues privately to the
project maintainer; do not open public issues for vulnerabilities.

## Known issues (Phase 1)

| ID | Severity | Issue | Plan |
| --- | --- | --- | --- |
| KI-1 | High | The session password is live-config's publicly known default (`live`), so the automatic screen lock only stops casual access | Welcome Screen sets a per-session password (Phase 3) |
| KI-2 | Medium | Tor Browser has no dedicated AppArmor profile (`void-status` reports this as a warning) | Phase 2 |
| KI-3 | Medium | No time synchronisation; a badly wrong hardware clock can prevent Tor from bootstrapping | Time sync over Tor (Phase 2) |
| KI-4 | Medium | Bridges (obfs4, Snowflake) are installed but must be configured by hand in `/etc/tor/torrc`, which requires root | Bridge UI + Rust helper (Phase 4) |
| KI-5 | Medium | RAM is not wiped at shutdown (partly mitigated by `init_on_free=1`) | Phase 2 |
| KI-6 | Medium | No runtime integrity verification (dm-verity); only a boot-menu medium checksum check | Phase 2 evaluation |
| KI-7 | Low | Tor Browser cannot show its circuit display (no control-port access) | Evaluate a filtered control port (Phase 2) |
| KI-8 | Low | Captive portals (hotel Wi-Fi login pages) are not supported | By design for now |
| KI-10 | Medium | UEFI firmware with network boot enabled can send packets (observed: IPv6) with the real MAC address **before** VOID OS boots; the OS cannot prevent this | Document in docs/usb-windows.md: disable network boot / PXE in the firmware settings |
| KI-9 | — | VM boot tests pass (firewall, Tor, DNS, IPv6, swap, live session, kernel, MAC verified by void-status in QEMU), but boot loaders, Secure Boot, GNOME, Tor Browser, persistence and real hardware are still unverified | Firmware tests, in-system leak tests, hardware tests |

## Release criteria

A build may drop the "Experimental" label only when:

1. All tests in TESTING.md pass on the release candidate, with results published.
2. No open Critical or High issue.
3. Release artefacts are signed with the project's release key and the SBOM is published.
4. An independent security review has been completed and its findings addressed.

## Supported versions

Only the latest release receives fixes. Old images are not patched: update by
writing the newest release to your USB stick.
