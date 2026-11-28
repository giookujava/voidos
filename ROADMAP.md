# VOID OS Roadmap

Rule: a phase is complete only when its tests pass. No phase starts while a
Critical issue from the previous one is open.

## Phase 1 — Foundation (in progress)

- [x] Technical research (Tails, Whonix, live-build, Tor Browser integration)
- [x] Threat Model (THREAT-MODEL.md)
- [x] Architecture (ARCHITECTURE.md)
- [x] Repository structure and documentation
- [x] live-build configuration (Debian trixie, BIOS + UEFI, Secure Boot chain)
- [x] Fail-closed nftables firewall, Tor, DNS via Tor, IPv6 off, MAC randomisation
- [x] Base hardening (sysctl, kernel cmdline, module blacklist, no swap, volatile logs, no sudo)
- [x] `void-status` real-check engine + unit tests
- [x] Build pipeline (container, CI), SBOM, release signing script
- [x] **First ISO build** (GitHub Actions, 2026-11-28)
- [x] QEMU boot tests (offline + online) passing (direct-kernel boot, multi-user.target)
- [ ] Firmware boot tests BIOS / UEFI / UEFI Secure Boot (branch `phase1/firmware-boot-tests`, awaiting merge)
- [ ] Graphical session (GNOME) and Tor Browser checked in a VM
- [ ] In-system leak tests passing
- [ ] Fix whatever the first boot reveals (minimal GNOME package set is the main risk)

## Phase 2 — Security

- [ ] AppArmor profile for Tor Browser (KI-2)
- [ ] Time synchronisation over Tor (KI-3)
- [ ] RAM wipe at shutdown (KI-5)
- [ ] dm-verity evaluation for the squashfs (KI-6)
- [ ] Filtered control-port access for Tor Browser (KI-7)
- [ ] `void-persistence` CLI + Rust privileged helper
- [ ] Kill-switch test with Tor stopped; setuid inventory; AppArmor denial tests
- [ ] `systemd-analyze security` review of all VOID OS units
- [ ] Bluetooth / camera / microphone toggles with explicit consent

## Phase 3 — Desktop & Branding

- [ ] Welcome Screen: language, keyboard, optional per-session admin password, session lock password (fixes KI-1), persistence unlock
- [ ] GNOME Shell theme (Obsidian & Silver), libadwaita accent, thin top bar
- [ ] Dock (Dash to Dock, translucent), Privacy Status indicator in the top bar
- [ ] Wallpaper (black/silver abstract with centred mark), GRUB theme, boot splash
- [ ] Icons (natural, consistent, colourful)
- [ ] Lock screen, shutdown menu, About VOID OS

## Phase 4 — Applications (GTK4 / libadwaita)

- [ ] Privacy Dashboard (reads `/run/void/status.json`)
- [ ] Network Manager front-end with bridge configuration (KI-4)
- [ ] Security Center
- [ ] Persistent Storage Manager (create, unlock, backup, passphrase policy)
- [ ] Update Manager (signed release manifest over Tor)
- [ ] Notifications for security state changes

## Phase 5 — Testing

- [ ] Full automated suite in CI on every change
- [ ] Hardware compatibility matrix (BIOS, UEFI, Secure Boot)
- [ ] Dependency vulnerability scanning against the SBOM
- [ ] Reproducible builds (snapshot.debian.org, pinned image digest)
- [ ] Preparation for an independent security audit

## Phase 6 — Release

- [ ] Release signing key ceremony; publish the public key
- [ ] Final ISO, SHA-256, OpenPGP signatures
- [ ] User documentation (incl. docs/usb-windows.md)
- [ ] Update mechanism live
