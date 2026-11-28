# Building VOID OS

The ISO is built with Debian **live-build** on **Debian trixie (amd64)**, as
root. The build downloads roughly 1.5 GB of packages plus Tor Browser.

## Requirements

| | Minimum |
| --- | --- |
| OS | Debian trixie amd64 — native, WSL2, VM, or the provided container |
| Free disk | 25 GB |
| RAM | 4 GB (8 GB recommended) |
| Network | HTTPS access to `deb.debian.org`, `aus1.torproject.org`, `dist.torproject.org` |
| Time | 30–90 minutes |

## Option A — container (recommended, any Linux host)

```sh
sh build/container-build.sh
```

Uses Podman or Docker with `--privileged` (live-build must mount `/proc` and
chroot). Output: `releases/<version>/`.

## Option B — native Debian trixie / WSL2 / VM

```sh
sudo apt install live-build debootstrap ca-certificates curl gnupg python3 \
                 shellcheck nftables tor dconf-cli xz-utils git
sudo sh build/build.sh
```

## Option C — GitHub Actions

Push the repository to GitHub and run the **build-iso** workflow
(`.github/workflows/build-iso.yml`, manual trigger). It runs unit and static
checks, builds the ISO in the container, runs the QEMU boot tests and uploads
the ISO, SBOM and build log as a workflow artefact.

## Windows hosts

live-build does not run on Windows itself. Use one of:

1. **WSL2 + Debian**: enable CPU virtualisation (Intel VT-x / AMD-V) in the
   BIOS/UEFI, then in an administrator PowerShell run `wsl --install -d Debian`,
   upgrade it to trixie if needed, and follow Option B inside it. Keep the
   repository inside the WSL filesystem (`~/void-os`), not under `/mnt/c`
   (NTFS breaks file permissions and is slow).
2. **A Debian trixie VM** (VMware Workstation, VirtualBox, Hyper-V) with ≥ 25 GB disk.
3. **GitHub Actions** (Option C).

> If your network blocks Tor Project domains, `scripts/fetch-tor-browser.sh`
> cannot download Tor Browser: build in CI (Option C) or on another network,
> and expect to need bridges when *using* VOID OS on such a network.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `VOID_VERSION` | `0.1.0-experimental` | version string in the ISO name and `/etc/void-release` |
| `VOID_CHANNEL` | `experimental` | `experimental` or `stable` (see SECURITY.md release criteria) |
| `VOID_MIRROR` | `https://deb.debian.org/debian/` | build-time Debian mirror |
| `VOID_SKIP_TOR_BROWSER` | unset | `1` builds without Tor Browser (development only; the dashboard then reports it as Not Available) |

## What the build does

1. Runs the unit tests and static checks — any failure stops the build.
2. Assembles `build/work/` from the modules (see ARCHITECTURE.md §2).
3. Downloads Tor Browser and verifies its signature against the pinned key.
4. Writes `/etc/void-release` (version, build date, git commit, Tor Browser version).
5. Runs `lb config` + `lb build` (log: `build/logs/`).
6. Verifies the result: no unsubstituted GRUB placeholders, no forbidden
   packages (`sudo`, `openssh-server`, `avahi-daemon`, `cups`).
7. Writes `releases/<version>/`: ISO, CycloneDX SBOM, package list, `SHA256SUMS`.

## Signing a release

```sh
VOID_SIGNING_KEY=<fingerprint> sh scripts/sign-release.sh releases/<version>
```

The private key stays in the release manager's keyring (preferably a hardware
token). CI never signs.

## Reproducibility (planned)

Pin the container base image by digest, build against a fixed
`snapshot.debian.org` timestamp and set `SOURCE_DATE_EPOCH`, then compare two
independent builds. Tracked in ROADMAP.md.
