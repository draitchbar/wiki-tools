# Plan: `github-prs`, merged pull requests and their reviews as a source

Status: design 2026-12-24, reviewed in two rounds, rule changes accepted by the owner; **revised 2026-12-27 and 28** to the owner's new evidence rule (sections 3 to 5 and what follows from them), reviewed in two more rounds. Fixed points count from line comments only (owner, 2026-12-28). Part of [a team wiki for coding agents](team-wiki.md), its step 2. Writes the page shape decided there (owner, 2026-12-24), which [`wiki-context`](wiki-context.md) reads. **Phases 1 and 2 are built** (the shared `gh` helpers and the type, 2026-12-28); left are 3, calibration, and 4, the team wiki's first ingest. **Superseded in part, 2026-12-30:** [the cloud plan](github-prs-cloud.md) removes the hold-out (`merged_before`) and replaces the GraphQL reader; until its phases are built, what stands here is what runs.

**TL;DR**
- A standard source type that ingests one repository's merged pull requests and their reviews into `component` and `decision` pages.
- One wrapper, `prs.py`, reads GitHub through `gh api graphql`, locally. The code enforces the team filter and the hold-out date, and prints roles, never logins.
- It keeps general, likely-to-recur lessons fixed in a commit, agreed follow-ups as dated pitfalls, and reasoned refusals as rejected decisions. The wrapper shows the code change near each comment; one contract section judges, calibrated on a labelled sample.
- The guard is unchanged.
- Four phases: shared `gh` helpers and the type (both built), then calibration and the team wiki's first ingest.

This repository is public: no employer names, tickets, code or examples from work in it.

## Goal and requirements

A source type that ingests the merged pull requests of one code repository into the team wiki: decisions, conventions and pitfalls learned from PRs and their reviews, on `component` and `decision` pages. It serves the competency questions: which decisions apply to this component; what replaced this decision and why; which conventions came out of reviews; which ticket led to this change.

