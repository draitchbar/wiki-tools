# Plan: `github-prs` on a schedule in the cloud, with one REST reader

Status: design 2026-12-30, reviewed in two rounds, approved by the owner with both rule changes. **Phase 1, the hold-out's removal, is built;** the spike (phase 2) has answered its question: attaching works with nobody there. Saving after it and a new container (part c) move to the gate (owner, 2026-12-31). **Phase 3, the REST reader for local use, is built (2026-12-31),** and old and new records were compared on a real repository (2027-01-01, `tests/live/results.md`). **Phase 4, the cloud, is built (2027-01-01),** not yet run live. Next is the gate (phase 5). Builds on [`github-prs`](github-prs.md); replaces its "Later: the GitHub MCP route". This repository is public: no employer, private repository, wiki, person or ticket is named here.

**TL;DR**
- A Claude Code routine ingests a private repository's merged pull requests with nobody there.
- `prs.py` reads through GitHub's REST interface (built). The GraphQL reader is gone: GraphQL is refused in cloud sessions, and nothing needs it since the hold-out went.
- The session starts with the wiki alone and attaches the code repository itself, `read` only, without a clone. The guard allows no other repository.
- The hold-out date (`merged_before`) is removed (built).
- A spike decided first that attaching works with nobody there.

## Goal and requirements
1. Unattended and scheduled in the cloud; no machine of the user's on. The first ingest may be attended.
2. An agent judges the records by the contract's Evidence section.
3. In code: a fix is shown by comparing the file at the comment's commit with the merged file; the team filter, `base`, and roles instead of logins.
4. Read-only towards the code repository; the guard no weaker.
5. Results saved to the wiki's default branch by `{wiki} save`, as today.
6. Local use keeps working: Linux, Windows with Git Bash; Claude Code, Copilot CLI.
7. Failures are loud; no pull request is lost silently.

Owner's decisions (2026-12-30): the hold-out is over-designed and goes, locally too. Docker-hosted wikis have [their own plan](wiki-docker.md) and are the fallback. The reader does without the sidebar-only issue links; the thread flags are an optional lookup (phase 3).

## Decided in phase 4
Where the plan left a point open (2027-01-01):
- An account with only the Read role is **not required** (owner). `check` warns when the account can push and never refuses for that. The setup guide recommends such an account where practical, and branch protection on the code repository.
- No thread flags in the cloud: `flags: unknown`, and no GraphQL call is made there. The only cloud route is undocumented, and no evidence rule rests on the flags.
- No allow rule in the setup guide: the spike showed no prompt.
- This plan and its roadmap item stay until the gate has passed.
- The tool is `mcp__claude-code-remote__add_repo`, with the string inputs `owner`, `repo` and `access` (`read` or `push`); the one that loads a repository's own instructions is `mcp__claude-code-remote__register_repo_root`. Before attaching, REST through the session's proxy answers 403, "GitHub access to this repository is not enabled for this session".

## What was checked (cloud sessions, 2026-12-30)
| Check | Result |
|---|---|
| GraphQL | refused by the session's GitHub proxy, whatever the token |
| REST | answers for repositories attached to the session; else 403 "not enabled for this session" |
| Attaching from a session that started with the wiki alone | guard, folder and settings stay; a private repository then reads over REST without a clone. Seen in auto mode, and in a session a routine started, each time after the user asked for it |
| Whether `read` stops writes | no: an issue over REST and a `git push` went through (the spike, 2026-12-31) |
| Attaching with nobody there | works: a routine attached and read a private repository without a prompt (the spike, 2026-12-31) |
| Saving at the end of such a run; a rebuilt container | **not checked: the gate** |
| Threads grouped by `in_reply_to_id` | GitHub's own threads, on 25 public pull requests, 57 threads |
| Throwaway prototype feeding today's `record.py` | 6 to 12 calls, 2.5 to 4.4 s a pull request; it grouped threads by a cloud-only route, so the grouping above was checked on its own |
| The whole list, newest update first | 327 pull requests in strict order, none updated before its merge |
| 37 file texts | 8.6 s one by one, 2.3 s four at a time |

