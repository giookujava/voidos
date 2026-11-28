# VOID OS applications — architecture and API contracts (Phase 4)

Branch `phase4/apps`. Status per app is stated explicitly; nothing here is
boot-tested yet.

## 1. Architecture

```
            unprivileged (user "void")                       root
 ┌──────────────────────────────────────────┐   ┌─────────────────────────────┐
 │ Privacy Dashboard   Security Center      │   │ void-status.service (60 s)  │
 │ Network app         Storage Manager      │◀──│  → /run/void/status.json    │
 │ Update Manager      Welcome Screen       │   │    (read-only contract)     │
 │ top-bar indicator (GNOME Shell)          │   ├─────────────────────────────┤
 │                                          │──▶│ org.voidos.Helper1 (Rust)   │
 │   GTK4 + libadwaita (Python/PyGObject)   │   │  D-Bus + polkit, validated  │
 └──────────────────────────────────────────┘   └─────────────────────────────┘
```

Rules:

1. **Apps never run checks and never invent states.** Status comes only from
   `/run/void/status.json` (contract: `applications/api/status.schema.json`).
   Missing / malformed / unknown-schema / stale (> 180 s) report, unknown
   state value, or a check absent from the report ⇒ **Unverified**.
2. **Apps are unprivileged.** Anything needing root goes through
   `org.voidos.Helper1` (`applications/api/org.voidos.Helper1.xml`), authorised
   by polkit for the active local session only
   (`applications/api/org.voidos.helper.policy`).
3. **The helper cannot weaken protection.** It has no method to change the
   firewall, torrc security options, AppArmor or the kernel command line.
4. Logic lives in GTK-free modules with unit tests; the GTK layer only renders.

## 2. Applications

| App | Purpose | Data / API | Status |
| --- | --- | --- | --- |
| **Privacy Dashboard** (`org.voidos.PrivacyDashboard`) | Network, Tor, firewall, DNS, encryption, isolation, integrity, live session, persistence, last update, **least privilege, session password**, warnings | status.json (read-only) | **Prototype implemented** (`applications/…/void-dashboard`), model unit-tested; GTK UI not yet run |
| Top-bar indicator | Dot + label, menu with all checks | status.json | Implemented on `phase3/design` |
| **Security Center** | Explains each warning and what the user can do; links to docs; AppArmor/kernel details | status.json, `/usr/share/doc/void-os` | Specified |
| **Network** | Wi-Fi/Ethernet via GNOME Settings; VOID part: Tor bootstrap progress, **bridges** (obfs4/Snowflake), "connection is not protected" banner when Tor is not ready | status.json; Helper1.SetBridges | Specified |
| **Persistent Storage Manager** | Create (boot device only), unlock at boot, change passphrase, choose features, encrypted backup; explains *no recovery* | Helper1.GetBootDevice / CreatePersistence / ChangePersistencePassphrase | Specified |
| **Update Manager** | Shows build age; checks a **signed release manifest** over Tor; guides verifying + writing the new ISO (no in-place upgrade of a live system) | status.json `updates`; manifest + OpenPGP signature | Specified |
| **System Monitor** | GNOME System Monitor (Debian package) | — | Uses upstream app |
| **Welcome Screen** (`org.voidos.Welcome`) | Language & keyboard (us/ge), **session password** (fixes KI-1), optional Persistent Storage unlock info, short privacy explanation | Helper1.SetSessionPassword | Specified |

## 3. Update manifest contract (Update Manager)

`https://<release host>/void-os/latest.json` + `latest.json.asc`
(fetched only through Tor):

```json
{"schema": 1, "channel": "experimental", "version": "0.2.0",
 "released": "2027-01-15T00:00:00Z",
 "iso": {"name": "void-os-0.2.0-amd64.iso", "size": 0, "sha256": "…"},
 "notes_url": "…", "min_supported": "0.1.0"}
```

The manifest is accepted only if its OpenPGP signature verifies against the
VOID OS release key shipped in the image, and its version is newer than the
running one (rollback protection, same rule as Tor Browser).

## 4. Testing

* `tests/unit/test_dashboard_model.py` — dashboard never shows more than the report.
* `tests/unit/test_api_contract.py` — void-status output matches the schema;
  the dashboard uses only schema ids and states.
* To do on a booted image: launch the dashboard, compare every row with
  `void-status --json`, stop Tor and verify the UI changes within 60 s.
