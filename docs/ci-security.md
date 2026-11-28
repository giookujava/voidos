# CI security: permissions and their real limits

## What the workflow can write

| Job | Token permission | What that really allows |
| --- | --- | --- |
| checks, iso, vm-tests | `contents: read` (workflow default) | read the repository; upload artifacts |
| screenshots | `contents: write` | push to **any branch, including `main`**, create tags. The workflow code only pushes to `ci-screenshots`, but that is a convention, **not** an enforced limit |

`GITHUB_TOKEN` cannot be scoped to one branch. Real enforcement needs
repository settings that only the owner can change.

## Screenshot publishing is gated twice

1. **Opt-in variable.** The `screenshots` job runs only if the repository
   variable `SCREENSHOT_REVIEW_READY` is `true`. Until then nothing is
   published; screenshots exist only as the `design-screenshots` workflow
   artifact (downloadable by signed-in GitHub users, kept 14 days).
2. **Required reviewer.** The job uses the `screenshot-review` environment.
   With a required reviewer it pauses until the reviewer has looked at the
   artifact and approves.
3. **OCR privacy gate** (`tests/vm/screenshot-privacy-gate.py`) as a last
   automatic filter — it reduces, but cannot eliminate, the risk.

The screenshots come only from an isolated VM with throw-away test data.

## Owner setup (GitHub web UI)

1. **Settings → Environments → New environment** `screenshot-review` →
   *Required reviewers*: add yourself → *Deployment branches*: selected
   branches (`phase3/design`, `main`).
2. **Settings → Secrets and variables → Actions → Variables** →
   `SCREENSHOT_REVIEW_READY` = `true` (only after step 1).
3. **Settings → Rules → Rulesets → New branch ruleset** for `main`:
   require a pull request, require the `checks`, `iso` and `vm-tests` status
   checks, block force pushes and deletion. This is what stops any token —
   including the screenshots job's — from changing `main` directly.
4. **Settings → Actions → General → Workflow permissions**: *Read repository
   contents* (default) and do **not** allow Actions to approve pull requests.

If the environment is created without a required reviewer, step 2 alone
would publish without review — keep the order above.
