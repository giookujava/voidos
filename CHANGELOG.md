# Changelog

All notable changes to VOID OS. Format: [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased] — 0.1.0-experimental

### Added
- Repository structure, documentation (README, ARCHITECTURE, SECURITY,
  THREAT-MODEL, BUILD, TESTING, ROADMAP), GPL-3.0 license.
- live-build configuration for Debian trixie amd64: iso-hybrid, GRUB for BIOS
  and UEFI, Debian-signed Secure Boot chain, no installer.
- Boot menu: amnesic default entry, opt-in LUKS2 persistence entry,
  troubleshooting (nomodeset, toram, medium checksum verification).
- Fail-closed nftables firewall (Tor-only egress, IPv6 dropped, no inbound).
- System Tor with stream isolation, DNSPort; resolver forced to Tor;
  NetworkManager privacy settings (random MAC, no connectivity check).
- Hardening: kernel command line, sysctl, module blacklist, no swap, volatile
  journal, no core dumps, locked root, no sudo, masked services.
- GNOME (Wayland) minimal package set with privacy dconf defaults.
- Official Tor Browser fetched and signature-verified at build time; launcher
  using the system Tor.
- `void-status`: real-check engine (15 checks), 60-second systemd timer,
  JSON report, CLI, unit tests.
- Build pipeline: `build/build.sh`, container build, GitHub Actions workflow,
  CycloneDX SBOM, release signing script.
- Tests: static checks, QEMU boot smoke tests (online/offline), in-system
  leak tests.

### Fixed (found by the first CI builds)
- ShellCheck findings SC2154, SC2044, SC2164; static-check script false PASS.
- ISO build failed at `lb chroot_archives chroot remove`: live-build runs
  `apt-get update` with the image's final sources, and `tor+https://`
  sources cannot work without Tor at build time. The image now uses plain
  `https://` sources plus APT's `socks5h://127.0.0.1:9050` proxy, enabled at
  boot via tmpfiles.d (APT still reaches mirrors only through Tor; the
  firewall blocks any other path). `apt-transport-tor` removed.

### Known issues
- See SECURITY.md (KI-1 … KI-9). The ISO has not been built or booted yet.

### Verification performed
- 2026-11-28: partial static checks on the Windows development machine
  (5 passed, 5 skipped for missing tools); secret-scan negative test passed.
  Unit, VM and leak tests not run yet (see TESTING.md).
