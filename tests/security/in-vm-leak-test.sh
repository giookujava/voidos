#!/bin/sh
# VOID OS leak / isolation tests. Run INSIDE a booted VOID OS session as the
# normal user, in an isolated test environment you are authorised to use:
#   sh /usr/share/doc/void-os/tests/in-vm-leak-test.sh     (or copy it in)
#
# Covers: IP leak, DNS leak, IPv6 leak, firewall, kill switch (Tor-only
# egress), privilege boundaries. Prints PASS/FAILED per test and never hides
# failures. Requires Tor to be connected for the "through Tor" tests.
set -u

pass=0; fail=0
ok()  { pass=$((pass + 1)); echo "PASS    $1"; }
bad() { fail=$((fail + 1)); echo "FAILED  $1"; }

py() { python3 -I -c "$1"; }

# --- IP leak: direct connections must be blocked --------------------------------
if curl -s --max-time 10 -o /dev/null https://1.1.1.1/; then
	bad "IP leak: direct HTTPS to 1.1.1.1 succeeded"
else
	ok "IP leak: direct HTTPS egress blocked"
fi

if py 'import socket; s=socket.socket(); s.settimeout(8); s.connect(("9.9.9.9", 443))' 2>/dev/null; then
	bad "IP leak: direct TCP to 9.9.9.9:443 succeeded"
else
	ok "IP leak: direct TCP egress blocked"
fi

# --- DNS leak: queries to external resolvers must be blocked --------------------------
dns_probe='import socket,os
q=os.urandom(2)+b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(5)
s.sendto(q,("9.9.9.9",53)); s.recvfrom(512)'
if py "${dns_probe}" 2>/dev/null; then
	bad "DNS leak: query to 9.9.9.9:53 answered"
else
	ok "DNS leak: external DNS blocked"
fi

if grep -Eq '^nameserver[[:space:]]+127\.0\.0\.1[[:space:]]*$' /etc/resolv.conf &&
	! grep -E '^nameserver' /etc/resolv.conf | grep -vq '127.0.0.1'; then
	ok "DNS: system resolver is Tor DNSPort only"
else
	bad "DNS: /etc/resolv.conf points outside Tor"
fi

# --- IPv6 leak -------------------------------------------------------------------------
if py 'import socket; socket.socket(socket.AF_INET6, socket.SOCK_STREAM)' 2>/dev/null &&
	py 'import socket; s=socket.socket(socket.AF_INET6); s.settimeout(8); s.connect(("2606:4700:4700::1111", 443))' 2>/dev/null; then
	bad "IPv6 leak: direct IPv6 connection succeeded"
else
	ok "IPv6 leak: no IPv6 egress"
fi

# --- Loopback: only Tor ports reachable ---------------------------------------------------
if py 'import socket; s=socket.socket(); s.settimeout(3); s.connect(("127.0.0.1", 9051))' 2>/dev/null; then
	bad "loopback: unexpected service on 127.0.0.1:9051 reachable"
else
	ok "loopback: non-Tor ports blocked"
fi

# --- Through Tor --------------------------------------------------------------------------
tor_check=$(curl -s --max-time 60 --socks5-hostname 127.0.0.1:9050 https://check.torproject.org/api/ip || true)
case "${tor_check}" in
	*'"IsTor":true'*) ok "Tor egress works and exits via Tor" ;;
	"") bad "Tor egress: no answer (is Tor connected? run void-status)" ;;
	*) bad "Tor egress: unexpected answer: ${tor_check}" ;;
esac

if py 'import socket; socket.getaddrinfo("example.com", 443)' 2>/dev/null; then
	ok "DNS through Tor DNSPort resolves"
else
	bad "DNS through Tor DNSPort failed (is Tor connected?)"
fi

# --- Privilege boundaries --------------------------------------------------------------------
if [ -r /run/tor/control.authcookie ]; then
	bad "permissions: user can read the Tor control cookie"
else
	ok "permissions: Tor control cookie not readable"
fi
if command -v sudo >/dev/null 2>&1; then
	bad "privilege: sudo is installed"
else
	ok "privilege: no sudo"
fi
if [ "$(id -u)" -eq 0 ]; then
	bad "privilege: test runs as root (run as the session user)"
else
	ok "privilege: session user is unprivileged ($(id -un))"
fi
if id -nG | tr ' ' '\n' | grep -Eqx 'sudo|wheel|adm|debian-tor|disk'; then
	bad "privilege: user is in a privileged group: $(id -nG)"
else
	ok "privilege: no privileged group membership"
fi

echo
echo "leak tests: ${pass} passed, ${fail} failed"
[ "${fail}" -eq 0 ]
