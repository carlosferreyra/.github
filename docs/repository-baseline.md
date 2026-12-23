# Repository baseline

GitHub doesn't inherit repository settings on personal accounts. This page is
the standard every active, non-fork repository should meet, and
`baseline/apply.py` compares the repositories with it.

## Settings

| Setting | Baseline | Applies to |
| --- | --- | --- |
| Default-branch ruleset | Pull request required with no approvals, no force pushes, no deletion, admins can bypass | Public |
| Required checks | The repository's own CI jobs | Public, with CI on every pull request |
| Allow auto-merge | On only where checks are required | Public |
| Secret scanning and push protection | On | Public |
| Private vulnerability reporting | On | Public |
| Automatically delete merged branches | On | All |
| Dependabot alerts | On | All |
| Dependabot security-fix pull requests | On | Repositories with required checks |
| CodeQL default setup | Off | Public |
| Default Actions token | Read-only, can't approve pull requests | All |

Admins can bypass the ruleset so that release tools such as `cargo release` can
push to the default branch. Private repositories get no ruleset because GitHub
Free doesn't support them there.

GitHub's own features are the only security provider on public repositories.
Don't add separate dependency or secret scanners there. Dependabot alerts don't
block a pull request.

## Files

| File | Where |
| --- | --- |
| Security policy, contribution guide, code of conduct, support, funding, issue and pull request templates | This repository only. Public repositories [inherit them](inheritance.md). |
| `README.md` | Every repository |
| `LICENSE` | Every public repository |
| `.gitignore`, `AGENTS.md` | Repositories in active development (not checked by the script) |
| `.github/workflows/ci.yml` | Repositories with maintained code (not checked by the script) |
| `.github/dependabot.yml` | Repositories with required checks |
| `.github/workflows/dependabot-automerge.yml` | Repositories with required checks |

[`business-card`](https://github.com/carlosferreyra/business-card/tree/main/.github)
has the reference copy of both Dependabot files.

In repositories that release with cargo-dist, Dependabot must ignore
`actions/checkout`, `actions/upload-artifact` and `actions/download-artifact`.
cargo-dist generates `release.yml` and rejects edits to it. Update those actions
by hand in the other workflows.

## Inactive repositories

A repository with no commit on its default branch for 365 days should be
archived. The script reports these but never archives them. Archiving makes a
repository read-only and can be undone.

## Exceptions

`baseline/exceptions.json` holds each repository's required checks and anything
that differs from the baseline:

| Key | Meaning | Default |
| --- | --- | --- |
| `checks` | Job names that must pass before merging | none |
| `strict` | The branch must be up to date before merging | `false` |
| `require_pr` | Changes need a pull request. `false` where a workflow pushes to the default branch. | `true` |
| `admin_bypass` | Admins can bypass the ruleset | `true` |

Only list a job in `checks` if it runs on every pull request. A workflow skipped
by a `paths` filter never reports, and the pull request waits forever. To rename
or delete a required job, update the ruleset first.

This file is public, so don't add private repositories to it.

## Use

```bash
python3 baseline/apply.py                 # preview every repository
python3 baseline/apply.py korvex          # preview one
python3 baseline/apply.py --apply korvex  # apply to the named repositories
```

The preview changes nothing. Applying keeps ruleset rules the baseline doesn't
mention, but replaces the list of who can bypass it. Missing files are only
reported; add them with a pull request in that repository.
