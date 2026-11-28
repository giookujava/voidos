# VOID OS design system (Phase 3)

Style: Linux + macOS + Tails. Theme: **Obsidian & Silver**
(`branding/palette.json`). Real system components only — GNOME Shell,
libadwaita, GRUB — no web-based simulation.

Priority rule: security > stability > function > design. Design never
changes a privacy default or Tor Browser.

## Tokens

| Token | Value | Use |
| --- | --- | --- |
| bg-primary | `#101010` | desktop, GRUB background |
| bg-secondary | `#181818` | dock, panels |
| surface | `#262626` | cards, rows |
| accent-silver | `#A8ADB3` | logo, focus, progress |
| text-primary | `#F5F5F5` | text |
| text-secondary | `#90949A` | secondary text, unverified state |
| border | `#303030` | separators |
| success / warning / error | `#34C759` / `#FFB340` / `#FF453A` | **only** real `void-status` results |

Typography: **Inter** (fonts-inter) 11 pt UI, DejaVu Sans Mono for code,
Unifont in GRUB (the only font GRUB ships). Accent: libadwaita/GNOME Shell
**slate** (built-in neutral accent, GNOME ≥ 47) — matches silver without a
custom Shell theme.

## Components

| Component | Implementation | Status (branch `phase3/design`) |
| --- | --- | --- |
| Desktop theme | Dark scheme + slate accent + Inter (`desktop/…/10-void-appearance`) | Implemented, not boot-tested |
| Wallpaper | `/usr/share/backgrounds/void-os/void-os-dark.svg`: obsidian radial base, silver contour lines, centred mark | Implemented |
| Application icons | VOID apps: `hicolor/scalable/apps/org.voidos.*.svg` (flat colour, rounded square, one soft highlight). Other apps keep their upstream icons | Implemented (6 icons) |
| Dock | Dash to Dock (Debian package), bottom, fixed, 55 % translucent `#181818`, 44 px icons, dots | Implemented, not boot-tested |
| Top bar | GNOME top bar (date/time, network, sound, battery) + **VOID Privacy Status** extension reading `/run/void/status.json` | Implemented, not boot-tested |
| Boot screen | GRUB theme: solid `#101010`, "VOID OS / Privacy by Design", silver timeout bar; no images | Implemented, not boot-tested |
| Boot splash (Plymouth) | **Deferred.** The LUKS persistence passphrase is asked in the initramfs; a custom Plymouth theme that mishandles password prompts would lock users out. Needs a tested theme with a password callback | Planned |
| Lock screen | GNOME lock screen; wallpaper, no notification content (`show-in-lock-screen=false`) | Uses GNOME (KI-1 password issue still open) |
| Application launcher | GNOME overview / "Show Apps" grid (dock button) | Uses GNOME |
| System Settings | GNOME Settings; VOID-specific settings live in the VOID apps (Phase 4) | Uses GNOME |
| Welcome Screen | GTK4/libadwaita app — specification in `docs/applications.md` | Planned (Phase 4 branch) |
| Privacy Dashboard UI | GTK4/libadwaita app — `phase4/apps` | Prototype |

## Why no custom GNOME Shell CSS theme

A full Shell theme needs the *user-theme* extension and breaks with almost
every GNOME release; a broken Shell is a stability and security problem (the
lock screen is part of the Shell). The built-in dark style + slate accent +
translucent dock gives the intended look with upstream-maintained code.

## Animation

GNOME's own animations (enabled), dock animation 0.2 s. No custom effects.
