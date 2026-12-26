# Contributing

wiki-tools is shared for people to install and use. Issues and pull requests are open to invited collaborators only; anyone may read, fork and use the code under the MIT license (`LICENSE`).

## Where to start

- **How it is built:** `docs/dev/architecture.md`.
- **Set up, change, test, send:** `docs/dev/development.md`. The rules for code are in `AGENTS.md`.
- **A bug or a small fix:** a GitHub issue. **Something larger:** `docs/roadmap.md` first.

## Rules for collaborators

- **Workflow:** a branch pushed to `draitchbar/wiki-tools` (not a fork: fork PRs get no secrets, so the checks fail), a pull request, squash merge; `main` changes no other way. CI runs lint, the tests and the personal-data check on it, and Claude reviews it.
- **Two coding agents:** the repo is developed with Claude Code and with GitHub Copilot CLI, and every change must work in both (`docs/dev/clients.md`).
- **No personal data, anywhere public.** Not in files, commits, branch names, tags, PR titles and descriptions, issues or comments: no real names, emails, addresses or places, hostnames or user folders, employer details or third parties. Test data uses made-up names and reserved domains (`example.com`, `.invalid`). A push to a public repo can't be taken back, even by deleting the branch. How the check works: `docs/dev/development.md`, "Personal data".
- **Before your first push,** switch on the check in your clone: `git config core.hooksPath .githooks`. Never push with `--no-verify`.
- **Your GitHub email settings:** turn on "Keep my email addresses private", and commit as your noreply address (`git config user.email <id>+<user>@users.noreply.github.com`). The squash commit on `main` uses your GitHub email, and the check accepts only noreply addresses. `Co-authored-by` trailers likewise use noreply addresses only (an agent's own trailer, Claude's or Copilot's, is fine); no `Claude-Session:` trailers, which point into private sessions.
- **Trust:** the checks run your branch's own copy of the workflows and the check, with the repo's secrets. Changes to `.github/workflows/` or `scripts/pii*` are reviewed by the owner before merging.