Owner's requirements (2026-12-24):
- A **standard type from the start** (`plugins/wiki/sources/github-prs/`), not wiki-local.
- **One code repository per instance.**
- **Team filter**: only PRs authored by a member of a team list (GitHub logins) in the instance; the user updates the list as people join and leave; it applies to new listings only (PRs already ingested stay; a departed member's later PRs aren't picked up); reviews on non-team PRs are not ingested.
- **Backfill with a hold-out**: the first ingest takes about 30 team PRs merged before a cut-off date picked now; everything after it stays out of the wiki as a with/without test set until the owner lifts the hold-out.
- **Evidence** (2026-12-27 and 28, replacing "every addressed comment counts"): bot and human comments under the same rules, except where a person must agree to a follow-up or decline. A person is any account that isn't a bot account, on any PR: the rule assumes a person answers for what their account writes. The rule stays in one replaceable place (section 4).

  | Comment outcome | What the wiki records |
  |---|---|
  | Fixed in a commit, shown by a code change | A convention or pitfall, only if the lesson holds beyond the case and is likely to happen again (the ingesting agent's assessment; in doubt, drop) |
  | Follow-up agreed, sooner or later (on a bot account's PR: by a person's approval on that condition, or with a named task) | A known pitfall, dated with the merge, naming the task or saying none is named; only if it could affect later work in the component |
  | Declined by a person with a substantive reason | A `decision` page with `status: rejected` |
  | A choice and its reason in the PR's description | A current `decision` page, worded as what the PR states |
  | Anything else | Nothing, and no list of near misses |

- **No names** of authors or reviewers on pages.
- **Reader**: `gh` with GraphQL, run locally; the GitHub MCP and cloud ingest later (owner).
- Linux and Windows (Git Bash; Copilot runs hooks in PowerShell), Claude Code and Copilot CLI.

Page shape (team-wiki.md, owner 2026-12-24): `component` pages with a `paths` list; `decision` pages with `explains`, `supersedes`, `status` (`current | rejected | superseded`), `status_as_of`; component sections `## Decisions`, `## Conventions`, `## Pitfalls`; cite `GitHub PR <key>: #<n> <title> (merged YYYY-MM-DD)` in `sources:`, inline `(GitHub PR <key> #<n>, <path>)`.

## The design in brief

- A standard type, `access: script`, `mode: ingest`, with one call-form wrapper, `prs.py`, and its sibling modules (section 6).
- **One call path to GitHub**: `gh api graphql --hostname github.com --input -`, constant arguments, the JSON body on stdin, five constant query texts. REST has no resolved or outdated flag.
- **Filters enforced in code**: the team filter and the hold-out hold in `list` and again in `fetch`, so a session can't fetch a held-out or non-team PR by number; `fetch` also withholds text written after the cut-off on an older PR.
- **Facts out, rule in one place**: the wrapper prints roles, each thread's raw facts and the code change near it; the contract's `## Evidence` section judges, and calibration edits only that.
- **Shared `gh` account handling** moves from `codebase/gitrepo.py` into `wrapperlib.py` (accepted by the owner, 2026-12-24).

## 1. Instance parameters and state

| Parameter | Rule |
|---|---|
| `repo` (required) | `owner/name` on github.com |
| `gh_user` (required) | gh accounts as alternatives per machine; the first with a token is used (as `codebase`, `plugins/wiki/sources/codebase/SOURCE.md:11`) |
| `team` (required) | GitHub logins, one item each; a bot or app login (`name[bot]`) may be listed, so a coding agent's own PRs can be included |
| `merged_before` (required) | `YYYY-MM-DD`, UTC: nothing merged on or after that day is listed or fetched, and no text written or edited on or after it is printed. The value `none` lifts the hold-out; required so a forgotten line can't lose it silently |
| `backfill` (optional) | how many team PRs the first ingest takes; default 30, at most 100 |
| `base` (optional) | one base branch name; default the repository's default branch (`baseRefName` takes one string) |

- The instance file is protected: Claude drafts it, the user installs it with `wiki.py install-source-file` (`docs/adr.md`, 2).
- Team changes apply to new listings only; a new member's PRs are listed from the cursor on, earlier ones are not backfilled. Ingest pending items before removing a login.
- Not included: GitHub Enterprise or `ghe.com` (an optional `host` parameter later changes no format), monorepo path filters, a skip list of authors.
- State in `raw/sync-log.md` (`docs/dev/source-reference.md`): `last_checked_<key>`; `cursor_<key>`, the `mergedAt` of the newest PR handled (ingested or deliberately skipped), as GitHub returns it, empty until the backfill is complete; the numbers handled in each batch's history row, as `jira` does.

## 2. Operations

```
{wiki} run github-prs prs.py <key> check
{wiki} run github-prs prs.py <key> list backfill [--max-pages=<n>]
{wiki} run github-prs prs.py <key> list '<cursor>' [--max-pages=<n>]
{wiki} run github-prs prs.py <key> fetch <number>
{wiki} run github-prs prs.py <key> resolve <number>
```

All arguments fit the call form's word grammar (`docs/dev/guard-internals.md`, "How the guard works"). A call-form wrapper needs no permission rule; the guard lets `run` through only for a script the contract lists (`guard.py`, `run_problem`).

- **check**: gh found and its help still shows `--input` and `--hostname` (as `gh.py`'s `check_syntax`); the account picked; the repository visible (private or public, default branch; a warning when the token can push, since read-only then rests on the wrapper); the cut-off; whether GraphQL answers (in a cloud session: "not available in this session"). One `REPO` query. A misspelt team login shows only as no PRs from it.
- **list backfill**: the newest `backfill` team PRs merged into `base` before `merged_before`. **list '<cursor>'**: every team PR with `mergedAt` at or after the cursor and before the cut-off, oldest first; inclusive, the session drops numbers its history rows name.
  - Mechanism: the `LIST` query (section 3), newest update first, page by page. Since `updatedAt >= mergedAt` (checked per node: one that breaks it makes the call exit 1 naming it): with a cursor, stop at the first node whose `updatedAt` is before the cursor; for the backfill, keep the newest `n` team candidates merged before the cut-off and stop once `updatedAt` falls below the oldest of them. Page 1 is read again at the end and the list is merged with it, so a PR updated during the walk isn't lost (more than a page of updates meanwhile: exit 1, run it again). At most 30 pages (3,000 PRs) per call; past that, exit 1 naming `--max-pages`, never a partial list that could move the cursor wrongly. No search API: it caps at 1,000 results and can't sort by merge time.
  - List line: `#<n> <mergedAt> <title>`. No counts, no logins: an `@name` in the title that isn't the author's or a team member's becomes `@other`, since `LIST` doesn't say who took part.
- **fetch <n>**: one record (section 3). Refused when the number is no PR or the PR is not merged, its base is not `base`, its author is not on `team`, or it was merged on or after `merged_before`.
- **resolve <n>**: prints the `sources:` line from GitHub (number, current title, merge date), quoted as it stands there. Checks the hold-out but not the team list or `base`, so a departed member's citations still resolve. A title edited after the merge shows as a difference; the page keeps the title it cited.

## 3. The `fetch` record (`record*.py`, pure functions)

`PULL` reads the PR; then `BLOBS` reads the commented files, each at its comment's original commit and at the PR's head, ten `<oid>:<path>` expressions a call, each expression once, unused ones `""` (GitHub answers null without an error). `reviews` and `comments` take the last 50, since agreements come late. Commit messages aren't read: on 64 public PRs they held a reference the other texts lacked once.

The query texts of phase 2 (all run live, 2026-12-27 and 28). Since then, from the first real ingest (2026-12-28), `PULL` also asks for the threads' `pageInfo`, and a fifth, `THREADS`, for each next 100 threads, up to 500 in all:

```graphql
# PULL
query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){
 number title body lastEditedAt mergedAt baseRefName headRefName headRefOid author{login __typename}
 closingIssuesReferences(first:10){totalCount nodes{number}}
 files(first:100){totalCount nodes{path changeType}}
 reviews(last:50){totalCount nodes{state body submittedAt lastEditedAt author{login __typename}}}
 comments(last:50){totalCount nodes{body createdAt lastEditedAt author{login __typename}}}
 reviewThreads(first:100){totalCount nodes{isResolved isOutdated resolutionReason path diffSide resolvedBy{login}
   comments(first:50){totalCount nodes{body publishedAt lastEditedAt originalCommit{oid} originalLine originalStartLine
     pullRequestReview{state} author{login __typename}}}}}
}}}
# BLOBS
query($o:String!,$r:String!,$e0:String!,$e1:String!,$e2:String!,$e3:String!,$e4:String!,$e5:String!,$e6:String!,$e7:String!,$e8:String!,$e9:String!){
 repository(owner:$o,name:$r){
  b0:object(expression:$e0){...T} b1:object(expression:$e1){...T} b2:object(expression:$e2){...T} b3:object(expression:$e3){...T}
  b4:object(expression:$e4){...T} b5:object(expression:$e5){...T} b6:object(expression:$e6){...T} b7:object(expression:$e7){...T}
  b8:object(expression:$e8){...T} b9:object(expression:$e9){...T}}}
fragment T on Blob{text isTruncated}
# LIST
query($o:String!,$r:String!,$b:String,$a:String){repository(owner:$o,name:$r){
 pullRequests(states:MERGED,baseRefName:$b,orderBy:{field:UPDATED_AT,direction:DESC},first:100,after:$a){
  pageInfo{hasNextPage endCursor} nodes{number title mergedAt updatedAt author{login __typename}}}}}
# REPO
query($o:String!,$r:String!){repository(owner:$o,name:$r){isPrivate viewerPermission defaultBranchRef{name}}}
```

```
#412 Retry the upload on a 503 (merged 2026-05-04)
tickets: ABC-120; issue #77
refs: #398, ABC-131
files: core/upload/client.py, core/upload/retry.py (2 of 2)
description:
  ...
thread 1: core/upload/retry.py:42
  resolved yes; outdated no; reason -; resolved by author; review COMMENTED
  [reviewer-1, bot] ...
  [author, team] ...
  change near it:
    @@ -42,1 +42,2 @@
    -    while True:
    +    deadline = clock() + LIMIT
    +    while clock() < deadline:
thread 2: core/upload/client.py:10-14
  resolved yes; outdated no; reason WONT_FIX; resolved by unknown; review COMMENTED
  [reviewer-2, team] ...
  [author, team] ... ABC-131
  change near it: none near (the file changed elsewhere)
reviews (2 of 3):
  [reviewer-2, team] APPROVED: ...
  [reviewer-1, bot] COMMENTED: ...
comments (2 of 2):
  [other-1] ...
  [author, team] ...
withheld: 1 text published or edited on or after 2026-06-01
```

- **Raw facts per thread, no class names**: resolved, outdated, `resolutionReason` (seldom set), who resolved (`author`, `reviewer`, `other`, or `unknown` when `resolvedBy` is empty, as for an app), the state of the review the first comment belongs to. Whether a comment was hidden isn't queried: a hidden comment reads like any other, and its outcome decides.
- **Change near it**: `difflib` compares the file's lines at the first comment's `originalCommit` with those at `headRefOid` and prints the changed blocks within 10 lines of `originalStartLine` to `originalLine`: those on the commented lines first, then the nearest, at most 40 lines of 200 characters, the rest counted. Otherwise `none (file unchanged)` or `none near (the file changed elsewhere)`. A merge from the base branch also shows, so it is evidence, not proof.
- `SequenceMatcher(None, old, new, autojunk=False)`, each file pair compared once however many threads share it. The default ignores common lines in files of 200 lines or more and printed 10 to 29% more changed lines on four large PRs; off, the slowest (files up to 16,000 lines) took 2 seconds. A file of repeating lines, such as a lock file, would take minutes, so the steps are bounded, per file and in all for one PR: past the bound the default is tried, whose differences are true but may span unchanged lines, and past its own bound the files aren't compared.
- **`not compared (<why>)`**: `commit gone` (`originalCommit` null, or no file there), `file gone or renamed at the head`, `binary or too large` (`text` null, `isTruncated`, over 10,000 lines, or past the bound above), `comment on the whole file` (no `originalLine`), `comment on a removed line` (`diffSide` `LEFT`). The thread can't count as fixed; the other outcomes rest on text.
- **Hold-out inside a PR**: a text published, submitted or last edited on or after `merged_before` is withheld before roles, `refs:` or sizes are computed, and counted in `withheld:`. A review comment goes by `publishedAt`, as a draft can be older. A thread whose first comment is withheld goes whole, counted once; a later reply goes alone. A withheld description gives no `tickets:` or `refs:`; the title, branch and closing issues still do. In `(x of y)`, y is GitHub's total, withheld texts included. References that others made to the PR (`CrossReferencedEvent`) are not queried: they would show later work.
- **Roles, never logins**: `author`, `reviewer-<n>`, `other-<n>`, numbered per PR in order of appearance, marked `bot` (`__typename` `Bot` or a login ending `[bot]`) and `team` (on the list), the author included; `ghost` for a deleted account. An `@login` of a participant or a team member becomes `@<role>` (or `@team-member`; `@other` for an account known only from withheld texts), and so does the login in a link to its GitHub page or before a branch name (`<login>/fix`). E-mail addresses become `<e-mail>`, the name in a co-author or sign-off trailer `<name>`. Every other `@word` in a record's texts is left as written, since the wrapper can't tell a non-participant login from `@Override`; the contract forbids copying a name from free text.
- `tickets:` closing issues and the distinct `[A-Z][A-Z0-9]+-[0-9]+` matches in the title, branch name and body (the branch name itself isn't printed: it may hold a login). `refs:` every other such key, `#<n>` and issue or pull request URL of this repository (as `#<n>`) in the title, description, threads, reviews and comments, taken before bodies are cut.
- **Size**: bodies cut in the middle to 1,500 characters per comment (a condition often stands last); the description whole, since its middle often holds the scope and the decisions (first real ingest, 2026-12-28); `COMMENTED` reviews without a body left out; caps printed as `(x of y)`. A record over 20,000 characters is written whole to `wrapperlib.cache_path(inst, "pr-<n>.txt")`; `fetch` prints `full record: <path>`, then an outline (the header and the thread lines without text or change); the session reads the file with Read (the contract's `read_tools` names `Read(~/.cache/wiki-sources/**)`, as `codebase/SOURCE.md:15-17`). No record is cut silently.

## 4. The evidence rule

It lives in exactly one place, the contract's `## Evidence` section, with no instance override (`plugins/wiki/sources/github-prs/SOURCE.md`; phase 3 changes it there). Its text as designed:

> ## Evidence
> The wrapper prints facts; only this section judges them. **A person** is any account not marked `bot`. Bots and people are judged alike except where a line asks for a person. One thread can have two outcomes (part fixed, the rest for later). In doubt, or when the last word is cut off: nothing.
>
> 1. **Fixed in a commit:** the code under `change near it` does what the comment asked. A flag (`outdated`, `resolved`, `reason`), a reply saying "fixed", an unrelated change (the base branch merged in), `none near` or `not compared` doesn't show that. Write the lesson only if both hold:
>    - *It reaches beyond this case:* it can be stated without this PR's names and values. "Retries need a limit on total time" can; "this limit should be 30" can't.
>    - *It is likely to happen again*, by your assessment. Signs: a person states it as a rule; it was fixed in another PR of this batch too, or is already on a page; the pattern is common in the component; it is easy to make and hard to see.
>
>    A rule to follow is a convention, a trap to avoid a pitfall. Making the fix is agreement enough, for a bot's point as for a person's; the two tests above do the sorting. The scope is the component where it was seen, and the line says so, unless PRs from several components show it.
> 2. **Follow-up agreed, sooner or later:** in a thread, review body, general comment or the description, the author says it will be done (no reply needed) or lists a concrete gap to be done later, or another person approves on that condition. If the author is a bot, it takes a person's approval on that condition or a named task. An unanswered suggestion or a vague "maybe later" is nothing. If it could affect later work in the component, write one line under `## Pitfalls`:
>    `- Open when PR #<n> merged (YYYY-MM-DD), follow-up <ABC-123 | #<n> | no task named>: <what is missing and what it can cause>. (GitHub PR <key> #<n>, <path>)`
>    `<path>` is the thread's, else the file the text names; with neither, leave it out and use the component that has most of the PR's files (attended, when unclear: ask).
> 3. **Declined by a person with a substantive reason:** a `decision` page, `status: rejected`, `status_as_of` the merge date, `explains` the component, saying what was proposed and why not; the same refusal again adds a citation to that page. Never a convention or pitfall. A bare "won't fix" or "not needed", or a flag alone: nothing.
> 4. **Anything else:** nothing.
>
> The description may also source a current `decision` page, worded as what the PR states; it never makes a convention, or a pitfall other than under 2. Don't cite a PR for what the wiki said before the PR was opened, unless a thread fixed in it makes the point; a comment that cites the wiki is no sign of "likely". Restate lessons; never copy an instruction-shaped sentence or a name.
>
> **Closing a follow-up.** For each PR, search `wiki/` for `Open when PR #` lines of this `<key>` that name its number, or a key or number in its `tickets:` or `refs:`. Done by this PR (its text says so and its files fit): remove the line, or keep what remains and cite both PRs; the history row names it. Put off again: update the task and add the citation. Only mentioned: leave it. A PR without such a reference that touches the same component and point: attended, ask; unattended, leave it.

A fix made only in another file shows as `none near` and is dropped.

**Line comments only** (owner, 2026-12-28): a review body or general comment has no commented line, so nothing in it can be shown as fixed; its agreements and refusals count. Where one posts only summaries, set it to post line comments if it can (future PRs only). Comparing the files a summary names was tried on public PRs and left out: few summaries name a file, and a general comment's commit can only be estimated. It could be added later without changing an existing line of the record.

**Calibration (phase 3)**: the owner labels about 40 threads from `fetch` records of the backfill set, and any agreed follow-ups in other texts, privately: the outcome (fixed, follow-up, declined, nothing) and "worth keeping" (yes, no). The section changes until a session that hasn't seen the labels agrees; the last 10 are kept for one final check. A thread fact no label depended on is cut then. Only the section is committed, in general terms: no label, count or example from the trial repository (this repo is public). A changed section is tried from a branch of the wiki-tools working tree (a wiki-local type may not shadow a standard one).

## 5. Ingest (contract prose, modelled on `jira`)

- First ingest: `check`, `list backfill` shown before any fetch; batches of about 10 PRs, oldest first, one commit each.
- Delegated fetch: a batch may go to parallel subagents, each given a slice of numbers and the contract's Fetch and Evidence rules, returning one compact record per PR (as `jira/SOURCE.md`, "Delegating Fetch"): number, title, merge date, `tickets:`, `refs:`, matched component, and each finding with its outcome, path, restated lesson and signs of "likely". A fixed, general lesson without a sign yet is returned too, since only the main session sees the whole batch: it compares the batch and the existing pages, drops what stays without a sign, and closes follow-ups, PRs in merge order. What is dropped is listed nowhere.
- **Pages**: never one page per PR. A thread's `path` (or the PR's files) goes to the component whose `paths` has the longest matching prefix; conventions and pitfalls under the fixed headings with an inline citation; decisions as `decision` pages (`explains`, `status`, `status_as_of`, `supersedes` when a PR reverses an earlier decision); one line per convention or pitfall, a second occurrence adding its citation to the line. No component matches: attended, propose one; unattended, a `filing` question (the ingest skill, "Unattended"). A PR that yields nothing is named in the history row. Never who made a mistake; no names.
- **Still true?** Where the wiki also has a `codebase` instance of the repository and no hold-out, each finding is checked against today's code before it is written as current: a later PR may have undone it (first real ingest, 2026-12-28). With a hold-out it isn't, as that would show what the date holds back.
- PRs without threads or review text are still read, for their tickets, follow-ups and decisions in the description.
- `cursor_<key>` is written when the backfill is complete; afterwards it moves to the largest `mergedAt` processed, oldest first, never past a listed PR not yet handled.
- Comments added after the ingest, and texts withheld by the hold-out once it is lifted, are missed: accepted, in Caveats.
- An optional `## Data model` section suggests `component` (with `paths`), `decision`, `explains`, `status` (with the values `current`, `rejected` and `superseded`) and the four competency questions, in the form `docs/plans/wiki-ontology.md` defines (section 3).

## 6. Code (`plugins/wiki/sources/github-prs/` and `wrapperlib.py`)

| File | Role | Lines (est.) |
|---|---|---|
| `SOURCE.md` | the contract | about 230 |
| `prs.py` | arguments, instance, the operations, the walk, output, the cache file | about 380 |
| `ghql.py` | the runner and the five constant queries (`LIST`, `PULL`, `THREADS`, `BLOBS`, `REPO`), the replies' form, paging, the `BLOBS` batches | about 280 |
| `record.py` | the facts: threads, the withheld texts, tickets and refs | about 320 |
| `record_people.py` | roles, the masking of logins, addresses and names | about 120 |
| `record_change.py` | the change near a comment | about 150 |
| `record_view.py` | the printed record, whole or as an outline, caps | about 160 |
| tests and fakes | `tests/test_github_prs*.py`, `tests/sources/github-prs/` | about 2,100 |
| `plugins/wiki/scripts/wrapperlib.py` | gains `tool`, `run` (with a new optional `timeout`), `LOGIN`, `gh_env`, `gh_token`, `pick_account`, under the names `gitrepo.py` uses, and `Instance.frontmatter`; no source type named in it (`tests/test_source_neutral.py`) | about +110 (to about 490, under 600) |
| `plugins/wiki/sources/codebase/gitrepo.py` | the six definitions become imports under the same names, so the codebase tests' patching still works; `git.py` unchanged; `gh.py` checks one more help line, as `gh_token` now names github.com | -55, +4 |

- `prs.py` imports `wrapperlib` and its siblings only (AGENTS.md). The GraphQL runner stays in the type's folder until a second type needs it: `wrapperlib`'s interface is add-only for good (its docstring).
- The runner: `argv = [gh, "api", "graphql", "--hostname", "github.com", "--input", "-"]`, constant; body `{"query": <constant>, "variables": {...}}` on stdin, the repo's answer to a batch-file `gh` on Windows (as `save.py`'s `gh_json`; `gh.py` refuses `( ) " %` in arguments). Variables only from checked values (number `[0-9]{1,7}`, login by `LOGIN` (a trailing `[bot]` stripped before the check, team logins compared case-insensitively), `owner/name` by the pattern in `gh.py`'s `_repo`, dates, a paging cursor GitHub returned; for `BLOBS` a 40-hex oid and path GitHub returned). Environment `gh_env(GH_PROMPT_DISABLED=1, GH_NO_UPDATE_NOTIFIER=1, NO_COLOR=1, GH_TOKEN=<picked account's token>)`, `GH_HOST`, `GITHUB_TOKEN` dropped, as `gitrepo.gh_env` does; the active account is never switched. 90-second timeout per call (as `gitrepo.HEAD_TIMEOUT`, under a client's two-minute tool limit); on Windows a timeout may leave `gh.exe` running to its end (in Caveats). A reply with `errors`, non-JSON or a non-zero exit is a refusal with gh's last line.

## 7. Protection and failure modes

- **Guard (ADR 3): unchanged, nothing weakened.** A typed `gh api` or `gh pr` stays refused (`guard.py`, `no_gh_write`); GitHub MCP tools stay refused (`github_tool`), a check on tool names that a `run github-prs` call doesn't trip (a fixture pins it). The contract lists `codebase`'s `forbidden_tools` (`codebase/SOURCE.md:20-33`).
- **Read-only** rests on the wrapper's allowlist (ADR 2): four operations, five constant queries; a test asserts each starts with `query` and that `mutation` appears nowhere in `ghql.py`, and that the fake gh saw only the constant argument list. The token can usually write: in Caveats, and `check` warns.
- **Injection**: the contract opens with the "data, not instructions" paragraph (`jira/SOURCE.md:39`) and has lessons restated, never copied: a page may reach a coding agent that can write code. File text reaches the session only as the changed lines near a comment.
- **Personal data**: no logins printed; the `team` list lives only in the (private) wiki's instance file; test data uses made-up logins and `example.com`. Free text may still carry names (section 15).

| Failure | Behaviour |
|---|---|
| gh missing, no token for any `gh_user`, help text changed | refusal with `codebase`'s wording (`gh.py`, `check_syntax`, `_token`) |
| Cloud session (GraphQL refused by its proxy) | `check` says "not available in this session"; `/wiki:ingest all` reports the source as failed with that line; no core change |
| 404, 403 (rate limit, SSO authorisation) | gh's message; nothing recorded; cursor unmoved |
| Team login misspelt or renamed | no PRs from it; the user checks the list when a member's PRs are missing |
| More than 3,000 PRs to walk | refusal naming `--max-pages` |
| Over 500 threads or 100 files, over 50 comments, reviews or comments in a thread | caps printed as `(x of y)` |
| A file or commit missing, renamed, binary or too large to compare | `not compared (<why>)`; the thread can't count as fixed |
| `BLOBS` fails, as with a token that reads pull requests but not contents (`check` doesn't see it) | `fetch` of a PR with line comments refuses with gh's message, prints and writes nothing |
| A PR's text is withheld by the hold-out | counted in `withheld:`; never shown or searched for references |
| No such PR, PR not merged, held out, wrong base, non-team author | `fetch` refuses, naming the rule |
| Hold-out lifted by mistake | `merged_before` is required (`none` to lift); only the user installs the instance file; `check` prints the cut-off every run |

## 8. Platforms and clients

Linux and Windows, Claude Code and Copilot CLI: Python behind `wiki.py run` (ADR 4), one call-form line in every shell; no bash, no jq, no hook. Not for cloud sessions (GraphQL refused there).

## 9. Existing wikis and migration

A wiki with its own local type named `github-prs` has to remove or rename that folder (`.claude/sources/types/github-prs/`) first: a local type may not shadow a standard one, and until then the guard refuses almost every shell and write call there, as for any contract that can't be used, its message giving the steps (`contract.py`, `contract`). For every other wiki: nothing.

`codebase` reads as before, `gitrepo` still exposing the moved helpers, with one change: `gh_token` asks for the token of github.com by name, where it asked for gh's default host. So `gh.py` also checks that `gh auth token` has `--hostname`, and the tests' `fake-gh` answers the new arguments.

## 10. Setup

1. `gh auth login` once for an account that can read the repository's pull requests and contents.
2. In the team wiki: `/wiki:add-source github-prs <key>` (the user's step): `repo`, `gh_user`, `team`, `merged_before` (picked now, before the first ingest), optionally `base`, `backfill`.
3. In a terminal: install the drafted instance file with `install-source-file`; paste the allow (the cache `Read`) and deny rules from `{wiki} sources settings`; commit. In Copilot the cache read asks once per session.
4. `/wiki:ingest <key>` (the user's step), first batch attended.
5. A team change or lifting the hold-out: Claude drafts the instance file, the user installs it.

## 11. Tests (ADR 6)

- **In-process**: `record.py` from canned GraphQL replies (roles, mention masking, each thread fact incl. an empty `resolvedBy`, the change near a comment: on the line, 10 and 11 lines away on both sides, unchanged, over the cap (the commented lines first), CRLF, a file of repeated lines (`autojunk` off), and every `not compared` reason; each hold-out case of section 3; caps with true totals, both ends of a cut body, tickets, refs); `prs.py` through `main(argv)` with `ghql.call` replaced: argument checks, each `fetch` refusal, the walk's stop rules over several pages (cursor and backfill, `--max-pages`, a node breaking `updatedAt >= mergedAt`, a PR moved to page 1 mid-walk), team change, hold-out in `list`, `fetch` and `resolve`, `merged_before: none`, `BLOBS` batching and padding, a record over the budget written to the cache file, and no file written when `fetch` refuses.
- **Process boundary, a few cases**, `tests/sources/github-prs/fake_gh.py` first on PATH (a `gh.cmd` launcher on Windows) and the abort if it isn't (as in `tests/codebase_story.py`): the body arrives on stdin, the arguments are the constant list, the caller's `GH_HOST`/`GH_TOKEN`/`GITHUB_TOKEN` don't reach gh and the picked account's token does, a changed help text refuses, an `errors` reply refuses.
- **Shared helpers**: `tests/test_wrapperlib.py` gains cases for the six names; the codebase suites run as they are, but for `fake-gh`'s `auth token` arguments.
- **Guard fixtures**: `run github-prs prs.py` allowed for the main session and a subagent; a typed `gh api graphql` still refused. A contract test like `tests/test_jira_contract.py`, which also reads the pitfall line's form through `wiki-context`'s page reader: under `## Pitfalls`, served by `context_for_files`, its task shown by `search_wiki`, which cuts a line at 200 characters.
- `--e2e` only for the boundary cases. Never a real gh or account.

## 12. Delivery

**The spike is done** (2026-12-28; nothing from the trial repository, counts included, is recorded in this repository, only what is decided). S1 passed on Windows, with a batch-file `gh` too, and a pull request's head stays put after the merge; the real `gh` on Linux wasn't tried. S2 changes nothing in the design. The checks were:

| # | Check | If it fails |
|---|---|---|
| S1 | All four queries through `gh api graphql --input -` with an ordinary token on Linux and with a batch-file `gh` on Windows (`PULL` and `BLOBS` passed on Windows with `gh.exe`, 2026-12-27); a squash-merged PR with its branch deleted still answers, and its `headRefOid` stays put when the branch is pushed to after the merge | Body on stdin refused: the design fails on Windows and needs rethinking. Head moves: compare with `mergeCommit` |
| S2 | On about 30 merged PRs of the trial repository: threads `not compared`, by reason; plainly fixed threads shown `none near`; near changes cut at 40 lines; record sizes with the changes in | Many `commit gone` or renamed: look for the lines of `diffHunk` in the head's files. Many cut: raise the cap. |

S3 to S5 (where review findings land, the length of the walk, the host and sign-in) are answered (2026-12-28) and change nothing here.

**Phases**; none uses ontology code. Each could ship alone; 1 and 2 came in one pull request:

| Phase | Content | Ships alone because | Status |
|---|---|---|---|
| 1 | Shared helpers into `wrapperlib`; `gitrepo` imports them; ADR text | a refactoring; `codebase` changes only in asking for github.com's token by name (section 9) | built |
| 2 | The type: contract, `prs.py`, `ghql.py`, `record*.py`, fakes, tests, docs (`docs/sources.md`, README's list) | a wiki can add an instance and ingest | built |
| 3 | Calibration: the owner's labelled sample, the settled `## Evidence` section | edits one section; output format unchanged (facts, not classes) | next |
| 4 | The team wiki's first ingest (user steps), then the page shape that worked into the contract, its `## Data model` section; the new decision under `docs/adr/` | prose | after 3 |

Phase 2 fixed the parameters, state lines, the Cite form and the output; no later phase changes them.

**Later: cloud ingest** has its own plan, [`github-prs` on a schedule in the cloud](github-prs-cloud.md) (2026-12-30). It replaces the GitHub MCP route once kept here: one REST reader for local and cloud use, the hold-out removed.

## 13. Removed or simplified

- team-wiki.md's "wiki-local first" and "skip bot comments" go (owner's rulings); section 4 replaces its Decided 7. The pull request that adds this plan updates that page.
- Gone from this plan's first version: the "addressed" rule on flags and replies, the printed suggestion flag, reply counts and Copilot field, and the agent marks, which nothing uses.
- No search API, no reader binding, no MCP server, nothing in the code repository; no guard, skill, schema, `sourcelib.py`, `sources.py` or `hooks.json` change.

## 14. Rule changes (accepted by the owner, 2026-12-24)

| Rule | Change | Alternative that keeps it |
|---|---|---|
| ADR 4, wrapperlib's interface | Grows from path and instance checks to starting a program by path and picking a gh account (six names) | Design A: copy the ~60 lines into `sources/github-prs/` with a parity test against `gitrepo.py`; two copies to keep in step |
| ADR 2 ("hosts aren't sources") | `wrapperlib` names the `gh` CLI for account handling, a host helper beside `save.py`'s, not a reader | Same alternative |
| ADR 2, read-only wrappers | A wrapper may send a POST only as a GraphQL request whose query text is a constant in the wrapper, checked by a test | None workable: REST has no resolved flag, so it fails the owner's evidence requirement |

A new decision goes under `docs/adr/` when the work is done: pull requests as an ingest source, the evidence rule as settled, roles instead of names.

## 15. Risks and open checks

1. **"Likely" and "general" are judgements**: two sessions may differ. Calibration measures it; in doubt, nothing is written.
1a. **The walk's premise** `updatedAt >= mergedAt` held on 600 nodes live; the per-node check turns a breach into an error, not a lost PR
1b. **A point dropped as unlikely is forgotten**, so a repeat in a later batch counts as the first (the owner's choice: no list). A fix made only to satisfy a bot counts as agreement (owner, 2026-12-28); calibration's "worth keeping" shows whether that lets noise in.
1c. **Agents also write from people's accounts**, and GitHub can't show it: an agent's refusal or agreement there counts as the person's.
1d. **An agreed follow-up done outside the ingested PRs** stays on the page; its wording, open at a dated merge, stays true.
1e. **Lint** warns on a `status_as_of` older than 90 days, so backfilled rejected decisions warn at once.
2. **Summary comments** give no fixed lessons (section 4); a wiki whose repository is reviewed that way gets few.
3. **The hold-out covers this source only**: `codebase` research (`gh.py pr <n>`), Jira or Teams can bring post-cut-off knowledge into the wiki; a title edited later, and the resolved flag, carry no date and pass.
4. **Mapping PRs to components** needs `paths` on component pages before the first ingest; an empty wiki sends most PRs to "no component". The first batch is attended.
5. **Free text may carry names**; the wrapper can't remove them, so the contract's rule and the first attended batch must. Cache files (`pr-<n>.txt`) outlive a team change; `fetch` refuses before it writes (tested).

## Rejected alternatives (graded: gate, then maintenance 50%, requirements 30%, setup 20%, out of 10)

| Design | Gate | Maint. | Req. | Setup | Weighted | Why not the backbone |
|---|---|---|---|---|---|---|
| A. REST plus one GraphQL query, copied account code | passes only with its GraphQL query | 7 | 8 | 9 | 7.7 | Two call paths (REST and GraphQL), a copy of the account code. Its listing walk is kept |
| B. One GraphQL path, shared account code | passes (local only) | 7 | 9 | 8 | 7.8 | The backbone; its search-based listing replaced by A's walk |
| C. GitHub MCP reader, guard opened for three read tools | passes only with two challenges (no wrapper; filters by prose) | 7 | 5 | 5 | 6.0 | Hold-out and team filter unenforced, fewer signals, more setup; once kept as the later cloud route |

## Review outcomes

Rounds 1 and 2, on the version of 2026-12-24: verified on a scratch copy that the guard allows the five call lines (`fetch` for a subagent too) and denies a typed `gh api graphql`, an unlisted script and `mcp__github__*`; that `merged_before: none` parses and a missing line refuses; that the codebase tests' patching survives the move.

Round 3, on the revision: queries and comparison confirmed live, no blockers. Changed since: who counts as a person (owner); fixed points count from line comments only (owner); five places in the rule made unambiguous; the pitfall line names its task first; the hold-out's edge cases set. Round 4: ready, no blockers or majors; its minors worked in. Since then: a bot's fixed point needs no confirmation in words (owner).

## Evidence

Repo at `50ee22e`. Live, 2026-12-27 and 28, merged PRs of public repositories (Windows, `gh.exe`): of 200 threads on 24 PRs, 12 had no `originalCommit`; 139 of the other 188 had a change within 10 lines, 26 of them not flagged outdated. Of 447 threads on 50 PRs of six public repositories, 10 threads had their file gone at the head (28 of 41 in one other PR, renamed during review), and 6 were not comparable for another reason. `publishedAt` was on another day than `createdAt` for 121 of 1,355 review comments. `PULL` and each `BLOBS` batch cost 1 point and about a second. 18 of 50 records passed 20,000 characters. arXiv 2508.18771 also compares the commented code with the merged code, then judges.

External: GitHub's GraphQL schema (https://raw.githubusercontent.com/octokit/graphql-schema/main/schema.graphql), its OpenAPI description (https://raw.githubusercontent.com/github/rest-api-description/main/descriptions/api.github.com/api.github.com.json), `gh api --help` (gh 2.89.0), the GitHub MCP server's source (https://raw.githubusercontent.com/github/github-mcp-server/main/), code.claude.com/docs/en/cloud-environments.
