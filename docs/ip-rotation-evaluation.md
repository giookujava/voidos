# Evaluation: automatic IP rotation

Status: **evaluated; forced rotation is NOT enabled.** Any change requires an
independent review and testing in an isolated environment.

## What Tor already does

* **Circuit lifetime:** new streams use a new circuit after
  `MaxCircuitDirtiness` (10 minutes by default); existing connections keep
  their circuit so sessions do not break.
* **Stream isolation (VOID OS config):** port 9050 isolates by destination
  address and port; Tor Browser (port 9150) isolates per first-party site via
  SOCKS credentials. Different sites therefore already see different exit IPs.
* **Manual rotation:** Tor Browser's *New Identity* clears browser state and,
  through new SOCKS credentials, uses new circuits.

## Risks of forced, periodic rotation

| Risk | Explanation |
| --- | --- |
| Guard exposure | Rotating more than exits (e.g. restarting Tor, changing guards) increases the chance of eventually picking a malicious guard — the main defence against end-to-end correlation is a *stable* guard. |
| Linkability, not unlinkability | Rotating the exit while the same browser session (cookies, logins, fingerprint) continues does not hide that it is the same user; it only looks unusual. |
| Broken sessions | Banking, webmail and CAPTCHAs often terminate when the IP changes mid-session, pushing users to unsafe workarounds. |
| Fingerprint | A client whose exit changes on a fixed timer behaves unlike normal Tor Browser users. |
| Load on the network | Building circuits more often adds load without a security gain. |

## Conclusion

* Keep Tor's defaults and VOID OS stream isolation.
* Do **not** force rotation (no NEWNYM timer, no Tor restarts, no guard
  changes).
* Possible future work, only in an isolated test environment: measure how
  often existing isolation already yields different exits, and offer a clearly
  labelled manual "new circuit for this site" once a filtered control port
  exists (KI-7).
