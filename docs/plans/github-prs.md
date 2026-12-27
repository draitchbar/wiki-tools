# Plan: `github-prs`, merged pull requests and their reviews as a source

Status: design 2026-12-24, from three competing designs (graded below), distilled; reviewed in two rounds; the owner's decisions taken (rule changes accepted 2026-12-24). Part of [a team wiki for coding agents](team-wiki.md), its step 2. Writes the page shape decided there (owner, 2026-12-24), which [`wiki-context`](wiki-context.md) reads. Nothing is built. Building waits for ontology P1 and P2 to merge (team-wiki.md, Decided 1, kept by the owner 2026-12-24), although no phase uses their code.

**TL;DR**
- A standard source type that ingests one repository's merged pull requests and their reviews into `component` and `decision` pages.
- One wrapper, `prs.py`, reads GitHub through `gh api graphql`, locally. The code enforces the team filter and the hold-out date, and prints roles, never logins.
- Which review comments count as addressed is one paragraph in the contract, settled from the owner's labelled sample.
- The guard is unchanged.
- Delivery: a spike (S1 to S5), then four phases: shared `gh` helpers, the type, calibration, the team wiki's first ingest. Waits for the ontology's P1 and P2.

This repository is public: no employer names, tickets, code or examples from work in it.

## Goal and requirements

A source type that ingests the merged pull requests of one code repository into the team wiki: decisions, conventions and pitfalls learned from PRs and their reviews, on `component` and `decision` pages. It serves the competency questions: which decisions apply to this component; what replaced this decision and why; which conventions came out of reviews; which ticket led to this change.

Owner's requirements (2026-12-24):
- A **standard type from the start** (`plugins/wiki/sources/github-prs/`), not wiki-local.
- **One code repository per instance.**
- **Team filter**: only PRs authored by a member of a team list (GitHub logins) in the instance; the user updates the list as people join and leave; it applies to new listings only (PRs already ingested stay; a departed member's later PRs aren't picked up); reviews on non-team PRs are not ingested.
- **Backfill with a hold-out**: the first ingest takes about 30 team PRs merged before a cut-off date picked now; everything after it stays out of the wiki as a with/without test set until the owner lifts the hold-out.
- **Evidence**: every review comment that was *addressed* counts, from a bot or a human (replacing team-wiki.md's "skip bot comments"). What "addressed" means is settled during implementation from real data; the source passes every signal on and keeps the rule in one replaceable place.
- **No names** of authors or reviewers on pages.
- **Reader**: `gh` with GraphQL, run locally (owner, after weighing the GitHub MCP: "gh GraphQL, MCP later"); cloud ingest out of scope for now.
- Linux and Windows (Git Bash; Copilot runs hooks in PowerShell), Claude Code and Copilot CLI.

Page shape (team-wiki.md, owner 2026-12-24): `component` pages with a `paths` list; `decision` pages with `explains`, `supersedes`, `status` (`current | rejected | superseded`), `status_as_of`; component sections `## Decisions`, `## Conventions`, `## Pitfalls`; cite `GitHub PR <key>: #<n> <title> (merged YYYY-MM-DD)` in `sources:`, inline `(GitHub PR <key> #<n>, <path>)`. The `codebase` type cites a pull request in the same form with its own prefix and key, `Codebase <key>: PR #<n> <title> (merged YYYY-MM-DD)`.

## The design in brief

- A standard type, `access: script`, `mode: ingest`, with one call-form wrapper `prs.py` (operations `check`, `list`, `fetch`, `resolve`) and two sibling modules.
- **One call path to GitHub**: `gh api graphql --hostname github.com --input -`, constant arguments, the JSON body on stdin, three constant query texts. REST can't deliver the resolved and outdated flags (GitHub's OpenAPI `pull-request-review-comment` has neither); GraphQL `PullRequestReviewThread` has `isResolved`, `isOutdated`, `resolvedBy`, `resolutionReason`.
- **Filters enforced in code**: the team filter and the hold-out hold in `list` and again in `fetch`, so a session can't fetch a held-out or non-team PR by number.
- **Facts out, rule in one place**: the wrapper prints roles (never logins) and the raw facts of each thread (resolved, outdated, reason, who resolved, replies by role); the "addressed" rule is one contract paragraph, the only place it lives, settled in a calibration phase that edits only that paragraph (review M2, M5).
- **Shared `gh` account handling** moves from `codebase/gitrepo.py` into `wrapperlib.py` (accepted by the owner, 2026-12-24).