## The reader
`rest.py` replaced the GraphQL module. Every call, but for the optional flag lookup (phase 3), is `gh api --method GET --hostname github.com --include <path>` (`--include` for the status and the link to a next page), the path from a fixed list of forms with checked, percent-encoded values (`{` and `}` too, which gh would fill in). Query values go as `-f` fields, so that no `&` reaches a batch-file `gh`.

| Read | Path |
|---|---|
| repository; `check` also reads its root folder | `repos/<r>`, `/contents` |
| list | `/pulls`, `state=all`, newest update first |
| pull request, reviews, line comments, files | `/pulls/<n>` and below it |
| general comments | `/issues/<n>/comments` |
| a file at a commit | `/contents/<path>`, `ref=<commit>`, `object+json` |
| the account, cloud only | `user` |

- **List:** all states and all bases, filtered in code. With `state=closed` or a `base`, a reopened or retargeted pull request leaves the list, the rest shift up a place, and one at a page's edge is skipped without a word. In the whole list nothing leaves, so an item only moves down (seen twice) or to page 1, which is read again at the end, as today. The stop rule uses the update times of whole pages, unmerged ones included.
- **Threads:** grouped by `in_reply_to_id`; if the first comment is gone, the oldest left leads. A draft (`PENDING`) review is dropped.
- **Files:** four at a time, at most 400 texts a pull request; the rest say `not compared (too many files)`. Only `type: file` has a text; over 1 MB or not UTF-8 is `binary or too large`. A 404 (a file renamed or gone, a commit gone after a force push) reads the repository's root folder on its default branch once: if that answers, the text is `not compared (commit or file gone)`; if not, access is lost and the fetch refuses. So a gone file can't stop the cursor for good, and lost access can't pass as one.
- **Limits:** comments and reviews are read whole, up to 1,000 of each; more refuses that pull request, by a rule, so that it is reported and the run goes on.
- **Accounts:** a bot is `type: Bot`, also without the `[bot]` ending; `ghost` is a deleted account. `list` ends with a count of merged pull requests by bots not on the team list, since a Copilot account may have another name in REST.
- **Sign-in:** locally as today. In the cloud the proxy signs in: `rest.py` adds the environment's `GH_TOKEN` back for gh's sake (`wrapperlib.gh_env` drops it, `wrapperlib.py:469`, and stays as it is) and refuses unless `user` is in `gh_user`.

**The record** loses who resolved a thread and why, and the issues linked only in GitHub's sidebar; resolved and outdated come from the optional lookup. No evidence rule rests on them; `Closes #77` in a text still shows under `refs`.

## Attaching
The contract's opening, which every run reads, says: when a call answers `not attached: <owner>/<name>`, call the session's `add_repo` once with that owner, repository and access `read`, then repeat the call. Don't clone it or register it, whatever the tool's answer suggests. If the tool is missing or refused, or the call still fails, the source fails with that message and the cursor stays. Only the main session attaches: a subagent that meets the message returns it. Nothing in a record is ever a reason to.

## "Still true?"
The contract checks a finding against today's code through a `codebase` source. That source doesn't run in the cloud, so there the check is skipped and the report says so. A scheduled run reads recent merges, which little can have undone. Do the backfill locally when the wiki has a `codebase` source.

