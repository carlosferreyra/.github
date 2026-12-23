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

On the 1st of each month, `.github/workflows/archive-inactive.yml` archives every
non-fork repository with no commit on its default branch for 365 days. It covers
the whole account from here, because repositories don't inherit workflows. It
skips this repository, since archiving it would stop the schedule.

Archiving makes a repository read-only and can be undone. An unarchived
repository needs a new commit before the next run, or it's archived again.

To list what would be archived, run the workflow by hand; it only previews unless
you turn off `dry_run`. It needs a `REPO_ADMIN_TOKEN` secret in the `repo-admin`
environment: a fine-grained token for all repositories with Administration
(write) and Contents (read). When that token expires, the run fails and GitHub
emails you.

## Exceptions

`baseline/exceptions.json` holds each repository's required checks and anything
that differs from the baseline:

| Key | Meaning | Default |
| --- | --- | --- |
| `checks` | Job names that must pass before merging | none |
| `strict` | The branch must be up to date before merging | `false` |
| `require_pr` | Changes need a pull request. `false` where a workflow pushes to the default branch. | `true` |
| `admin_bypass` | Admins can bypass the ruleset | `true` |
| `awesome_list` | `CONTRIBUTING.md` must contain the shared list policy | `false` |

Only list a job in `checks` if it runs on every pull request. A workflow skipped
by a `paths` filter never reports, and the pull request waits forever. To rename
or delete a required job, update the ruleset first.

macOS tests run in `business-card` and `profilectl` but haven't been required
since 2026-12-23, because GitHub's Mac runner shortages were blocking merges. A
Mac-only bug can therefore get through auto-merge. If one shows up, check the
macOS job on recently merged pull requests first.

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

## Awesome lists

**Status:** the policy text is in [`awesome-lists/policy.md`](https://github.com/carlosferreyra/.github/blob/main/awesome-lists/policy.md).
The schema and test case are beside it. All three lists use them.

`awesome-bunx`, `awesome-uvx` and `awesome-cargo-install` share one policy, one
set of indicators and one layout. Only the package registry differs.

### What gets listed

Any tool is welcome, whatever its age, stars or downloads. It must:

1. install from the list's registry and run as a command-line tool;
2. pass the automated install check;
3. have public source code, and an accurate description and link;
4. do something useful that its description makes clear;
5. not be malicious, deceptive or a copy of another package.

Authors may submit their own tools if they say so in the pull request.

An entry is removed only if it can no longer be installed, stays broken, turns
out to be deceptive, or has a serious unfixed security problem. Low or falling
indicators are never a reason to reject or remove a tool.

### Indicators

Readers judge a tool from these. The weekly sync collects them, and nobody edits
them by hand.

| Indicator | Shows | Source |
| --- | --- | --- |
| Latest version and release date | Whether it's maintained | Registry |
| First release date | How long it has existed | Registry |
| Downloads | Use within its ecosystem | Registry (pypistats.org for PyPI) |
| Stars | Community interest | GitHub |
| Contributors | How many people it relies on | GitHub |
| Open pull requests | Activity, or a backlog | GitHub |
| License | Whether you can use it | GitHub |

Three labels come from the same data and are informational only:

| Label | Meaning |
| --- | --- |
| New | First released less than 90 days ago |
| Quiet | No release for 12 months. Often just finished software. |
| Archived | The source repository is read-only |

To keep the numbers honest:

- There is no combined score or ranking.
- Downloads are only comparable within one list. npm and PyPI report the last
  month and crates.io the last 90 days, and automated installs inflate all three.
- GitHub numbers describe the whole repository, so tools from a shared
  repository are marked.
- Missing data shows as "—", never as zero. Tools hosted outside GitHub keep
  their registry indicators.

### Layout

Every list uses the same table columns:

| Name | Description | Executable(s) | Latest release | Popularity | Activity | License and labels |
| --- | --- | --- | --- | --- | --- | --- |
| tool | What it does | `tool` | 1.2.0, 2026-12-01 | Stars, downloads | Contributors, open pull requests | MIT, New |

### Shared rules, separate code

Each list keeps its scripts in the language of its ecosystem:

| List | Script language |
| --- | --- |
| `awesome-uvx` | Python |
| `awesome-bunx` | TypeScript |
| `awesome-cargo-install` | Rust |

They stay consistent by sharing data files instead of code. This repository
holds the originals and each list keeps an identical copy:

- the policy text;
- a JSON schema for `tools.json`, including the indicators;
- a test case: a sample `tools.json` and the table it must produce.

Each list's own tests run that same case, so three implementations have to give
the same result. `baseline/apply.py` reports any copy that has drifted. All three
already use the same script names, such as `checks` and `latest_release`, and that
stays.

`awesome-mise` lists recipes and integrations, not packages. It adopts the
listing rules and the GitHub indicators, and keeps its own layout.