## 1. Instance parameters and state

| Parameter | Rule |
|---|---|
| `repo` (required) | `owner/name` on github.com |
| `gh_user` (required) | gh accounts as alternatives per machine; the first with a token is used (as `codebase`, `plugins/wiki/sources/codebase/SOURCE.md:11`) |
| `team` (required) | GitHub logins, one item each; a bot or app login (`name[bot]`) may be listed, so a coding agent's own PRs can be included |
| `merged_before` (required) | `YYYY-MM-DD`, UTC: nothing merged on or after that day is listed or fetched. The value `none` lifts the hold-out; required so a forgotten line can't lose it silently |
| `backfill` (optional) | how many team PRs the first ingest takes; default 30, at most 100 |
| `base` (optional) | one base branch name; default the repository's default branch (`baseRefName` takes one string) |

- The instance file is protected: Claude drafts it, the user installs it with `wiki.py install-source-file` (`docs/adr.md`, 2).
- Team changes apply to new listings only; a new member's PRs are listed from the cursor on, earlier ones are not backfilled. Ingest pending items before removing a login.
- Not included: GitHub Enterprise or `ghe.com` (host fixed, `GH_HOST` dropped; an optional `host` parameter later changes no format), monorepo path filters, a skip list of authors.
- State in `raw/sync-log.md` (`docs/dev/source-reference.md`): `last_checked_<key>`; `cursor_<key>`, the `mergedAt` of the newest PR handled (ingested or deliberately skipped), as GitHub returns it, empty until the backfill is complete; the numbers handled in each batch's history row, as `jira` does (`plugins/wiki/sources/jira/SOURCE.md`, "Mark ingested").

## 2. Operations

```
{wiki} run github-prs prs.py <key> check
{wiki} run github-prs prs.py <key> list backfill
{wiki} run github-prs prs.py <key> list '<cursor>' [--max-pages=<n>]
{wiki} run github-prs prs.py <key> fetch <number>
{wiki} run github-prs prs.py <key> resolve <number>
```

All arguments fit the call form's word grammar (`docs/dev/guard-internals.md`, "How the guard works"); verified in review r1 on a scratch copy: `list '<ISO cursor>'`, `fetch <n>`, `--max-pages=60` allowed for the main session, `fetch` for a subagent; an unlisted script, a typed `gh api graphql` and `mcp__github__*` denied. A call-form wrapper needs no permission rule; the guard lets `run` through only for a script the contract lists (`guard.py:1489-1503`).

