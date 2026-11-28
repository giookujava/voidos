# CI security: permissions and their real limits

## Permissions

Every job runs with the workflow default `permissions: contents: read`: it
can read the repository and upload artifacts, but cannot push, tag, release
or comment. No job has write access. (An earlier draft had a job with
`contents: write` to publish screenshots; it was removed — note that such a
token can push to **any** branch, including `main`; GitHub cannot scope it
to one branch.)

## Design screenshots

* Captured by `tests/vm/design-tour.py` from an isolated QEMU VM with
  throw-away test data.
* Filtered by the OCR privacy gate (`tests/vm/screenshot-privacy-gate.py`):
  screenshots whose OCR text shows IPv4/IPv6/MAC/e-mail addresses, the VM
  test passwords or secret keywords — and screenshots without OCR text — are
  withheld; `PRIVACY-GATE.txt` lists the decision for every file. OCR can
  miss text, so this reduces but does not eliminate the risk.
* Stored **only** as the `design-screenshots` workflow artifact (14 days).
  They are never pushed to the repository or published elsewhere.

Artifact visibility: on a public repository, workflow artifacts can be
downloaded by any signed-in GitHub user who opens the run page. They are not
indexed or linked from the repository, but they are not private.

## Recommended repository settings (owner, GitHub web UI)

1. **Settings → Rules → Rulesets → New branch ruleset** for `main`:
   require a pull request, require the `checks`, `iso` and `vm-tests` status
   checks, block force pushes and deletion.
2. **Settings → Actions → General → Workflow permissions**: keep *Read
   repository contents*; do not allow Actions to create or approve pull
   requests.
