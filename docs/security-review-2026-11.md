# Internal security review — November 2026 (Phase 2 start)

Scope: the Phase 1 source tree (`main` at `d5f2ad7`). Method: manual review
of every configuration file, hook, script and unit, plus the threat model.
This is an **internal** review by the developers; it does not replace an
independent audit. The ISO had not yet booted when this review was written,
so runtime behaviour is **unverified**.

Severity: Critical / High / Medium / Low. Status: Fixed on `phase2/security`
(not yet merged; needs an ISO build + VM tests), Open, Accepted.

## Findings

| ID | Sev. | Area | Finding | Status |
| --- | --- | --- | --- | --- |
| SR-01 | High | Desktop | Session password is live-config's public default; screen lock is not a real barrier (= KI-1) | Open — needs Welcome Screen (Phase 3); design in `docs/applications.md` |
| SR-02 | High | Supply chain | **Tor Browser rollback:** the signature proves authenticity, not freshness. Whoever controls the release index could serve an older, validly signed, vulnerable version | **Fixed:** minimum version `scripts/tor-browser-min-version`, index version must match the tarball name |
| SR-03 | Medium | Supply chain | Signature check only looked for `VALIDSIG`; expired/revoked-key signatures were not rejected explicitly | **Fixed:** require `GOODSIG` + `VALIDSIG` by the pinned primary key; reject `EXPSIG`, `EXPKEYSIG`, `REVKEYSIG`, `BADSIG`, `ERRSIG`, `NO_PUBKEY` |
| SR-04 | Medium | Storage | `swap.target` masked, but systemd could still activate swap from fstab or GPT auto-discovery on internal disks | **Fixed:** `systemd.swap=0 systemd.gpt_auto=0` on the kernel command line; `void-status` verifies both |
| SR-05 | Medium | Privileges | Session user was in `audio`, `video`, `plugdev`: grants device access also to processes outside the active session | **Fixed:** only `netdev`; active-session access comes from logind ACLs |
| SR-06 | Medium | Hardening | CPU microcode not explicitly installed; several side-channel mitigations depend on it | **Fixed:** `intel-microcode`, `amd64-microcode` |
| SR-07 | Medium | Isolation | Tor Browser has no AppArmor profile (= KI-2) | Open — profile must be developed against a booted image (complain mode first) |
| SR-08 | Medium | Kernel | Unprivileged user namespaces stay enabled (needed by the Firefox sandbox); they are a frequent kernel LPE entry point | Accepted for now; re-evaluate with a Tor Browser AppArmor profile that alone may use userns |
| SR-09 | Medium | Network | No time synchronisation (= KI-3) | Open |
| SR-10 | Medium | Supply chain | GitHub Actions pinned by tag, container base image by tag | Open — pin to commit SHA / image digest before a release |
| SR-11 | Medium | Testing | No dependency vulnerability scan | **Fixed:** `scripts/check-vulnerabilities.py` (Debian Security Tracker, dpkg version comparison, unit-tested), run by `build.sh`, report shipped with the ISO |
| SR-12 | Low | Status probe | `void-status.service` lacked `ProtectKernelTunables`/`ProtectKernelLogs` | **Fixed** (and documented why `PrivateNetwork` must not be used) |
| SR-13 | Low | Testing | Nothing prevented `kernel/cmdline.conf` and `void-status` expectations from drifting apart | **Fixed:** static check #11 |
| SR-14 | Low | Testing | Nothing prevented a hook from adding setuid programs | **Fixed:** static check #12 |
| SR-15 | Low | Boot | GRUB menu entries can be edited at boot (e.g. `init=/bin/sh`) | Accepted: whoever controls the boot already controls that session; persistence stays encrypted. Documented |
| SR-16 | Low | Tor Browser | No control-port access: circuit display and "new circuit for this site" unavailable (= KI-7) | Open |
| SR-17 | Info | Network | Firewall review: output policy drop, only `skuid debian-tor` egress, IPv6 dropped, loopback limited to Tor ports, DHCP limited to privileged ports, no inbound | No change needed |
| SR-18 | Info | Tor | torrc review: stream isolation on both SOCKS ports, DNSPort loopback-only, no TransPort, no ControlPort over TCP | No change needed; `Sandbox 1` to be evaluated on a booted image |

## Encrypted storage review

* LUKS2 via cryptsetup defaults (AES-XTS-512, Argon2id) — no custom crypto. ✔
* Persistence is only requested by the separate boot entry, with
  `persistence-encryption=luks`, so live-boot refuses unencrypted volumes on
  that entry. ✔ (unverified at runtime)
* `void-status` reports unencrypted persistence or swap as **failed** (unit-tested). ✔
* Open: passphrase policy and backup tool (Phase 4); Argon2id memory cost must
  fit small-RAM machines (test on 4 GB).

## Package and update signatures

* APT: Debian archive signatures, enforced by default (`--apt-secure` not
  disabled). ✔
* Boot chain: Debian-signed shim/GRUB/kernel. ✔
* Tor Browser: pinned OpenPGP key + rollback protection (SR-02, SR-03). ✔
* VOID OS releases: SHA-256 checked in CI (`sha256sum -c`) after build and
  after artifact transfer; OpenPGP release signing script exists, release key
  not created yet (Phase 6).

## Priorities for the rest of Phase 2

1. **Boot-verify** the `phase2/security` changes (ISO build + VM tests), then merge.
2. SR-01 session password (Welcome Screen) — highest remaining risk.
3. SR-07 Tor Browser AppArmor profile (complain → enforce, with denial tests).
4. SR-09 time synchronisation over Tor.
5. SR-10 pin actions and base image.
6. RAM wipe at shutdown (KI-5), dm-verity evaluation (KI-6).