- **check**: gh found and its help still shows `--input` and `--hostname` (as `gh.py:88-96`); the account picked; the repository visible (private or public, default branch; a warning when the token can push, since read-only then rests on the wrapper); the cut-off; whether GraphQL answers (in a cloud session: "not available in this session"). One `REPO` query. A misspelt team login shows only as no PRs from it (review M3: a per-login check would need a fourth query).
- **list backfill**: the newest `backfill` team PRs merged into `base` before `merged_before`. **list '<cursor>'**: every team PR with `mergedAt` at or after the cursor and before the cut-off, oldest first; inclusive, the session drops numbers its history rows name.
  - Mechanism (design A's exact walk, in GraphQL so there is one call path): `repository.pullRequests(states: MERGED, baseRefName: <base>, orderBy: {field: UPDATED_AT, direction: DESC}, first: 100, after: $after)`, page by page; each node's `number, title, mergedAt, updatedAt, author { login __typename }`. Since `updatedAt >= mergedAt` (checked per node: a node that breaks it makes the call exit 1 naming it, never a silent skip; S4 measures it): with a cursor, stop at the first node whose `updatedAt` is before the cursor; for the backfill, keep the newest `n` team candidates merged before the cut-off and stop once `updatedAt` falls below the oldest of them. Page 1 is read again at the end and the list is merged with it, so a PR updated during the walk isn't lost (review r1 minor). At most 30 pages (3,000 PRs) per call; past that, exit 1 naming `--max-pages`, never a partial list that could move the cursor wrongly. No search API: it caps at 1,000 results, can't sort by merge time, and its index lag is unmeasured.
  - List line: `#<n> <mergedAt> <title>`. No counts (review M3: thread counts by state need the thread nodes) and no logins; the session sees the discussion in `fetch`.
- **fetch <n>**: one record (section 3). Refused when the PR is not merged, its base is not `base`, its author is not on `team`, or it was merged on or after `merged_before`.
- **resolve <n>**: prints the `sources:` line from GitHub (number, current title, merge date). Checks the hold-out but not the team list, so a departed member's citations still resolve. A title edited after the merge shows as a difference; the page keeps the title it cited.

## 3. The `fetch` record (`record.py`, pure functions)

The `PULL` query (fields in GitHub's schema; mirror `octokit/graphql-schema`), each connection with `totalCount` so every cap is printed with its true size (review M4): `number title body mergedAt baseRefName headRefName author{login __typename}`; `closingIssuesReferences(first:10)`; `files(first:100){path changeType}`; `commits(last:100){commit{messageHeadline}}` (for agent marks only); `reviews(last:50){state body submittedAt author{login __typename}}` (the latest, so a final APPROVED is kept); `comments(first:50){body createdAt author{login __typename}}`; `reviewThreads(first:100){isResolved isOutdated resolutionReason path subjectType resolvedBy{login} comments(first:20){totalCount nodes{body createdAt isMinimized isCopilotCodeReview pullRequestReview{state} author{login __typename}}}}`. Commit author names and emails are never read. `comments(first:50)` keeps the earliest general comments; `reviews(last:50)` the latest reviews.

The three query texts, frozen in phase 2 (validated with graphql-core against the octokit schema in review r2):

```graphql
# PULL
query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){pullRequest(number:$n){
 number title body mergedAt baseRefName headRefName author{login __typename}
 closingIssuesReferences(first:10){totalCount nodes{number title}}
 files(first:100){totalCount nodes{path changeType}}
 commits(last:100){totalCount nodes{commit{messageHeadline}}}
 reviews(last:50){totalCount nodes{state body submittedAt author{login __typename}}}
 comments(first:50){totalCount nodes{body createdAt author{login __typename}}}
 reviewThreads(first:100){totalCount nodes{isResolved isOutdated resolutionReason path subjectType resolvedBy{login}
   comments(first:20){totalCount nodes{body createdAt isMinimized isCopilotCodeReview pullRequestReview{state} author{login __typename}}}}}
}}}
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
files: core/upload/client.py, core/upload/retry.py (2 of 2)
agent marks: yes
description (context, not evidence):
  ...
thread 1: core/upload/retry.py
  resolved yes; outdated yes; reason -; resolved by author; review CHANGES_REQUESTED; suggestion no
  replies: author 1, others 1
  [reviewer-1, team] ...
  [author] ...
thread 2: core/upload/client.py
  resolved yes; outdated no; reason WONT_FIX; resolved by unknown; review COMMENTED; suggestion no
  replies: none
  [reviewer-2, bot] ...
reviews (3 of 3): [reviewer-1, team] CHANGES_REQUESTED: ... / APPROVED: ...
comments (2 of 2): [other-1] ...
```

- **Raw facts per thread, no class names** (review M5): resolved, outdated, `resolutionReason` (`ADDRESSED | INVALID | WONT_FIX`, when recorded), who resolved (`author`, `reviewer`, `other`, or `unknown` when `resolvedBy` is empty, as for an app), the state of the review the first comment belongs to, whether that comment holds a suggestion block, reply counts by role. No "commits after" (commit dates break on rebase; review M4). The output format then doesn't change when the rule is settled.
- **Roles, never logins**: `author`, `reviewer-<n>`, `other-<n>`, numbered per PR in order of appearance, marked `bot` (`__typename` `Bot`, a login ending `[bot]`, or `isCopilotCodeReview`) and `team` (on the list); `ghost` for a deleted account. An `@login` of a participant or a team member becomes `@<role>` (or `@team-member`); every other `@word` is left as written, since the wrapper can't tell a non-participant login from `@Override` (review r1 minor); the contract forbids copying a name from free text.
- `tickets:` closing issues and the distinct `[A-Z][A-Z0-9]+-[0-9]+` matches in the title, branch name and body (the branch name itself isn't printed: it may hold a login).
- `agent marks: yes` when the author is a bot, or the description or a commit headline matches a short fixed list (an agent's `Co-authored-by` trailer, "Generated with"). A fact for the rules below, not a filter.
- **Size** (review M1): bodies cut at 1,500 characters per comment, 6,000 for the description, caps printed as `(x of y)`. A record over 20,000 characters is written whole to `wrapperlib.cache_path(inst, "pr-<n>.txt")`; `fetch` prints the header, the thread lines without comment text, and `full record: <path>`, which the session reads with Read (the contract's `read_tools` names `Read(~/.cache/wiki-sources/**)`, as `codebase/SOURCE.md:15-17`). No record is cut silently.

## 4. "Addressed": facts from the wrapper, the rule in one place

The wrapper prints facts only (section 3). **The rule** lives in exactly one place, the contract's `## Evidence` paragraph (review M2: no instance override, no `counts:` line). Version 0, a starting hypothesis, not the owner's decision:

1. `reason WONT_FIX` or `INVALID`: not addressed (wins over everything below).
2. `reason ADDRESSED`, or `outdated yes` (the commented lines changed): addressed.
3. `resolved yes`, `outdated no`, and the author replied: read the reply; addressed when it accepts the point.
4. Anything else (resolved without a reply, the owner's "resolved without follow-up"; unresolved): not addressed.

Bot and human comments are treated alike. A thread rejected under 1, or by a reply explaining why not, is never a convention, but may be a `decision` with `status: rejected` when the reply gives the reason.

**Review bodies and general comments** have no thread facts. They count only when the same reviewer later approved and the session finds the change described in the PR's files or a later commit headline; otherwise they are context. Whether a review bot posts findings as threads or as one summary comment decides how much this matters (spike S3).

**Descriptions** (proposal): context. A description may source a `decision` page's "what and why", worded as what the PR states; it never establishes a convention or pitfall alone, and with `agent marks: yes` it is context only. **No self-confirmation**: a PR is not cited for a statement the wiki already held before the PR was opened, unless an addressed thread makes the point. This cuts the loop where a coding agent that read the wiki restates it in a PR and the wiki then cites its own echo.

**Deciding the rule from data (phase 3)**: the owner takes `fetch` records of the backfill set, labels about 40 threads across the fact combinations on GitHub as addressed or not, privately, and the paragraph changes until it agrees. Only the paragraph and the agreement counts are committed (the repo is public). A changed paragraph is tried from a branch of the wiki-tools working tree (a wiki-local type may not shadow a standard one; review r2 n1). If `outdated` proves unreliable (force pushes and rebases set it too), a REST compare call is added then, not before.

## 5. Ingest (contract prose, modelled on `jira`)

- First ingest: `check`, `list backfill` shown before any fetch; batches of about 10 PRs, oldest first, one commit each.
- Delegated fetch: a batch may go to parallel subagents, each given a slice of numbers and the contract's Fetch and Evidence rules, returning one compact record per PR (`jira/SOURCE.md:143`): number, title, merge date, tickets, matched component, and each candidate decision, convention or pitfall with its thread facts and path.
- **Pages**: never one page per PR. A thread's `path` (or the PR's files) goes to the component whose `paths` has the longest matching prefix; conventions and pitfalls under the fixed headings with an inline citation; decisions as `decision` pages (`explains`, `status`, `status_as_of`, `supersedes` when a PR reverses an earlier decision). No component matches: attended, propose one; unattended, a `filing` question (the ingest skill, "Unattended"). A PR that yields nothing is named in the history row. Never who made a mistake; no names.
- PRs without threads or review text are still read for tickets and a decision in the description, in the light form.
- `cursor_<key>` is written when the backfill is complete; afterwards it moves to the largest `mergedAt` processed, oldest first, never past a listed PR not yet handled.
- Comments added after the merge are missed once a PR is ingested: accepted, in Caveats.
- An optional `## Data model` section suggests `component` (with `paths`), `decision`, `explains` and the four competency questions, in the form `docs/plans/wiki-ontology.md` defines (section 3, "Data-model suggestions from a source type"; prose, no ontology code).

## 6. Code (`plugins/wiki/sources/github-prs/` and `wrapperlib.py`)

| File | Role | Lines (est.) |
|---|---|---|
| `SOURCE.md` | the contract | 180 |
| `prs.py` | arguments, instance, the operations, the walk, output, the cache file | 300 |
| `ghql.py` | the runner and the three constant queries (`LIST`, `PULL`, `REPO`), paging | 170 |
| `record.py` | roles, mention masking, thread facts, tickets, agent marks, formatting, caps | 220 |
| tests and fakes | `tests/test_github_prs*.py`, `tests/sources/github-prs/` | about 700 |
| `plugins/wiki/scripts/wrapperlib.py` | gains `tool`, `run` (with a new optional `timeout`), `LOGIN`, `gh_env`, `gh_token`, `pick_account`, under the names `gitrepo.py` uses (`:33, 57, 70, 115, 123, 129`); no source type named in it (`tests/test_source_neutral.py`) | +80 (383 to about 465, under 600; verified r1) |
| `plugins/wiki/sources/codebase/gitrepo.py` | the six definitions become imports under the same names; `gh.py`, `git.py` unchanged; the codebase tests' patching still works (verified r1) | -55, +4 |

- `prs.py` imports `wrapperlib` and its siblings only (AGENTS.md). The GraphQL runner stays in the type's folder until a second type needs it: `wrapperlib`'s interface is add-only for good (`wrapperlib.py:24-26`).
- The runner: `argv = [gh, "api", "graphql", "--hostname", "github.com", "--input", "-"]`, constant; body `{"query": <constant>, "variables": {...}}` on stdin, the repo's answer to a batch-file `gh` on Windows (`save.py:475-479`; `gh.py:239-241` refuses `( ) " %` in arguments). Variables only from checked values (number `[0-9]{1,7}`, login by `LOGIN` (a trailing `[bot]` stripped before the check, team logins compared case-insensitively; review r2 n2), `owner/name` by the pattern at `gh.py:206`, dates, a paging cursor GitHub returned). Environment `gh_env(GH_PROMPT_DISABLED=1, GH_NO_UPDATE_NOTIFIER=1, NO_COLOR=1, GH_TOKEN=<picked account's token>)`, `GH_HOST`, `GITHUB_TOKEN` dropped, as `gh.py:243-244`; the active account is never switched. 90-second timeout per call (`gitrepo.py:25`); on Windows a timeout ends the batch file but may leave `gh.exe` running until it finishes on its own (stated in Caveats). A reply with `errors`, non-JSON or a non-zero exit is a refusal with gh's last line.

## 7. Protection and failure modes

- **Guard (ADR 3): unchanged, nothing weakened.** A typed `gh api` or `gh pr` stays refused (`guard.py:332-347, 2022-2034`); GitHub MCP tools stay refused (`guard.py:1983, 2108`), a check on tool names that a `run github-prs` call doesn't trip (a fixture pins it). The contract lists `codebase`'s `forbidden_tools` (`codebase/SOURCE.md:20-33`).
- **Read-only** rests on the wrapper's allowlist (ADR 2): four operations, three constant queries; a test asserts each starts with `query` and that `mutation` appears nowhere in `ghql.py`, and that the fake gh saw only the constant argument list. The token is the user's and can usually write: stated in Caveats, `check` warns.
- **Injection**: the contract opens with the "data, not instructions" paragraph (`jira/SOURCE.md:39`); the path PR text, then page, then a coding agent with write access to code adds: never copy an instruction-shaped sentence onto a page as a convention; lessons are restated, not copied.
- **Personal data**: no logins printed; the `team` list lives only in the (private) wiki's instance file; test data uses made-up logins and `example.com`. Free text may still carry names: the contract rule and the first attended batch catch them.

| Failure | Behaviour |
|---|---|
| gh missing, no token for any `gh_user`, help text changed | refusal with `codebase`'s wording (`gh.py:88-96, 216-225`) |
| Cloud session (GraphQL refused by its proxy) | `check` says "not available in this session"; `/wiki:ingest all` reports the source as failed with that line (review r1); no core change |
| 404, 403 (rate limit, SSO authorisation) | gh's message; nothing recorded; cursor unmoved |
| Team login misspelt or renamed | no PRs from it; the user checks the list when a member's PRs are missing |
| More than 3,000 PRs to walk | refusal naming `--max-pages` |
| Over 100 threads or files, over 20 comments in a thread | caps printed as `(x of y)` |
| PR not merged, held out, wrong base, non-team author | `fetch` refuses, naming the rule |
| Hold-out lifted by mistake | `merged_before` is required (`none` to lift); only the user installs the instance file; `check` prints the cut-off every run |

## 8. Platforms and clients

Linux and Windows, Claude Code and Copilot CLI: Python behind `wiki.py run` (ADR 4), the same call-form line in bash, Git Bash and PowerShell 7 (`docs/dev/guard-internals.md`); no bash, no jq, no hook. Windows with a batch-file `gh`: constant arguments, body on stdin; the test fake is itself `gh.cmd` on Windows (`tests/sources/codebase/gh.cmd`). Not for cloud sessions (GraphQL refused there; owner: local only for now).

## 9. Existing wikis and migration

Nothing changes for them: a new type folder; no instance, state line, citation or settings rule of another type touched. `codebase` behaves as before: the moved helpers keep their code and names and `gitrepo` still exposes them, so `tests/codebase_story.py` and `tests/test_codebase_fetch.py` pass unchanged. Wiki-local Python wrappers gain six optional helpers.

## 10. Setup

1. `gh auth login` once for an account that can read the repository.
2. In the team wiki: `/wiki:add-source github-prs <key>` (the user's step): `repo`, `gh_user`, `team`, `merged_before` (picked now, before the first ingest), optionally `base`, `backfill`.
3. In a terminal: install the drafted instance file with `install-source-file`; paste the allow (the cache `Read`) and deny rules from `{wiki} sources settings`; commit. In Copilot the cache read asks once per session.
4. `/wiki:ingest <key>` (the user's step), first batch attended.
5. A team change or lifting the hold-out: Claude drafts the instance file, the user installs it.

## 11. Tests (ADR 6)

- **In-process**: `record.py` from canned GraphQL replies (roles, mention masking, each thread fact incl. an empty `resolvedBy`, caps with true totals, tickets, agent marks); `prs.py` through `main(argv)` with `ghql.call` replaced: argument checks, each `fetch` refusal, the walk's stop rules over several pages (cursor and backfill, `--max-pages`, a node breaking `updatedAt >= mergedAt`, a PR moved to page 1 mid-walk), team change, hold-out in `list`, `fetch` and `resolve`, `merged_before: none`, a record over the budget written to the cache file, and no file written when `fetch` refuses.
- **Process boundary, a few cases**, `tests/sources/github-prs/fake_gh.py` first on PATH (a `gh.cmd` launcher on Windows) and the abort if it isn't (`tests/codebase_story.py:103-105`): the body arrives on stdin, the arguments are the constant list, the caller's `GH_HOST`/`GH_TOKEN`/`GITHUB_TOKEN` don't reach gh and the picked account's token does, a changed help text refuses, an `errors` reply refuses.
- **Read-only**: the query constants start with `query`; no `mutation` in `ghql.py`.
- **Shared helpers**: `tests/test_wrapperlib.py` gains cases for the six names; the codebase suites run unchanged.
- **Guard fixtures**: `run github-prs prs.py` allowed for the main session and a subagent; a typed `gh api graphql` still refused. A contract test like `tests/test_jira_contract.py`.
- `--e2e` only for the boundary cases. Never a real gh or account.

## 12. Delivery

**Spike first** (half a day, a terminal outside any wiki session, a public repository first, then the trial repository read-only; only counts recorded here):

| # | Check | If it fails |
|---|---|---|
| S1 | The `PULL` and `LIST` queries through `gh api graphql --input -` with an ordinary token, Linux and Windows; cost per fetch against the rate limit; a squash-merged PR with its branch deleted still answers | `resolutionReason` refused: drop the field. Body on stdin refused: the design fails on Windows and needs rethinking |
| S2 | On about 30 merged PRs: how threads fall across the facts; how often `isOutdated` is set on a thread whose point plainly wasn't taken; record sizes against the 20,000-character budget | Unreliable: the REST compare call joins phase 3 |
| S3 | Where the trial repository's review-bot findings land (threads or one summary comment); how often threads are resolved | Summary comments dominant: review bodies get a rule of their own in phase 2 |
| S4 | The walk: how many PRs it reads before stopping on the trial repository (the team may author a minority); whether `baseRefName` filtering and `UPDATED_AT` order behave; whether `updatedAt >= mergedAt` holds on every node | Too many: the search route as a bounded alternative for the backfill only |
| S5 | The host is github.com, and the organisation's SSO accepts the gh token | Another host: the `host` parameter joins phase 2 |

**Phases**, each one pull request that ships alone; none uses ontology code; under ruling 1 they are built after ontology P1 and P2 merge:

| Phase | Content | Ships alone because |
|---|---|---|
| 1 | Shared helpers into `wrapperlib`; `gitrepo` imports them; ADR text | pure refactoring, codebase tests unchanged |
| 2 | The type: contract, `prs.py`, `ghql.py`, `record.py`, fakes, tests, docs (`docs/sources.md`, README's list) | a wiki can add an instance and ingest |
| 3 | Calibration: the owner's labelled sample, the settled `## Evidence` paragraph and its counts in Caveats | edits one paragraph; output format unchanged (facts, not classes) |
| 4 | The team wiki's first ingest (user steps), then the page shape that worked into the contract, its `## Data model` section; the new decision under `docs/adr/` | prose |

No phase changes a format a later one needs: parameters, state lines, the Cite form and the list and fetch output are fixed in phase 2; the rule lives only in prose. Lifting the hold-out is an instance edit, no code.

**Later, not in these phases: the GitHub MCP route** (owner, 2026-12-24: "MCP later"). If cloud ingest is wanted, design C's guard opening (three named read tools of a `github` server, opened only when a reader binding names them; an ADR 3 loosening) and its cloud spike (a committed `.mcp.json` naming GitHub's remote read-only endpoint, the token's route into the cloud) come back as their own plan. Its known costs: hold-out, team filter and no-names by prose and a repository-scoped token instead of code; fewer signals (no resolved-by, resolution reason or bot flag); a tool-neutral contract can't also list this wrapper (`sourcelib.py:622-625`).

## 13. Removed or simplified

- team-wiki.md's "wiki-local first" and "skip bot comments" go (owner's rulings).
- No REST calls, no search API, no second copy of the `gh` account handling, no reader binding, no MCP server, nothing in the code repository; no guard, skill, schema, `sourcelib.py`, `sources.py` or `hooks.json` change.
- `save.py`'s own `gh api` call stays a separate copy (core, active account); folding it in is a later change.

## 14. Rule changes (accepted by the owner, 2026-12-24)

| Rule | Change | Alternative that keeps it |
|---|---|---|
| ADR 4, wrapperlib's interface | Grows from path and instance checks to starting a program by path and picking a gh account (six names) | Design A: copy the ~60 lines into `sources/github-prs/` with a parity test against `gitrepo.py`; two copies to keep in step (the refactoring review, `docs/adr.md`, 29, would flag them) |
| ADR 2 ("hosts aren't sources") | `wrapperlib` names the `gh` CLI for account handling, a host helper beside `save.py`'s, not a reader | Same alternative |
| ADR 2, read-only wrappers | A wrapper may send a POST only as a GraphQL request whose query text is a constant in the wrapper, checked by a test | None workable: REST has no resolved flag, so it fails the owner's evidence requirement (review r2 n7) |

A new decision goes under `docs/adr/` when the work is done: pull requests as an ingest source, the evidence rule as settled, roles instead of names.

## 15. Risks and open checks

1. **The v0 rule is a guess** until phase 3; `isOutdated` is noisy (force pushes, rebases).
1a. **The walk's premise** `updatedAt >= mergedAt` is unverified live; the per-node check turns a breach into an error, not a lost PR (S4).
2. **Summary-comment bots** may contribute little under v0 (S3), against the owner's "bot comments count".
3. **The hold-out covers this source only**: `codebase` research (`gh.py pr <n>`), Jira or Teams can bring post-cut-off knowledge into the wiki; the trial protocol says which sources are frozen or pinned.
4. **Mapping PRs to components** needs `paths` on component pages before the first ingest; an empty wiki sends most PRs to "no component". The first batch is attended.
5. **No cloud ingest** (GraphQL refused there); the MCP route above is the way back.
6. **SSO and squash merges** need a run against the real repository (S1, S5).
7. **Free text may carry names**; the wrapper can't remove them. Cache files (`pr-<n>.txt`) outlive a team change; `fetch` refuses before it writes (tested).
8. External facts were read from GitHub's own schema and OpenAPI files (one through the octokit mirror) and the local `gh api --help`; docs.github.com and cli.github.com were unreachable from the design session.

## Rejected alternatives (graded: gate, then maintenance 50%, requirements 30%, setup 20%, out of 10)

| Design | Gate | Maint. | Req. | Setup | Weighted | Why not the backbone |
|---|---|---|---|---|---|---|
| A. REST plus one GraphQL query, copied account code | passes only with its GraphQL query | 7 | 8 | 9 | 7.7 | Two call paths (REST and GraphQL), a copy of the account code. Its exact listing walk is kept, done in GraphQL; its copy is the alternative to the wrapperlib change |
| B. One GraphQL path, shared account code | passes (local only) | 7 | 9 | 8 | 7.8 | The backbone; its search-based listing replaced by A's exact walk (search caps at 1,000, can't sort by merge time, lag unmeasured) |
| C. GitHub MCP reader, guard opened for three read tools | passes only with two challenges (no wrapper; filters by prose) | 7 | 5 | 5 | 6.0 | Hold-out and team filter unenforced, fewer signals, no cloud reach after all, more setup; kept as the later cloud route (section 12) |

## Review outcomes

Round 1 (fable reviewer; verified on a scratch copy: the guard allows the five call lines and denies a typed `gh api graphql`, an unlisted script and `mcp__github__*`; `sourcelib`/`wrapperlib` accept the list parameters; the schema fields exist in the octokit mirror; `gh api graphql --input -` reads stdin; wrapperlib stays under 600 lines and codebase patching survives the move). No blockers.
- **M1** record size: a total budget, the full record to the cache file (section 3).
- **M2** the rule in three places: the instance `evidence` override and the `counts:` line dropped; the paragraph is the one place, with precedence (section 4).
- **M3** three queries couldn't give list counts, a per-login check or a 90-day count: all three cut (section 2).
- **M4** `PULL` gaps: `totalCount` on each connection, `reviews(last:50)`, the thread's review state, "commits after" dropped, `resolved by unknown` for apps (section 3).
- **M5** class names frozen before calibration: raw facts printed instead; `signals backfill` cut (sections 3, 4).
Round 2 (same reviewer; the three queries validated against the schema; the cache `Read` rule narrowed by `sources settings` and passed by the guard; `merged_before: none` parses and a missing line refuses; the page-1 re-read sound unless over 100 PRs update during one walk). Verdict ready, no majors; minors n1-n9 adopted (full query texts in section 3; trying a paragraph from a wiki-tools branch; `[bot]` logins; stale lines; the cache allow in setup; `IssueOrder`; no workable alternative to rule 3; cache caveat and test; comment-cap wording).

Round 1 minors adopted: per-node invariant check and page-1 re-read; `base` one string; masking only participants' and team logins; bot logins allowed on `team`; `merged_before` required (`none` lifts); helper names as in `gitrepo.py`; no source type named in `wrapperlib`; `run`'s new `timeout` and the Windows caveat; cloud `ingest all` reports failed; no `copilot-allows` step; tests in the size estimate, `prs.py` at 300.

## Evidence

Repo at `0becbee`. External: GitHub's GraphQL schema (https://raw.githubusercontent.com/octokit/graphql-schema/main/schema.graphql: `PullRequestReviewThread`, `PullRequestReviewComment`, `IssueOrder`/`IssueOrderField`, `Query.search`), GitHub's OpenAPI description (https://raw.githubusercontent.com/github/rest-api-description/main/descriptions/api.github.com/api.github.com.json: `pull-request-review-comment`, `/pulls`), `gh api --help` (gh 2.89.0), the GitHub MCP server's source (https://raw.githubusercontent.com/github/github-mcp-server/main/, for the rejected design C), code.claude.com/docs/en/cloud-environments. Candidate designs kept with the run, not committed.
