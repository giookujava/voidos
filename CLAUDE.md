# CLAUDE.md — VOID OS working guide

Read this first, then `PROGRESS.md` (current state, in Georgian).

## Project

VOID OS: amnesic, Tor-only live OS from a USB stick. Debian trixie +
live-build, GNOME 48 on Wayland, official Tor Browser, fail-closed nftables.
Status: **EXPERIMENTAL, not audited.** Repository: github.com/giookujava/voidos
(public). The local working copy lives in the Claude session's scratch folder.

## Owner's rules (non-negotiable)

* Communicate with the owner **in Georgian**. Code, file names, UI and technical
  docs in **English**.
* **Never merge untested changes into `main`.** A branch reaches `main` only after
  its full CI pipeline (checks + ISO + VM tests) passes, ideally through a PR the
  owner opens. Merges into `main` need the owner's explicit go-ahead.
* Never weaken security to make a test or a design pass. Never disable controls.
* Never claim unverified features are safe / protected; say "Unverified".
* Never call the system "unhackable" or "fully anonymous".
* No paid services. Do not change the owner's computer settings/BIOS/disks.
* Do not publish private data, passwords, keys or tokens. Screenshots stay in
  GitHub Actions **artifacts only** (no publishing job, no `contents: write`).
* Do not start Phase work beyond what the owner approved (Phase 2–4 approved on
  branches; release/Phase 6 not started).
* Do not cancel running builds without need (every push to a branch cancels that
  branch's running run — `concurrency: cancel-in-progress`).
* Never hide failed tests; record real results in TESTING.md / PROGRESS.md.
* 2026-11-28 15:57 UTC: GitHub blocked Actions for the owner ("owner invocation blocked"):
  runs cancelled, new pushes create no runs. Only the owner can resolve it. Ready to run
  once restored: phase2 `39bba20`, phase3 `edf49e7`, phase3/preview `8bddde8` (Design Preview).

## Agreed design (Phase 3) — "Obsidian & Silver"

Style: Linux + macOS + Tails. Minimal, professional; no neon, no cyberpunk, no
purple as main colour, no heavy 3D or gradients.
`#101010` bg · `#181818` secondary · `#262626` surface · `#A8ADB3` silver accent ·
`#F5F5F5` text · `#90949A` secondary text · `#303030` border ·
`#34C759/#FFB340/#FF453A` only for real void-status results.
Colourful app icons, translucent macOS-style dock (Dash to Dock, bottom, fixed,
`#181818` @ 55 %), thin top bar with Privacy Status indicator, Inter font,
libadwaita "slate" accent, wallpaper with silver contours + centred VOID mark,
GRUB theme without images, VOID avatar. See `docs/design-system.md`.
Plymouth splash deferred (LUKS passphrase prompt reliability).

## Architecture decisions (see ARCHITECTURE.md)

* Firewall: only `skuid debian-tor` may send; output policy drop; IPv6 dropped and
  `ipv6.disable=1`; NetworkManager/Tor `Requires=nftables.service` (fail closed).
* DNS: resolv.conf → Tor DNSPort 127.0.0.1:53 (void-resolv.service).
* APT: image sources are plain `https://` (live-build runs apt-get update at build
  time); at runtime APT uses `socks5h://127.0.0.1:9050` via tmpfiles.d. No
  apt-transport-tor.
* Tor Browser: official tarball, OpenPGP key `EF6E286DDA85EA2A4BA7DE684E2C6E8793298290`
  pinned, rollback protection (`scripts/tor-browser-min-version`), runs against
  system Tor (port 9150, TOR_SKIP_LAUNCH).
* No sudo, root locked, session user only in `netdev`; pkexec setuid removed
  (dpkg-statoverride); build fails on setuid sudo/doas/pkexec.
* SR-01 fix: `void-session-token.service` replaces live-config's public "live"
  password with a random token; first-login dialog (`void-session-password`,
  zenity, pty-driven passwd) sets the user's own password.
* `void-status`: real checks only → `/run/void/status.json` every 60 s; anything
  not verifiable is `unverified`/`not_available`. Contract:
  `applications/api/status.schema.json`.
* Persistence: live-boot LUKS2, opt-in boot entry only.
* Privileged helper (Phase 4): Rust daemon `org.voidos.Helper1` via D-Bus + polkit —
  contract only (`applications/api/`).

## Branches

| Branch | Content | Status |
| --- | --- | --- |
| `main` | Phase 1 + firmware tests (merged with owner approval) | builds, VM tests ✅ (BIOS ✅, UEFI firmware IPv6 note) |
| `phase2/security` | SR fixes, SR-01, SHA pinning, setuid inventory, desktop/persistence/GUI/firmware tests | not merged; regression runs ongoing |
| `phase3/design` | design + design test (includes phase2) | not merged |
| `phase4/apps` | dashboard, API contracts (includes phase2) | not merged |

Phase 2 PR: prepare only after phase2's full pipeline is green; give the owner the
compare URL `https://github.com/giookujava/voidos/compare/main...phase2/security`
(no GitHub auth here — cannot create PRs via API).

## CI facts and pitfalls (learned the hard way)

* No GitHub auth on this machine. Job logs and artifacts need sign-in; the only
  readable channel is **check-run annotations** (`/repos/.../check-runs/<job>/annotations`).
  Every test prints its result as `::notice`/`::error` annotations — keep it so.
* Unauthenticated API limit: **60 requests/hour**. Monitors poll ≥ 6–8 min; check
  `https://api.github.com/rate_limit` (free).
* Workflow triggers on every branch push (docs-only changes are `paths-ignore`d).
  Pushing a branch cancels its running run.
* Static checks: verify the **real exit code** (`sh tests/static/run-static-checks.sh > f && ...`),
  never through `| tail` (a CR byte was once pushed that way).
* Git Bash: use `MSYS_NO_PATHCONV=1` for `git show branch:path`; repo has
  `core.longpaths=true`. sed with trailing `\` or `#` in replacements breaks — use
  the Edit tool. Never write literal CR bytes.
* Never use `git checkout -- <file>` on files with uncommitted work.
* The owner downloads artifacts to `C:\Users\giaok\Downloads\`; inspect them in a
  scratchpad folder (unzip there, Read the PNGs).
* Screenshot capture: std VGA gave stale frames; use `virtio-vga`.
* Package names must exist in trixie — check against the Debian index
  (`deb.debian.org/debian/dists/trixie/{main,contrib,non-free-firmware}/binary-amd64/Packages.xz`).

## Tests

Unit (`tests/unit`), static (`tests/static/run-static-checks.sh`), VM:
`boot-smoke.sh online|offline|desktop`, `firmware-boot.sh bios|uefi|uefi-sb`
(pcap leak check, firmware frames separated), `persistence-test.sh` (LUKS2),
`gui-test.py` (QMP + OCR), `design-tour.py` (design checks), in-system
`tests/security/in-vm-leak-test.sh`.
