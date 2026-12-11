# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues in `wuyuzaddd/ssh-ca-center`. Use the `gh` CLI for all operations.

## Target repository

- Repo: `wuyuzaddd/ssh-ca-center`
- Visibility: public
- Default branch: `main`
- Code repositories (`ssh-cert-authority`, `bwssh`) are separate; cross-repo work is linked from issues here.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Make an issue a sub-issue of a parent**: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>` afterwards (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>` (database id, as in **Blocking** below). Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Blocking**: GitHub's native issue dependencies, the canonical, UI-visible representation. Add an edge with `gh issue create --blocked-by <n>,<n> ...` or `gh issue edit <child> --add-blocked-by <blocker>` (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's numeric database id (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, not the `#<number>` or `node_id`). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Count open blockers**: `gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by` (open blockers only; 0 means startable). `gh issue view <n> --json blockedBy` also lists closed blockers, so filter it: `--jq '[.blockedBy.nodes[] | select(.state == "OPEN")] | length'`.
- **Comment on an issue**: `gh issue comment <number> --body "..."`.
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`.
- **Close**: post the explanation with `gh issue comment <number> --body "..."`, then `gh issue close <number>`. On an already-closed issue, `gh issue close --comment` drops the comment and still exits 0.

Infer the repo from `git remote -v`; `gh` does this automatically when run inside a clone. Before creating issues, verify with `gh repo view --json nameWithOwner`; it must be `wuyuzaddd/ssh-ca-center`, not an upstream parent.

## Pull requests as a triage surface

**PRs as a request surface: no.** External PRs are not treated as feature requests by default. `/triage` reads this flag.

## When a skill says "publish to the issue tracker"

Create a GitHub issue in `wuyuzaddd/ssh-ca-center`.

## When a skill says "fetch the relevant ticket"

Read the GitHub issue as in **Read an issue** above.

## Cross-repo implementation notes

- Implementation usually happens in `wuyuzaddd/ssh-cert-authority` (CA), `wuyuzaddd/bwssh` (Windows GUI), or the future Linux/Android repos.
- Issue bodies should state the target repository and spec reference; do not assume the issue repo contains the implementation.
- Contract changes must be merged in this repository first; downstream issues link back to the contract issue.
