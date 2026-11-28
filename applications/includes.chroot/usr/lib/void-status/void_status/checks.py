"""VOID OS runtime security checks.

Each check inspects the real system state (procfs, sysfs, the nftables
ruleset, the Tor control socket) and returns a CheckResult. All filesystem
access goes through Env so the checks can be unit-tested against a fixture
tree (tests/unit/).
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import subprocess
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .model import CheckResult, State
from .tor_control import TorControl, TorControlError, parse_bootstrap_phase

RunResult = Tuple[int, str]


class Env:
    """Access to the system under test. Override parts of it in tests."""

    def __init__(self, root: str = "/",
                 run: Optional[Callable[[Sequence[str]], RunResult]] = None,
                 tor_getinfo: Optional[Callable[[Iterable[str]], Dict[str, str]]] = None,
                 now: Optional[Callable[[], _dt.datetime]] = None):
        self.root = root
        self._run = run or _subprocess_run
        self._tor_getinfo = tor_getinfo or TorControl(
            socket_path=self.path("/run/tor/control"),
            cookie_path=self.path("/run/tor/control.authcookie")).getinfo
        self._now = now or (lambda: _dt.datetime.now(_dt.timezone.utc))

    def path(self, p: str) -> str:
        return os.path.join(self.root, p.lstrip("/"))

    def read(self, p: str) -> Optional[str]:
        try:
            with open(self.path(p), "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def exists(self, p: str) -> bool:
        return os.path.exists(self.path(p))

    def listdir(self, p: str) -> List[str]:
        try:
            return sorted(os.listdir(self.path(p)))
        except OSError:
            return []

    def run(self, argv: Sequence[str]) -> RunResult:
        return self._run(argv)

    def tor_getinfo(self, keys: Iterable[str]) -> Dict[str, str]:
        return self._tor_getinfo(keys)

    def now(self) -> _dt.datetime:
        return self._now()


def _subprocess_run(argv: Sequence[str]) -> RunResult:
    try:
        proc = subprocess.run(list(argv), stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


# --------------------------------------------------------------------------- helpers

def _cmdline_tokens(env: Env) -> List[str]:
    return (env.read("/proc/cmdline") or "").split()


def _mounts(env: Env) -> List[Tuple[str, str, str]]:
    """(device, mountpoint, fstype) from /proc/mounts."""
    out = []
    for line in (env.read("/proc/mounts") or "").splitlines():
        parts = line.split()
        if len(parts) >= 3:
            out.append((parts[0], parts[1].replace("\\040", " "), parts[2]))
    return out


def _dm_uuid(env: Env, device: str) -> Optional[str]:
    """Return the device-mapper UUID (e.g. 'CRYPT-LUKS2-...') or None."""
    name = os.path.basename(device)
    if device.startswith("/dev/dm-"):
        return (env.read(f"/sys/block/{name}/dm/uuid") or "").strip() or None
    if device.startswith("/dev/mapper/"):
        for blk in env.listdir("/sys/block"):
            if not blk.startswith("dm-"):
                continue
            if (env.read(f"/sys/block/{blk}/dm/name") or "").strip() == name:
                return (env.read(f"/sys/block/{blk}/dm/uuid") or "").strip() or None
    return None


def _is_encrypted_device(env: Env, device: str) -> bool:
    uuid = _dm_uuid(env, device)
    return bool(uuid and uuid.startswith("CRYPT-"))


def _physical_interfaces(env: Env) -> List[str]:
    out = []
    for ifname in env.listdir("/sys/class/net"):
        if ifname == "lo":
            continue
        if not env.exists(f"/sys/class/net/{ifname}/device"):
            continue  # virtual interface
        out.append(ifname)
    return out


def _sysfs(env: Env, ifname: str, attr: str) -> str:
    return (env.read(f"/sys/class/net/{ifname}/{attr}") or "").strip()


def read_release(env: Env) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in (env.read("/etc/void-release") or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip().strip('"')
    return out


# --------------------------------------------------------------------------- checks

def check_firewall(env: Env, ctx: dict) -> CheckResult:
    title = "Firewall"
    rc, out = env.run(["nft", "-j", "list", "ruleset"])
    if rc != 0 or not out.strip():
        return CheckResult("firewall", title, State.UNVERIFIED,
                           "The firewall ruleset could not be read.",
                           ["`nft -j list ruleset` failed (root required)."])
    try:
        items = json.loads(out).get("nftables", [])
    except (ValueError, AttributeError):
        return CheckResult("firewall", title, State.UNVERIFIED,
                           "The firewall ruleset could not be parsed.")

    chains = {}
    output_rules = []
    for item in items:
        chain = item.get("chain")
        if chain and chain.get("family") == "inet" and chain.get("table") == "void":
            chains[chain.get("name")] = chain
        rule = item.get("rule")
        if rule and rule.get("family") == "inet" and rule.get("table") == "void" \
                and rule.get("chain") == "output":
            output_rules.append(rule)

    problems = []
    for name, hook in (("input", "input"), ("output", "output"), ("forward", "forward")):
        chain = chains.get(name)
        if chain is None:
            problems.append(f"chain inet void {name} is missing")
        elif chain.get("hook") != hook or chain.get("policy") != "drop":
            problems.append(f"chain inet void {name} does not drop by default "
                            f"(hook={chain.get('hook')}, policy={chain.get('policy')})")
    if not any('"skuid"' in json.dumps(r) for r in output_rules):
        problems.append("no Tor-only egress rule found in output chain")

    if problems:
        return CheckResult("firewall", title, State.FAILED,
                           "The fail-closed firewall is NOT active.", problems)
    return CheckResult("firewall", title, State.PROTECTED,
                       "Fail-closed: only Tor can reach the network (kill switch active).",
                       ["Default policy drop on input, output and forward.",
                        "IPv6 egress dropped."])


def check_tor(env: Env, ctx: dict) -> CheckResult:
    title = "Tor connection"
    keys = ["version", "status/bootstrap-phase", "status/circuit-established",
            "net/listeners/dns", "net/listeners/socks"]
    try:
        info = env.tor_getinfo(keys)
    except TorControlError as exc:
        ctx["tor_info"] = None
        rc, out = env.run(["systemctl", "is-active", "tor@default.service"])
        if out.strip() == "active":
            return CheckResult("tor", title, State.UNVERIFIED,
                               "Tor is running, but its status could not be read.",
                               [str(exc)])
        return CheckResult("tor", title, State.FAILED,
                           "Tor is not running. No network traffic is possible.",
                           [str(exc)])

    ctx["tor_info"] = info
    phase = parse_bootstrap_phase(info.get("status/bootstrap-phase", ""))
    try:
        progress = int(phase.get("PROGRESS", "0"))
    except ValueError:
        progress = 0
    circuit = info.get("status/circuit-established", "0") == "1"
    details = [f"Tor {info.get('version', 'unknown version')}",
               f"Bootstrap {progress}%: {phase.get('SUMMARY', '')}".strip()]
    if phase.get("WARNING"):
        details.append(f"Tor warning: {phase['WARNING']}")

    if progress >= 100 and circuit:
        return CheckResult("tor", title, State.PROTECTED,
                           "Connected to the Tor network.", details)
    if progress >= 100:
        return CheckResult("tor", title, State.WARNING,
                           "Tor is bootstrapped but has no working circuit.", details)
    return CheckResult("tor", title, State.WARNING,
                       f"Connecting to Tor ({progress}%). Nothing leaves the "
                       "computer until Tor is ready.", details)


def check_dns(env: Env, ctx: dict) -> CheckResult:
    title = "DNS protection"
    resolv = env.read("/etc/resolv.conf")
    if resolv is None:
        return CheckResult("dns", title, State.UNVERIFIED,
                           "/etc/resolv.conf could not be read.")
    servers = [l.split()[1] for l in resolv.splitlines()
               if l.strip().startswith("nameserver") and len(l.split()) > 1]
    outside = [s for s in servers if s != "127.0.0.1"]
    if outside:
        return CheckResult("dns", title, State.FAILED,
                           "The system resolver points outside Tor.",
                           [f"nameserver {s}" for s in outside])
    if not servers:
        return CheckResult("dns", title, State.WARNING,
                           "No DNS resolver configured; name resolution will fail.")

    firewall = ctx.get("results", {}).get("firewall")
    if firewall is None or firewall.state != State.PROTECTED:
        return CheckResult("dns", title, State.FAILED if firewall and
                           firewall.state == State.FAILED else State.UNVERIFIED,
                           "Without the firewall, applications could bypass Tor for DNS.")

    info = ctx.get("tor_info")
    if info is None:
        return CheckResult("dns", title, State.UNVERIFIED,
                           "Tor's DNS listener could not be verified.")
    listeners = info.get("net/listeners/dns", "").replace('"', "").split()
    if "127.0.0.1:53" not in listeners:
        return CheckResult("dns", title, State.FAILED,
                           "Tor's DNSPort is not listening on 127.0.0.1:53.",
                           [f"listeners: {listeners or 'none'}"])
    return CheckResult("dns", title, State.PROTECTED,
                       "All DNS queries are resolved through Tor.",
                       ["resolv.conf -> 127.0.0.1 (Tor DNSPort)",
                        "Direct DNS to other servers is blocked by the firewall."])


def check_ipv6(env: Env, ctx: dict) -> CheckResult:
    title = "IPv6 leak protection"
    if not env.exists("/proc/sys/net/ipv6"):
        return CheckResult("ipv6", title, State.PROTECTED,
                           "IPv6 is disabled in the kernel.")
    disabled = (env.read("/proc/sys/net/ipv6/conf/all/disable_ipv6") or "").strip()
    addrs = [l for l in (env.read("/proc/net/if_inet6") or "").splitlines() if l.strip()]
    if disabled == "1" and not addrs:
        return CheckResult("ipv6", title, State.PROTECTED, "IPv6 is disabled.")
    firewall = ctx.get("results", {}).get("firewall")
    if firewall is not None and firewall.state == State.PROTECTED:
        return CheckResult("ipv6", title, State.WARNING,
                           "IPv6 is enabled in the kernel; the firewall drops IPv6 traffic.",
                           [f"{len(addrs)} IPv6 address(es) configured"])
    return CheckResult("ipv6", title, State.FAILED,
                       "IPv6 is enabled and not blocked by the firewall.")


def check_swap(env: Env, ctx: dict) -> CheckResult:
    title = "Swap"
    swaps = env.read("/proc/swaps")
    if swaps is None:
        return CheckResult("swap", title, State.UNVERIFIED, "/proc/swaps could not be read.")
    devices = [l.split()[0] for l in swaps.splitlines()[1:] if l.strip()]
    if not devices:
        return CheckResult("swap", title, State.PROTECTED, "No swap in use: memory is never written to disk.")
    unsafe = [d for d in devices
              if not d.startswith("/dev/zram") and not _is_encrypted_device(env, d)]
    if unsafe:
        return CheckResult("swap", title, State.FAILED,
                           "Unencrypted swap is active: memory may be written to disk.", unsafe)
    return CheckResult("swap", title, State.PROTECTED,
                       "Only encrypted or in-RAM swap is in use.", devices)


def check_persistence(env: Env, ctx: dict) -> CheckResult:
    title = "Persistent Storage"
    devices = sorted({dev for dev, mnt, _ in _mounts(env)
                      if mnt.startswith("/run/live/persistence/")})
    if not devices:
        if "persistence" in _cmdline_tokens(env):
            return CheckResult("persistence", title, State.INFO,
                               "Requested at boot, but no encrypted volume was unlocked.")
        return CheckResult("persistence", title, State.INFO,
                           "Disabled (default). Nothing is saved after shutdown.")
    unsafe = [d for d in devices if not _is_encrypted_device(env, d)]
    if unsafe:
        return CheckResult("persistence", title, State.FAILED,
                           "Unencrypted persistent storage is in use.", unsafe)
    kinds = sorted({(_dm_uuid(env, d) or "").split("-")[1] for d in devices
                    if (_dm_uuid(env, d) or "").count("-") >= 2})
    return CheckResult("persistence", title, State.PROTECTED,
                       f"Enabled and encrypted ({', '.join(kinds) or 'dm-crypt'}).", devices)


def check_encryption(env: Env, ctx: dict) -> CheckResult:
    title = "Local data encryption"
    results = ctx.get("results", {})
    swap, pers = results.get("swap"), results.get("persistence")
    if swap is None or pers is None:
        return CheckResult("encryption", title, State.UNVERIFIED, "Storage state unknown.")
    if State.FAILED in (swap.state, pers.state):
        return CheckResult("encryption", title, State.FAILED,
                           "Unencrypted data is being written to disk.",
                           [swap.summary, pers.summary])
    if swap.state == State.UNVERIFIED:
        return CheckResult("encryption", title, State.UNVERIFIED, swap.summary)
    if pers.state == State.PROTECTED:
        return CheckResult("encryption", title, State.PROTECTED,
                           "Persistent data is stored only in an encrypted volume.")
    return CheckResult("encryption", title, State.PROTECTED,
                       "No local data is written to disk (amnesic session).")


def check_live(env: Env, ctx: dict) -> CheckResult:
    title = "Live session"
    if "boot=live" not in _cmdline_tokens(env):
        return CheckResult("live", title, State.NOT_AVAILABLE,
                           "Not running as a VOID OS live system.")
    root_fs = None
    for _dev, mnt, fstype in _mounts(env):
        if mnt == "/":
            root_fs = fstype  # last entry for "/" is the visible one
    if root_fs == "overlay":
        return CheckResult("live", title, State.PROTECTED,
                           "Amnesic live session: changes are kept in RAM and erased at shutdown.")
    return CheckResult("live", title, State.WARNING,
                       f"Live boot detected, but the root filesystem is '{root_fs}'.")


def check_apparmor(env: Env, ctx: dict) -> CheckResult:
    title = "Application isolation"
    enabled = (env.read("/sys/module/apparmor/parameters/enabled") or "").strip()
    if enabled != "Y":
        return CheckResult("apparmor", title, State.FAILED, "AppArmor is not enabled.")
    profiles = env.read("/sys/kernel/security/apparmor/profiles")
    if profiles is None:
        return CheckResult("apparmor", title, State.UNVERIFIED,
                           "AppArmor is enabled, but its profiles could not be listed.")
    enforce = [l.rsplit(" (", 1)[0] for l in profiles.splitlines() if l.endswith("(enforce)")]
    complain = [l for l in profiles.splitlines() if l.endswith("(complain)")]
    details = [f"{len(enforce)} profile(s) enforcing, {len(complain)} in complain mode"]
    browser_confined = any("tor-browser" in p or "torbrowser" in p for p in enforce)
    if not enforce:
        return CheckResult("apparmor", title, State.WARNING,
                           "AppArmor is enabled but no profile is enforced.", details)
    if env.exists("/opt/tor-browser") and not browser_confined:
        return CheckResult("apparmor", title, State.WARNING,
                           "AppArmor is enforcing, but Tor Browser is not confined yet.", details)
    return CheckResult("apparmor", title, State.PROTECTED, "AppArmor is enforcing.", details)


def check_integrity(env: Env, ctx: dict) -> CheckResult:
    details = []
    if "verify-checksums" in _cmdline_tokens(env):
        details.append("This boot ran live-boot's boot-medium checksum verification.")
    return CheckResult("integrity", "System integrity", State.UNVERIFIED,
                       "Runtime integrity verification is not implemented yet "
                       "(planned: dm-verity). Use 'Verify integrity of the boot medium' "
                       "in the boot menu.", details)


_EXPECTED_SYSCTL = {
    "kernel/kptr_restrict": ("2",),
    "kernel/dmesg_restrict": ("1",),
    "kernel/randomize_va_space": ("2",),
    "kernel/unprivileged_bpf_disabled": ("1", "2"),
    "kernel/yama/ptrace_scope": ("2", "3"),
    "kernel/kexec_load_disabled": ("1",),
    "fs/protected_symlinks": ("1",),
    "fs/protected_hardlinks": ("1",),
    "fs/suid_dumpable": ("0",),
}
_EXPECTED_CMDLINE = ("init_on_alloc=1", "init_on_free=1", "slab_nomerge",
                     "vsyscall=none", "randomize_kstack_offset=on", "pti=on",
                     "systemd.swap=0", "systemd.gpt_auto=0")


def check_kernel(env: Env, ctx: dict) -> CheckResult:
    title = "Kernel hardening"
    problems, checked = [], 0
    for key, allowed in _EXPECTED_SYSCTL.items():
        value = env.read(f"/proc/sys/{key}")
        if value is None:
            problems.append(f"{key.replace('/', '.')}: unreadable")
            continue
        checked += 1
        if value.strip() not in allowed:
            problems.append(f"{key.replace('/', '.')} = {value.strip()} (expected {'/'.join(allowed)})")
    tokens = _cmdline_tokens(env)
    for param in _EXPECTED_CMDLINE:
        if param not in tokens:
            problems.append(f"boot parameter {param} missing")
    cpuinfo = env.read("/proc/cpuinfo") or ""
    nx = any(l.startswith("flags") and " nx" in l for l in cpuinfo.splitlines())
    if not nx:
        problems.append("CPU does not report the NX (no-execute) flag")
    if checked == 0:
        return CheckResult("kernel", title, State.UNVERIFIED, "Kernel settings could not be read.")
    if problems:
        return CheckResult("kernel", title, State.WARNING,
                           f"{len(problems)} hardening setting(s) not as expected.", problems)
    return CheckResult("kernel", title, State.PROTECTED,
                       "ASLR, NX, memory initialisation and kernel restrictions are active.")


def check_mac(env: Env, ctx: dict) -> CheckResult:
    title = "MAC address"
    active = [i for i in _physical_interfaces(env) if _sysfs(env, i, "operstate") == "up"]
    if not active:
        return CheckResult("mac", title, State.INFO, "No active network interface.")
    # addr_assign_type: 0 permanent, 1 random, 2 stolen, 3 set by userspace
    permanent = [i for i in active if _sysfs(env, i, "addr_assign_type") in ("0", "2")]
    if permanent:
        return CheckResult("mac", title, State.WARNING,
                           "The hardware MAC address is in use on: " + ", ".join(permanent))
    return CheckResult("mac", title, State.PROTECTED,
                       "Randomised MAC address on: " + ", ".join(active))


def check_network(env: Env, ctx: dict) -> CheckResult:
    title = "Network"
    up = [i for i in _physical_interfaces(env)
          if _sysfs(env, i, "operstate") == "up" and _sysfs(env, i, "carrier") == "1"]
    if not up:
        return CheckResult("network", title, State.INFO, "No network connection.")
    kinds = [f"{i} ({'Wi-Fi' if env.exists(f'/sys/class/net/{i}/wireless') else 'wired'})"
             for i in up]
    return CheckResult("network", title, State.INFO, "Connected: " + ", ".join(kinds))


MAX_BUILD_AGE_DAYS = 45


def check_updates(env: Env, ctx: dict) -> CheckResult:
    title = "Last security update"
    release = read_release(env)
    stamp = release.get("VOID_BUILD_DATE")
    if not stamp:
        return CheckResult("updates", title, State.UNVERIFIED, "Build date unknown.")
    try:
        built = _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return CheckResult("updates", title, State.UNVERIFIED, f"Invalid build date: {stamp}")
    if built.tzinfo is None:
        built = built.replace(tzinfo=_dt.timezone.utc)
    age = (env.now() - built).days
    details = [f"VOID OS {release.get('VOID_VERSION', '?')} "
               f"({release.get('VOID_CHANNEL', '?')}), Debian {release.get('VOID_DEBIAN_SUITE', '?')}"]
    if release.get("VOID_CHANNEL") == "experimental":
        details.append("Experimental build: not independently audited.")
    if age > MAX_BUILD_AGE_DAYS:
        return CheckResult("updates", title, State.WARNING,
                           f"This build is {age} days old. Install the latest VOID OS "
                           "release to receive security updates.", details)
    return CheckResult("updates", title, State.INFO,
                       f"Packages from {built.date().isoformat()} ({age} days ago).", details)


def check_tor_browser(env: Env, ctx: dict) -> CheckResult:
    title = "Tor Browser"
    if not env.exists("/opt/tor-browser/Browser"):
        return CheckResult("tor_browser", title, State.NOT_AVAILABLE,
                           "Tor Browser is not included in this build.")
    version = read_release(env).get("VOID_TOR_BROWSER_VERSION", "unknown version")
    return CheckResult("tor_browser", title, State.INFO,
                       f"Official Tor Browser {version} (signature verified at build time).")


SESSION_USER = "void"
ALLOWED_USER_GROUPS = {"netdev"}  # kernel/cmdline.conf live-config.user-default-groups
PRIVILEGED_GROUPS = {"sudo", "wheel", "adm", "root", "disk", "shadow", "debian-tor", "kmem"}


def check_privileges(env: Env, ctx: dict) -> CheckResult:
    title = "Least privilege"
    passwd = env.read("/etc/passwd")
    group = env.read("/etc/group")
    if passwd is None or group is None:
        return CheckResult("privileges", title, State.UNVERIFIED, "Account databases could not be read.")
    problems, warnings = [], []
    for sudo in ("/usr/bin/sudo", "/usr/bin/doas"):
        if env.exists(sudo):
            problems.append(f"{sudo} is installed")
    # pkexec may be pulled in by dependencies; the build removes its setuid bit
    # (dpkg-statoverride), which makes it unusable for privilege escalation.
    if env.exists("/usr/bin/pkexec"):
        try:
            setuid = bool(os.stat(env.path("/usr/bin/pkexec")).st_mode & 0o4000)
        except OSError:
            setuid = True
        if setuid:
            warnings.append("/usr/bin/pkexec is setuid root")
    uid0 = [l.split(":")[0] for l in passwd.splitlines()
            if l.count(":") >= 3 and l.split(":")[2] == "0" and l.split(":")[0] != "root"]
    if uid0:
        problems.append("additional UID 0 account(s): " + ", ".join(uid0))
    shadow = env.read("/etc/shadow")
    if shadow is not None:
        root = next((l.split(":") for l in shadow.splitlines() if l.startswith("root:")), None)
        if root and len(root) > 1 and not root[1].startswith(("!", "*")):
            problems.append("the root account has a usable password")
    member_of = sorted(l.split(":")[0] for l in group.splitlines()
                       if l.count(":") >= 3 and SESSION_USER in l.split(":")[3].split(","))
    extra = [g for g in member_of if g not in ALLOWED_USER_GROUPS]
    privileged = [g for g in extra if g in PRIVILEGED_GROUPS]
    if privileged:
        problems.append(f"{SESSION_USER} is in privileged group(s): " + ", ".join(privileged))
    elif extra:
        warnings.append(f"{SESSION_USER} is in unexpected group(s): " + ", ".join(extra))
    details = [f"{SESSION_USER} groups: {', '.join(member_of) or 'none'}"]
    if shadow is None:
        details.append("root lock state not checked (/etc/shadow unreadable)")
    if problems:
        return CheckResult("privileges", title, State.FAILED,
                           "A way to gain administrator rights exists.", problems + warnings + details)
    if warnings:
        return CheckResult("privileges", title, State.WARNING,
                           "Privileges are wider than expected.", warnings + details)
    if shadow is None:
        return CheckResult("privileges", title, State.UNVERIFIED,
                           "No sudo and no extra UID 0; root lock state unverified.", details)
    return CheckResult("privileges", title, State.PROTECTED,
                       "No sudo, root locked, no administrative group membership.", details)


def check_session_password(env: Env, ctx: dict) -> CheckResult:
    title = "Session password"
    if "boot=live" not in _cmdline_tokens(env):
        return CheckResult("session_password", title, State.NOT_AVAILABLE,
                           "Not a VOID OS live session.")
    if not env.exists("/run/void/session-token-issued"):
        return CheckResult("session_password", title, State.FAILED,
                           "The default live password may still be active "
                           "(void-session-token.service did not run).")
    if env.exists("/run/void/session/token"):
        return CheckResult("session_password", title, State.WARNING,
                           "No session password set yet: the screen lock cannot be "
                           "used. Set one in the dialog shown after login.")
    return CheckResult("session_password", title, State.PROTECTED,
                       "A session password chosen by the user unlocks the screen.")


CHECKS = (
    check_firewall, check_tor, check_dns, check_ipv6, check_swap,
    check_persistence, check_encryption, check_live, check_apparmor,
    check_integrity, check_kernel, check_mac, check_network,
    check_updates, check_tor_browser, check_privileges, check_session_password,
)


def run_all(env: Env) -> List[CheckResult]:
    ctx: dict = {"results": {}}
    results = []
    for check in CHECKS:
        try:
            result = check(env, ctx)
        except Exception as exc:  # a broken check must never look "protected"
            name = check.__name__.replace("check_", "")
            result = CheckResult(name, name, State.UNVERIFIED,
                                 "The check failed to run.", [repr(exc)])
        ctx["results"][result.id] = result
        results.append(result)
    return results