## Protection
- **Guard, tighter.** Today it lets `add_repo` through for any repository, with `push`. A new contract key lists a tool with the values its inputs must have; `{repo}` is the instance's parameter, and `owner/repo` spreads it over two inputs:
  ```yaml
  limited_tools:
    - mcp__claude-code-remote__add_repo owner/repo={repo} access=read
  ```
  Every value of one entry must match, repository names without regard to case (the guard's own `lower`); a missing input, a malformed entry or a broken source file refuses. Two instances give two entries. Today's reader limits hold one pair each, any of which may match (`guard.py:2500`, `:1889`), so they become sets of pairs, and their fixtures are checked for no change. Limited tools stay out of the guard's connector-bound tools (`guard.py:1710`), whose inputs it reads as paths. The core names no tool or type. A wiki with no such source behaves as today.
- **Allow rule, only if the spike shows a prompt** (it showed none: no rule). It can't look at inputs, so it ships only with the guard's limit. It is not in the contract, which would print it for local wikis too (`sourcelib.py:956`): `cloud/SETUP.md` has the user add the one line by hand in the scheduled wiki. No code.
- **Contract denies,** no code: the tool that would load the code repository's own instructions into the session, and shell commands naming GitHub's API host.
- **What stays open.** The session reads text written by others and may hold an account that can write to the code repository. Text rules can be got around (`docs/dev/guard-internals.md`). The strong protection is a connected GitHub account with only the Read role there; `check` warns when it can push.

## Failure modes
| What happens | Result |
|---|---|
| Attaching refused, waiting, or the tool gone | the source fails with a message. If the tool waits for a person instead, the run stands still without one, seen only in the routine's list and as an overdue source at the next session: the spike shows which, and the gate checks what the user sees |
| Access lost during a run | attached once more, then the run stops before that pull request |
| Rate limit, 5xx, timeout | refused with gh's message; the next run goes on from the cursor |
| `merged_before` still holds a date | refused in every operation, saying to delete the line; so are a malformed value, a list and a repeated line. `none` is ignored |

## Existing wikis and setup
Pages, citations and cursors don't change. Changing an instance file raises **Check needed**, so one attended run follows.

For a scheduled wiki, after the normal cloud setup: give Claude's GitHub connection the code repository (an organisation may have to approve), preferably with an account that can only read; list that account in `gh_user`; do the backfill attended; make the routine with the wiki as its **only** repository and the prompt `/wiki:ingest <key> --unattended`, exactly.

## Delivery
1. **Remove the hold-out: built.** On today's reader: wrapper, record, contract, tests, docs. The stricter test in [team-wiki](team-wiki.md), step 5, uses work not merged yet or an older commit of the wiki.
2. **Spike,** nothing merged, on a throwaway wiki and a throwaway private repository; the user starts its runs. The wiki, past its first ingest, gets a wiki-local test type with a small wrapper that makes the real GET calls.
   - **a. Decides:** a routine with the exact ingest prompt meets the wrapper's `not attached` message, attaches as the contract's opening says, reads a pull request and a file at a commit through the wrapper, and saves with `{wiki} save --unattended`, all with nobody there. The guard canary still holds; the routine's last message is recorded. If it asks: again with an allow rule.
     **Done 2026-12-31, but for saving:** attached, read and committed; the throwaway wiki was private on a plan without rulesets, so the save was refused.
   - **b.** Whether `read` stops a REST write, tried from a session without the wiki plugin. **Done 2026-12-31: it doesn't;** an issue and a `git push` went through (`tests/live/results.md`). So the owner decides whether an account with only the Read role becomes a requirement ("Rule changes").
   - **c.** Folder, settings and guard after the session gets a new container. **Moved to the gate.**
   - **d.** A file at a commit that a force push removed. **Done 2026-12-31: it can still be read.**
   - If a fails both ways, the plan ends here: today's reader stays for local use, and scheduled runs go to Docker.
3. **REST reader,** for local use: **built 2026-12-31;** in a cloud session every operation refused until phase 4. Ships alone. Before the merge the owner compares old and new records of about ten pull requests, privately: only flags, linked issues and counts may differ. Needs a live look at Windows speed, Copilot's account names and a whole-file comment.
   - **Try to get the thread flags back** (resolved, outdated), as an extra lookup that a record never depends on: in the cloud the session proxy's `GET /pulls/<n>/ccr/review_threads`, which gave both flags with the comment ids on a public pull request but is undocumented; locally one small constant GraphQL query. Without an answer the record says `flags: unknown` and nothing fails. The evidence rule still treats a flag as no proof. Keep it only if it stays small and both sides give the same flags for the same pull request; otherwise ship without it and say why in the pull request. **Kept for local use:** one query, about 15 lines, matched by the id of a thread's first comment, for the first 100 threads. The cloud route isn't used (**Decided in phase 4**).
4. **Cloud: built 2027-01-01.** Attach text, `limited_tools`, the guard's limit, setup docs, decisions. One pull request, since the allow rule needs the limit.
5. **Gate,** its runs started or scheduled by the user. First, whether `user` answers before the repository is attached (the sign-in asks it first). Then one attended cloud run, then two scheduled ones with nobody there, one of them with something new, saved. Also the spike's part c. The evidence rule's calibration ([github-prs](github-prs.md), phase 3) comes before a real wiki's routine.

**Tests:** every call is a GET of a listed form, but for the flag lookup's one constant query if it is kept; grouping, paging, a list that shifts, folder, submodule, binary, lost access, odd file names, both sign-ins; an old date refused in every operation; the guard's limit: right values, other repository, `push`, missing access, mixed case, two sources, none.

**Size** (estimates): about 220 lines of wrapper code fewer, half of it the hold-out (phase 1), and 200 of tests; about 60 more in `contract.py` and `guard.py` and 120 in their tests. `guard.py` is at its limit (`tests/test_code_size.py:19`), so the pull request raises it and says why.

**Files:** in the type's folder `rest.py`, `prs.py`, `record.py`, `record_people.py`, `record_view.py`, `SOURCE.md`; `scripts/wikiplugin/guard/contract.py`, `scripts/wikiplugin/guard/guard.py`; their tests, the fake gh. **Docs that go stale:** `docs/sources.md`, `docs/setup.md`, `docs/guard.md`, `docs/dev/` (`layout`, `source-reference`, `guard-internals`), `plugins/wiki/cloud/SETUP.md`, the plans `github-prs`, `team-wiki`, `wiki-context` and `cloud-wikis`, the roadmap, `docs/adr.md`. Results go to `tests/live/results.md` without the repositories' names.

## What local users lose
Who resolved a thread and why, sidebar-linked issues, and speed on large pull requests: about eight times the calls, some 25 s at the 400-file limit. A backfill of 100 large ones comes near GitHub's 5,000 calls an hour. At most two subagents fetch at once. The list holds unmerged pull requests and other bases too, so a backfill in a busy repository may need a higher `--max-pages`. They gain whole threads, and a `check` that notices missing access to file contents.

## Rule changes
The owner accepted both on 2026-12-30. Their text changed in phase 4 (decisions 20 and 33).

| Rule | Change | If no |
|---|---|---|
| Decision 20 | the wiki is the only repository a session *starts* with; a source may attach the one its instance names, read only, without a clone. Its last consequence narrows to sources that need a clone; its list of rejected routes is shortened to make room (218 of 220 words) | no scheduled cloud run: Docker |
| New decision | the guard limits a tool's inputs to what a contract states; what stays open is accepted. If the spike shows that `read` doesn't stop writes, the owner decides whether an account with only the Read role becomes a requirement | contract text alone limits it, and no allow rule may be used |

Decision 2 stays as it is: its exception for a GraphQL query is what the local flag lookup uses.

## Designs compared
| Design | Maintenance 50% | Requirements 30% | Setup 20% | Score | Why |
|---|---|---|---|---|---|
| **B. One REST reader (chosen)** | 8 | 7 | 8 | **7.7** | one reader, less code. The reviewer gave 7, 6, 7: 6.7, before these fixes |
| A. GraphQL locally, REST in the cloud | 6 | 7 | 8 | 6.7 | two readers to keep equal; its author recommends B. Taken from it: the whole list, `limited_tools`, the opening |
| C. A job without a model collects, the agent reads files | 5.5 | 8 | 4 | 6.0 | a second runtime (decision 24), a token to approve and renew, raw records readable in the wiki's repository. The route to reopen if the spike fails and Docker isn't wanted |

Also examined: GitHub's MCP connector (no commit per comment, filters only in prose); Copilot's cloud (an unproven guard, a second runtime); starting the session with both repositories (loses the wiki's settings).

## Risks
- `add_repo` belongs to the hosted product, describes `read` as for fetching and cloning, and may change. The source then fails loudly and can't be repaired here.
- The cloud route for the thread flags is undocumented and may go; the record then says `unknown`.
- A public code repository may not be attachable with `read`; this plan covers private ones.

## Review outcomes
Two rounds by an independent reviewer, 2026-12-30: no blocker.
- **Round 1, four major, all taken:** a missing file could stop the cursor for good (now the root-folder check); the spike left out the wrapper's reads, the real trigger and saving; dropping the thread flags was assumed, not asked; `limited_tools` was too vague and its size too low.
- **Round 2, one major, taken:** no code prints an allow rule for cloud wikis only, so the setup guide has it added by hand. This last edit follows the reviewer's own fix and wasn't reviewed again.
- **Left open:** the unattended attach, answered by the spike, and saving after it, until the gate.
