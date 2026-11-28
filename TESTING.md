# Testing VOID OS

All security tests run only in an **isolated, authorised test environment**
(a VM or a dedicated test machine on a network you control). Results are
recorded below as they are — failures are never removed.

## Test suites

| Suite | Command | Runs on | Gate |
| --- | --- | --- | --- |
| Unit tests (`void-status` logic) | `python3 -I -m unittest discover -s tests/unit -t tests/unit -v` | any host with Python 3 | build |
| Static checks | `sh tests/static/run-static-checks.sh` | Linux; as root for nftables | build |
| VM boot, offline (Network Failure Test) | `sh tests/vm/boot-smoke.sh <iso> offline` | Linux + QEMU | release |
| VM boot, online (Tor bootstrap) | `sh tests/vm/boot-smoke.sh <iso> online` | Linux + QEMU + Internet | release |
| In-system leak tests | `sh /usr/share/doc/void-os/tests/in-vm-leak-test.sh` (as user `void`) | inside VOID OS | release |

## Coverage of the required tests

| Required test | Covered by | Status |
| --- | --- | --- |
| IP Leak Test | in-vm-leak-test.sh (direct HTTPS/TCP must fail; Tor check API must report `IsTor:true`) | Implemented, not yet run |
| DNS Leak Test | in-vm-leak-test.sh (UDP 53 to 9.9.9.9 must fail; resolv.conf Tor-only); unit tests for dns check | Implemented, not yet run |
| IPv6 Leak Test | in-vm-leak-test.sh; boot-smoke `ipv6=protected`; unit tests | Implemented, not yet run |
| Firewall Test | static `nft -c`; boot-smoke `firewall=protected`; unit tests (missing table / accept policy ⇒ failed) | Implemented, not yet run |
| Network Failure Test | boot-smoke `offline`: Tor and overall must **not** be `protected` | Implemented, not yet run |
| Kill Switch Test | in-vm-leak-test.sh with Tor running; planned: stop Tor (`systemctl stop tor`, needs a test-only root shell) and repeat — all egress must still fail | Partially implemented |
| Encryption Test | unit tests (LUKS2 detection, unencrypted persistence/swap ⇒ failed); planned VM test with a LUKS2 persistence disk | Partially implemented |
| Application Isolation Test | void-status `apparmor` check; planned: AppArmor denial tests for Tor Browser | Planned (Phase 2) |
| Permissions Test | in-vm-leak-test.sh (control cookie unreadable, no privileged groups) | Implemented, not yet run |
| Privilege Escalation Prevention | build-time: no sudo, no extra UID 0; in-vm-leak-test.sh; planned: setuid inventory diff | Partially implemented |
| Update Signature Verification | fetch-tor-browser.sh aborts on bad signature; APT verifies Debian signatures; planned: negative test with a tampered tarball | Partially implemented |
| USB Boot Test | manual on real hardware (BIOS, UEFI, UEFI + Secure Boot) — see checklist below | Planned (Phase 5) |
| Shutdown and Reboot Test | planned: boot, create a file, reboot, verify it is gone (amnesia) | Planned |
| Persistent Storage Test | planned: VM with a second disk holding a LUKS2 `persistence` volume | Planned |
| Dependency Vulnerability Scanning | planned: `debsecan` / OSV scan against the SBOM | Planned |
| Supply Chain Security | signature-pinned Tor Browser, APT signatures, SBOM, build logs; planned: action SHA pinning, reproducible builds | Partially implemented |
| Static Code Analysis | ShellCheck, Python compile; planned: Bandit, Clippy (Rust) | Partially implemented |
| Integration Tests | boot-smoke (online/offline) | Implemented, not yet run |

## Manual hardware checklist (USB Boot Test)

For each machine: record model, firmware mode, Secure Boot on/off, result.

- [ ] Boots in UEFI mode with Secure Boot **on**
- [ ] Boots in UEFI mode with Secure Boot off
- [ ] Boots in legacy BIOS mode
- [ ] Wi-Fi and Ethernet work; MAC address differs from the hardware address (`void-status` → MAC = protected)
- [ ] Internal disks are not mounted automatically
- [ ] Shutdown leaves no file on internal disks
- [ ] Windows still boots normally afterwards

## Results log

| Date | Build | Suite | Result | Notes |
| --- | --- | --- | --- | --- |
| 2026-11-28 | source tree (no ISO yet) | static checks (Git Bash on Windows) | 5 passed, 0 failed, **5 skipped** | Passed: shell syntax (18 files), secret scan, LF endings, hook conventions, amnesic default entry. Skipped (tools missing): ShellCheck, Python compile, `nft -c`, `tor --verify-config`, `dconf compile` |
| 2026-11-28 | source tree | secret-scan negative test (planted dummy key header) | passed (detected, exit 1) | First run found 2 bugs in the check script itself (options after `--` gave a false PASS; Windows `python3` stub detected as Python) — fixed |
| 2026-11-28 | — | unit tests, VM boot tests, leak tests (dev machine) | **Not run** | Dev machine has no Python, Linux or QEMU (see BUILD.md) |
| 2026-11-28 | CI run 46141970054, `9ab17cc` | unit tests | passed | GitHub Actions |
| 2026-11-28 | same | static checks (container, all tools present) | 10 passed, 0 failed, 0 skipped | ShellCheck, compile, `nft -c`, `tor --verify-config`, `dconf compile`, secrets, LF, hooks, amnesic default |
| 2026-11-28 | `void-os-0.1.0-experimental+12-amd64.iso` | `sha256sum -c` after build and after artifact transfer | passed | `87a3cebb9788579370dc325e1f6249b8b6156509e634280fbfad848de0d5a897` |
| 2026-11-28 | same | boot-smoke **offline** (Network Failure Test) | **passed** | `overall=warning tor=warning` (not protected, as required); firewall, ipv6, swap, live, encryption = protected |
| 2026-11-28 | same | boot-smoke **online** (Tor bootstrap) | **passed** | `overall=protected`; firewall, tor, dns, ipv6, swap, encryption, live, kernel, mac = protected; apparmor = warning (KI-2); integrity = unverified (KI-6) |

Limits of these VM results: boot-smoke passes the kernel directly to QEMU and
boots `multi-user.target` — it does **not** exercise BIOS/UEFI boot loaders,
Secure Boot, the GNOME desktop or Tor Browser. The firmware tests
(`tests/vm/firmware-boot.sh`, branch `phase1/firmware-boot-tests`) and the
in-system leak tests have not run against an ISO yet.
