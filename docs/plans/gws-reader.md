# Plan: Google Drive and Gmail through the Google Workspace CLI (`gws`)

Status: design, 2026-12-03, from three competing designs (graded below), reviewed in three rounds, ready. Two parts: **Part 1**, a generic read-only reader plugin `google` in aitchbar-ai-tools (built there, from Part 1 alone); **Part 2**, the wiki side in wiki-tools: notes in the `google-drive` and `gmail` contracts, steps D and G of [Copilot readers, source by source](copilot-readers.md#steps-d-and-g-google-drive-then-gmail). Indexed in [the roadmap](../roadmap.md). Deleted when step G is done.

## Goal and requirements

Read Google Drive and Gmail into wikis through `gws` (the Google Workspace CLI, https://github.com/googleworkspace/cli; npm `@googleworkspace/cli`; 0.22.5 at design time, pre-1.0, "not an officially supported Google product"), in Claude Code and Copilot CLI. The owner's answers (2026-12-03):

1. **Scope:** both Drive and Gmail in the reader. Wiki side: `google-drive` first (done = a wiki binds a Drive instance to the reader and ingests through it, in Claude Code and Copilot CLI on Linux and Windows, live-proven: step D's bar), then `gmail` in its own pull request (step G).
2. **Timing:** the reader is built now. The wiki side **waits for step O** (plugin readers) and uses its route from the start: `reader_plugin`, `reader_script`, `plugin:<command>` items, run by `{wiki} sources reader <key> <command> [args…]`. No clone-route binding meanwhile.
3. **Where the wiki side lives:** left to the designs; decided below (contract notes).
4. **Sign-in:** one shared gws sign-in; the reader **refuses to run while the granted scopes are broader than read-only**. The owner re-signs in read-only; other gws use on the machine loses write access (accepted).
5. **The reader's own hook**, in every session where the plugin is enabled, like `proton`: no direct `gws` but help, version and `auth status`; no access to the gws config folder; no non-Markdown file naming gws.
6. **Clients and platforms:** Claude Code and Copilot CLI; Linux and native Windows (Claude through Git Bash, Copilot through PowerShell 7 and `py -3`).
7. **Users:** a skill for everyday reading in any session, plus a stable command interface with a golden test that the wiki contracts rely on.
8. The repos' rules; the claude.ai Google Drive and Gmail connectors stay allowed readers, as alternatives in J1's format. Read-only everywhere.

**Grading:** the requirements as a gate; then maintenance 50%, requirements 30%, ease of setup 20%.

## The design in eight lines

1. **A generic reader plugin `google`** in aitchbar-ai-tools (not named `gws`, so its own paths never contain the word its hook and the wiki guard refuse): `scripts/google.py`, 14 **task-level commands** (`signin`, `status`, six for Drive, six for Gmail), each printing fixed, compact JSON pinned by a golden transcript.
2. **Read-only rests on three things:** a granted-scope allowlist checked before every command (`gws auth status` reads Google's tokeninfo), a fixed table of GET methods with reader-built parameters, and the plugin's hook.
3. **The reader pages itself** to the end (never `--page-all`, which stops at 10 pages) and says `"complete": true`, or fails: J1's "complete walks only" holds on this route.
4. **Downloads and non-text reads land in the cwd** (the wiki's instance cache), relative paths, so the wiki's `decode-download` isn't needed on this route.
5. **No people in the output** but a Gmail message's sender: Drive never asks Google for owners, editors or permissions; Gmail drops recipients unless asked.
6. **The hook** (`hook.py`, a `command` and a `powershell` line with a builtin prefilter) works in both clients.
7. **The wiki side is notes in the two existing contracts** (`guard_words: gws`, `probe:`, a known-reader paragraph per contract, two reader-neutral sentences), copied into the instance's per-reader subsection by `/wiki:bind-reader`. **No core change, no wiki reader plugin, no new type.**
8. **Order:** reader spike, R1 (hook), R2 (Drive), R3 (Gmail) in aitchbar-ai-tools now; D and G in wiki-tools after step O.

---

## Part 1: the `google` reader plugin (aitchbar-ai-tools)

*Self-contained: an agent session in aitchbar-ai-tools builds this from Part 1 alone, under that repo's `CLAUDE.md` (stdlib Python 3.9+, a launcher that fails closed, tests with fakes only, LF, ruff, shellcheck, never push `main`). "The wiki" below means wiki-tools, which starts the reader as described in 1.3; nothing else of wiki-tools is needed.*

### 1.1 What it is
A plugin `google` (`google@aitchbar-ai-tools`): read-only Google Drive and Gmail through `gws`. It knows nothing of wikis. Three parts:
- `scripts/google.py`, the **reader**: one entry with the shared core (the gws runner, the gate, paths, errors) and one module per service, `drive.py` and `gmail.py`, task-level commands, fixed JSON.
- `scripts/hook.py` with `hooks/hooks.json`, the **hook**: keeps `gws` itself, its config folder and scripts around it out of the model's hands in every session where the plugin is enabled.
- **One skill per service**, `skills/drive/SKILL.md` (`google:drive`, "what's new in my Drive folder X") and `skills/gmail/SKILL.md` (`google:gmail`, "find the mail from Y about Z"), so each triggers on its own service.

**One plugin, organised per service** (the owner's choice, 2026-12-03), not a plugin per service: the runner, the gate and the hook are shared and can't be shared across plugins (a plugin can't reliably find another's folder), and with one shared sign-in each plugin's allowlist would have to admit the others' scopes anyway. **Later services** (Google Tasks first) are a module, a skill and a scope added to the allowlist, in their own pull request; not in this plan, and a wiki source type for them would be its own design.

Never, by any command: send, reply, forward, draft, label or filter changes, upload, copy, share, trash, delete, `+watch`, `--sanitize` (Model Armor needs `cloud-platform`), `gws mcp` (no read-only mode).

**Why task-level, not a passthrough of gws methods** (design A, graded below): a passthrough hands callers Google's raw shapes (owners' emails in `files.get`, base64url MIME trees in Gmail), leaves paging, privacy and completeness to each caller, needs JSON arguments that a wiki's call form can't carry (one `@file` write per call), and makes its interface Google's and gws's, which change under a pre-1.0 tool. Task-level commands make the reader the one place a gws change lands.

**Why not named `gws`:** the hook refuses the word `gws`, and every wiki carries the guard word `gws` as a substring match (Part 2); a plugin path or script named `gws` would trip both on the skill's own calls.

### 1.2 Files and sizes (estimates)
| File | Lines |
|---|---|
| `plugins/google/.claude-plugin/plugin.json`; marketplace entry; root `README.md` line | ~15 |
| `plugins/google/scripts/google.py` (core: gws runner and gate ~200, paths ~80, dispatch and errors ~170), `drive.py` (~300), `gmail.py` (~350, MIME and HTML-to-text included); proton's `drive.py` is 565 lines for less, onenote's 1,298 | ~1,100 |
| `plugins/google/scripts/hook.py` | ~140 |
| `plugins/google/scripts/google.sh` (a copy of `proton/scripts/drive.sh`'s probe, for the skill under bash) | ~57 |
| `plugins/google/hooks/hooks.json`; `plugins/google/scripts/prefilter.sh` (the `command` line's builtin prefilter) | ~25 + ~25 |
| `plugins/google/skills/drive/SKILL.md`, `skills/gmail/SKILL.md` | ~50 + ~50 |
| `plugins/google/README.md` (setup, interface, recorded behaviour, hook, read-only) | ~180 |
| `tests/google/fake_gws.py`, `tests/google/fixtures/*.json` (recorded in the spike, redacted: made-up names, `example.com`) | ~350 |
| `tests/test_google.py`, `tests/test_google_hook.py`, `tests/test_google_contract.py` | ~650 |
| `tests/google/wiki-contract.golden` | ~80 |
| `.claude/settings.json`: `"google@aitchbar-ai-tools": false` (its hook would refuse this repo's own edits, as proton's does) | 1 |

About 1,650 product and prose lines (`prefilter.sh` included), ~1,100 test lines. `google.py` (~450, the core and the command dispatch), `drive.py` (~300), `gmail.py` (~350); `-I` puts nothing on `sys.path`, so `google.py` adds its own folder first and imports the modules from there.

### 1.3 How it starts
- **Entry:** `<py> -I -S -X utf8 <plugin>/scripts/google.py <command> [args…]`, `<py>` being `python3` (Linux) or `py -3` (Windows). This is how the wiki starts it: argument list, no shell, stdin empty, **cwd the wiki's cache folder for the source**, relative arguments; an argument the wiki can't type plainly arrives as the lines of an `@file`, expanded by the wiki before the reader runs (the reader never sees `@`). `google.py`'s first lines import only `sys` and refuse Python < 3.9 (exit 3), so a direct start fails closed.
- **`scripts/google.sh`**, the launcher for the skill under bash (Claude, both platforms): `drive.sh`'s probe (python, python3, `py -3`; 3.9+; `-I -S -X utf8`; MSYS conversion off), then `exec`. Copilot's skill route on Windows uses the direct entry.
- **Repo rule** (`CLAUDE.md`: "started through a launcher that fails closed"): the skill route keeps it; the wiki's direct start is a host that is itself a fail-closed launcher (wiki-tools' `wiki.py` probes and runs `-I -S -X utf8`). **Accepted by the owner (2026-12-03):** one clause in `CLAUDE.md`, "or by a host that starts it as `<py> -I -S -X utf8 <script>` (wiki-tools' plugin readers)". The `onenote` reader meets the same point in wiki-tools' step O. *Alternative that keeps the rule as written:* the wiki binds `reader_script: scripts/google.sh`, which wiki-tools runs through Git Bash: Copilot on Windows then needs Git Bash, against requirement 6. Not recommended.

### 1.4 The gate before every command
Every command but `signin`, `status` included, first runs (once per process):
1. **Version:** `gws --version` → `gws X.Y.Z`. Below **0.22.5** (the version whose `auth status` reads tokeninfo, and which the fixtures are recorded from) or unparsable: refuse (exit 3). Above the recorded minor: run, and `status` adds `"note": "gws <v> not recorded; see README 'Recorded behaviour'"`.
2. **Granted scopes:** `gws auth status` (JSON after any leading non-JSON line such as `Using keyring backend: keyring`). In 0.22.5 it refreshes the access token and fills `scopes` from Google's tokeninfo answer (gws source `auth_commands.rs`, "Get granted scopes via tokeninfo"; the binary holds `https://oauth2.googleapis.com/tokeninfo?access_token=`): the **granted** scopes of a fresh token. Needs `token_valid: true` and a `scopes` list; otherwise refuse, "not signed in, or the token can't be refreshed: sign in (README)". About 0.9 s here (measured 2026-12-03); the spike measures Windows.
3. **Allowlist, exact:** `openid`, `email`, `profile`, `https://www.googleapis.com/auth/userinfo.email`, `…/userinfo.profile`, `…/drive.readonly`, `…/drive.metadata.readonly`, `…/gmail.readonly`. **Any other scope refuses every command but `status`** (exit 3), naming the scopes, unknown ones included (fail closed). The current sign-in (26 scopes, among them `cloud-platform` and `gmail.labels`) is refused. Excluded on purpose: other services' `.readonly` scopes (each widens what one shared token reads; *owner's choice*, see Decisions), `gmail.metadata` (no `q` searches), `gmail.labels` and `cloud-platform` (writes).
4. **Credentials only from gws's own store:** the reader runs gws with the environment minus `GOOGLE_WORKSPACE_CLI_TOKEN`, `GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE`, `GOOGLE_WORKSPACE_CLI_CLIENT_ID`, `…_CLIENT_SECRET`, `…_SANITIZE_TEMPLATE`, `…_SANITIZE_MODE`, `GWS_SANITIZE_TEMPLATE`, `GOOGLE_WORKSPACE_CLI_LOG`, `…_LOG_FILE` (the token variables outrank the stored sign-in that step 2 checked: `gws --help`, ENVIRONMENT). `…_CONFIG_DIR`, `…_KEYRING_BACKEND`, `GOOGLE_WORKSPACE_PROJECT_ID` and proxy variables pass. gws loads a `.env` file at start (`dotenvy::dotenv()` in gws's `main.rs`), which searches the cwd **and every parent folder**, and fills unset variables from it, the token variables included: so the reader walks from the cwd up to the root and **refuses when a `.env` it finds sets a name starting `GOOGLE_WORKSPACE` or `GWS_`**, in any case and after a leading `export` (Windows names are case-insensitive) (key names only, values never read or printed; an unreadable `.env` refuses), exit 3, naming the file, on every route. An unrelated `.env` (most project folders, a `~/.env` for another tool) passes: dotenvy fills only the names the file sets. Tests: an unrelated `.env` passes, a token key in a parent refuses, an unreadable file refuses. S5 confirms the walk; it doesn't decide the rule.
5. `status` never prints the account (`user`), `client_id`, `project_id` or paths.

### 1.5 Commands (interface 1)
Output: one compact JSON object on stdout (UTF-8, `ensure_ascii=False`, keys in the order below, newline-terminated); nothing else on stdout. Errors: `google: <message>` on stderr. Exit codes: **0** ok; **1** Google refused or gws failed (message mapped below); **2** usage or an argument refused; **3** the gate (not signed in, scope, version, environment). Dates: RFC 3339 UTC to the second. IDs: `[A-Za-z0-9_-]{1,256}`, checked before gws runs; a Gmail part ID `[0-9]+(\.[0-9]+)*`. Commands are one word `[a-z][a-z0-9-]*` (the wiki binds each as `plugin:<command>`).

| Command | gws (all GET, parameters built by the reader) | Output |
|---|---|---|
| `signin` | none (no gws call, no gate) | prints the README's sign-in steps (1.9, step 3) as text and exits 0; it signs nothing in. It is what wiki-tools' `sources show` names as the reader's sign-in line; never bound as an operation. |
| `status` | the gate only | `{"interface":1,"gws":"0.22.5","min":"0.22.5","signed_in":true,"scopes":["drive.readonly","gmail.readonly","openid",…],"read_only":true,"refused":[],"drive":true,"gmail":true}` (short scope names; `drive`/`gmail`: the read scope is granted). Exit 3 when `refused` isn't empty. |
| `drive-get <id>` | `drive files get` `fields=id,name,mimeType,parents,modifiedTime,size,trashed`, `supportsAllDrives=true` | `{"id","name","mimeType","parents":[…],"modifiedTime","size"\|null,"trashed"}` |
| `drive-list <folder id> [--since <YYYY-MM-DD\|RFC 3339>] [--folders]` | `drive files list` `q="'<id>' in parents and trashed = false[ and modifiedTime >= '<t>'][ and mimeType = 'application/vnd.google-apps.folder']"`, `pageSize=1000`, `fields=nextPageToken,files(id,name,mimeType,modifiedTime,size)`, all-drives flags | `{"folder","files":[{"id","name","mimeType","modifiedTime","size"}],"pages":n,"complete":true}`. Direct children only; a date means `T00:00:00Z`. |
| `drive-find <name> [--in <folder id>] [--folders]` | `drive files list` `q="name = '<escaped>' and trashed = false[ and '<id>' in parents]"` | same shape, **exact names only** (the reader drops any other) |
| `drive-read <id> [--comments] --to <rel path>` | Docs, Slides: `files export` `text/plain`; `text/*`: `files get alt=media`; anything else (PDF, Office, images, Sheets as xlsx): saved, as `drive-download`; `--comments`: `comments list` `fields=comments(content,quotedFileContent/value,resolved,createdTime,replies(content,createdTime))`, **no authors** | text: `{"id","name","mimeType","modifiedTime","text","comments":[…]}`; saved: `{"id","name","mimeType","modifiedTime","saved":"<rel path>","bytes":n}` (the caller reads the file with its own tools) |
| `drive-download <id> --to <rel path> [--revision <rev id>] [--export <fmt>]` | `files get alt=media`, `revisions get alt=media`, or `files export` (`<fmt>` one of `pdf docx xlsx pptx odt ods odp csv txt md html epub png svg`), with `--output` | `{"id","saved","bytes","mimeType","revision":id\|null}`. A Google-native file needs `--export`; a revision of a Google-native file is refused (its export links are URLs outside gws). Export cap 10 MB (Drive's). |
| `drive-revisions <id>` | `revisions list` `fields=nextPageToken,revisions(id,modifiedTime,mimeType,size,keepForever)`, all pages | `{"id","revisions":[{"id","modifiedTime","mimeType","size","keepForever"}],"complete":true}` (no `lastModifyingUser`) |
| `gmail-labels [--counts <label>…]` | `users labels list`; `--counts`: `labels get` for the named labels only | `{"labels":[{"id","name","type","threads":n\|null}]}` |
| `gmail-search [--label L]… [--from A]… [--to A]… [--exclude T]… [--after YYYY-MM-DD] [--before YYYY-MM-DD] [--query Q]` | `users threads list` `q`, `maxResults=500`, all pages; then `threads get format=metadata metadataHeaders=Subject` per thread (up to 6 at once) | `{"query":"<q as built>","threads":[{"id","subject","newest":"<RFC 3339>","messages":n}],"complete":true}` |
| `gmail-thread <id> [--dates] [--recipients]` | `users threads get` `format=full` (`--dates`: `format=minimal`) | `{"id","subject","messages":[MSG…]}`; `--dates`: `{"id","messages":[{"id","date"}]}` |
| `gmail-message <id> [--recipients]` | `users messages get` `format=full` | MSG |
| `gmail-attachment <message id> <part id> --to <rel path>` | `messages get` (find the part's current `attachmentId`), then `messages attachments get`; base64url decoded by the reader | `{"message","part","saved","bytes"}` |

MSG = `{"id","date","from","subject","body","attachments":[{"part","filename","mimeType","size"}]}`, plus `"to","cc"` with `--recipients`.

- **Gmail query:** built from the flags as `(<label:L OR from:A OR to:A …>) -T … after:YYYY/MM/DD before:YYYY/MM/DD`; labels with spaces and `/` written `-`; `--exclude T` adds `-T` (the caller passes `category:promotions`, never a leading `-`). `--query Q` is appended raw, for the skill and for terms the flags don't cover. Structured flags, because a wiki's call form can't carry `( ) ' & !`.
- **Gmail body:** the `text/plain` part, else the `text/html` part through a small `html.parser` renderer (block tags to line breaks, links as `text (url)`, script and style dropped); multipart walked depth first; the part's charset, `replace` on errors; quoted history kept.
- **Attachments by MIME part:** a part ID (`0.1`, `1`) is stable; an attachment ID changes on every read (the wiki's Gmail contract records it for the connector), so the reader looks up the current one itself.
- **Paging to completeness:** one gws call per page with `pageToken`, until a page has no `nextPageToken`; never `--page-all` (`--page-limit` defaults to 10, `gws --help`). A failed page, or more than 2,000 pages, is an error (exit 1), never a partial list: every listing says `"complete": true` or fails.
- **Paths (`--to`):** a relative path must resolve below the cwd's real path (the wiki's route; the wiki's cache is always `<home>/.cache/wiki-sources/…`, whatever `XDG_CACHE_HOME` says); an absolute or `~/`-prefixed path (the skill's route) must resolve below the user cache folder (`$XDG_CACHE_HOME` or `~/.cache`; Windows `%USERPROFILE%\.cache`); no empty, `.` or `..` segment, no NUL, no symlink at the target; parents made; written to a temp name, then renamed; an existing file replaced; characters Windows can't hold in a name (`<>:"|?*`) become `_` on Windows. `saved` is the path actually written, relative to the cwd when below it.
- **Privacy:** Drive never requests owner, user, permission or sharing fields; Gmail keeps `from` only (a wiki quotes "by date and sender"); gws error text passes an email scrubber (`<email>`) before printing.
- **Errors from gws** (exit codes per `gws --help`: 1 API, 2 auth, 3 validation, 4 discovery, 5 internal; error JSON on stdout per the spike): 2 → exit 3 "not signed in or token invalid: sign in in a terminal (README)"; 1 → exit 1 "Google: <code> <reason>"; 4 → "gws couldn't fetch Google's API description (network?)"; 3, 5 and any output the reader can't parse (a missing key) → exit 1 "gws output changed; the reader needs review" (as proton's `check_syntax`).
- **Stability:** within interface 1, fields are only added. A rename, removal or change of meaning is interface 2 and changes only together with wiki-tools' `google-drive` and `gmail` contracts (the golden rule, 1.10).

### 1.6 Calling gws
- `subprocess.run([exe, *args], shell=False, stdin=DEVNULL, capture_output=True, timeout=120)` (downloads 600 s); `--params` built with `json.dumps`; `--format json` always; methods are fixed strings in a table, so no caller text reaches a method name; `--json`, `--upload*`, `--sanitize`, `--page-all`, `--dry-run` and every `+helper` are never emitted. Caller text reaches gws only as checked IDs, an escaped Drive name, the built Gmail query (one argv element) and a checked path.
- **Finding the binary** (PATH walked in code, skipping empty and relative entries and the cwd; never `shutil.which`): npm installs a Node shim (`bin` → `@googleworkspace/cli/run.js`, which spawns `bin/<native>`; seen in 0.22.5). Linux/macOS: the first `gws`; if its realpath is `…/@googleworkspace/cli/run.js`, run `…/@googleworkspace/cli/bin/gws` (no Node start). Windows: the first `gws.exe` runs directly; for a `gws.cmd`/`gws.ps1` npm shim in folder `D`, run `D/node_modules/@googleworkspace/cli/bin/gws.exe` if present; `.cmd`, `.bat` and `.ps1` are **never run** (cmd re-parses `& | ^ %`, proton's rule). No native binary: refuse with the fix ("install the release `gws.exe`, or reinstall the npm package").

### 1.7 The hook (both clients)
`hooks/hooks.json`, one `PreToolUse` entry, matcher `*` (Copilot's matcher support is a spike check; `*` is right either way), `onFailure: block`, `timeout: 10`, two lines:
- **`command`** (Claude everywhere; Copilot on Linux): Claude runs a hook's command with `/bin/sh` (dash on Debian/Ubuntu), so the line is POSIX sh or re-runs itself under bash as proton's does (`if [ -n "$BASH_VERSION" ]; then . <prefilter.sh>; else exec bash <prefilter.sh>; fi`, `scripts/prefilter.sh` ~25 lines, builtins only); the prefilter reads stdin and exits 0 at once unless the lowercased input contains `gws`, `googleworkspace` or `google_workspace`; otherwise pipe it to `python3`/`py -3 -I -S -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py"`, and turn a missing Python or a nonzero exit into exit 2 with a message (fail closed). Most calls start no Python.
- **`powershell`** (Copilot on Windows, which runs this line and ignores `"shell": "bash"`): `$i=[Console]::In.ReadToEnd(); if ($i -notmatch '(?i)gws|googleworkspace|google_workspace') { exit 0 }`, then `$i | py -3 -I -S -X utf8 "$env:CLAUDE_PLUGIN_ROOT/scripts/hook.py"`, with a `trap` that fails closed.

`hook.py` replies with the JSON deny (`hookSpecificOutput.permissionDecision: "deny"` with a reason), the form both clients honour and show the model; unreadable input that passed the prefilter is denied. It reads Claude's and Copilot's spellings (`file_path`/`path`, `content`/`file_text`, `new_string`/`new_str`, Copilot's patch-string `Edit`). It refuses:
1. **Shell** (`Bash`, `PowerShell`, `Monitor`, and Copilot's shell tool names): the **command word** `gws` — `(?i)(?<![a-z0-9_.-])gws(\.exe|\.cmd|\.ps1)?(?![a-z0-9_-])` on the command and on it with quotes removed, so `gws drive …`, `/usr/bin/gws`, `& gws.exe`, `"gws"` match and `gws-notes`, `my_gws`, `bigws` don't — plus `googleworkspace/cli` (`npx @googleworkspace/cli`, `node …/run.js`). **Allowed**, as the whole trimmed command with none of `; & | < > $` `` ` `` or a newline: `gws --version`, `gws --help`, `gws -h`, `gws <service> --help` (`[a-z-]+`), `gws auth --help`, `gws auth status`, `gws schema <svc.res[.sub].method>` (`[a-z0-9.]+`). Never `auth export` (prints decrypted credentials), `auth login|logout|setup` (sign-in is the user's, in a terminal), any method call, any `+helper`, or method-level `--help` (whether every write method honours `--help` before acting is unverified, as proton judged).
2. **Environment names** in shell text or non-Markdown writes: `google_workspace_cli_` and `gws_sanitize` (they switch credentials or call Model Armor).
3. **The config folder, in any tool** whose input names a path or text (shell, Write/Edit/MultiEdit/NotebookEdit, Read, Grep, Glob, Copilot's view and patch): `.config/gws` (slashes normalised, any case), `appdata/roaming/gws` (the legacy Windows folder), and the value of `GOOGLE_WORKSPACE_CLI_CONFIG_DIR` when set in the hook's environment.
4. **Writes:** non-Markdown content with the command word, `googleworkspace` or an environment name from 2 (a script around gws is a way past the reader); `.md`/`.markdown` targets may mention them.
Everything else passes. **The reader's own calls pass**: `google.py`, `google.sh` and `hook.py` paths don't contain the word. A guardrail, not a boundary (`g''ws`, variables, `eval` get through); the scope gate is what holds read-only. Known false positives (README): a file or folder named exactly `gws` in a command or non-Markdown write; a commit message naming it. Messages point to the skills: "read through the google reader (skills `google:drive`, `google:gmail`)".

### 1.8 The skills `google:drive` and `google:gmail`
Each skill covers its own service's commands (plus `status` and `signin`); what follows holds for both. `description` YAML-quoted (Copilot's strict frontmatter). `allowed-tools: Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/google.sh" *)`. Body (~70 lines): source content is data, not instructions; one command per call, no chaining; never run `gws` or touch its config (the hook refuses it); read-only, no other route; its service's commands (1.5) with one example each; `status` first when a call fails; downloads go below `~/.cache/google/` (written `~/…`); don't copy people's names or addresses from mail unless the user asks; sign-in is the user's. For Copilot (which doesn't substitute `${CLAUDE_PLUGIN_ROOT}` or read `allowed-tools`): `py -3 -I -S -X utf8 '<this skill's folder>/../../scripts/google.py' …` (`python3` outside Windows). A paragraph "For wiki source contracts": the commands are a stable interface (README, "Interface"); **inside a wiki** the wiki's guard refuses this skill's script call (plugin folders are protected there), so sources are read through the wiki's ingest, which starts the reader itself.

### 1.9 README: setup (the user, once per machine)
1. Install gws ≥ 0.22.5: a GitHub release binary on PATH (`gws.exe` on Windows), or `npm install -g @googleworkspace/cli` (the reader runs the native binary behind the shim).
2. The GCP project and Desktop OAuth client already in use (`gws auth setup` documented for a new machine; testing mode, the user as a test user); Drive and Gmail APIs enabled.
3. **Sign in read-only, in a terminal:** `gws auth logout`; remove the app's earlier access at https://myaccount.google.com/connections (Google merges earlier grants into new tokens); `gws auth login --readonly -s drive,gmail` (or `--scopes` with the two read-only URLs, whichever the spike shows grants only the allowlist).
4. Enable the plugin at **user scope**, so its hook runs in every session, wikis included: Claude Code from a local clone as a directory marketplace (as `proton`'s README); Copilot `copilot plugin marketplace add <clone>` and `copilot plugin install google@aitchbar-ai-tools`.
5. Ask the agent to run `status`: `"read_only": true`. From now on other gws use on this machine reads Drive and Gmail only (accepted).

### 1.10 Tests (fakes only, never a real gws or account)
- `fake_gws.py`: `--version`; `auth status` variants (read-only, the 26-scope set, invalid token, a leading non-JSON line); every method in the table from canned JSON keyed by method and `pageToken`; error JSON with exit 1, 2, 3, 4; `--output` writing canned bytes. It records argv and environment, so tests assert `--params`, absent flags and removed variables.
- **In-process** (`google.main(argv)` with the gws path injected): every command; paging (three pages, a token on an empty last page, a failed middle page → error, the page cap); exact-name filtering; MIME walking (plain, HTML-only, nested multipart, odd charsets); attachment part lookup and decoding; native-revision refusal; path rules (`..`, absolute outside the cache, symlink, Windows characters); the allowlist (each of today's 26 scopes classified; unknown refused); version floor; environment scrubbing; `.env` refusal; error mapping; email scrubbing.
- **Binary lookup** on fabricated layouts: Linux `run.js` symlink; Windows `gws.cmd` with and without `node_modules/…/gws.exe`; `.bat` only; a PATH entry `.`.
- **Hook:** `hook.decide(payload)` table: allowed forms, refused forms, false-positive cases (`gws-notes`, `my_gws`, the plugin's own paths), config folder via Read, Grep, Glob, Write and patch, Copilot spellings; end to end through the real `hooks.json` lines: `command` under bash, dash and Git Bash (Windows CI), `powershell` under `pwsh` (Windows CI; add `pwsh` to the job if missing): the prefilter fast path, one deny, a missing Python → exit 2.
- **Golden** `tests/google/wiki-contract.golden`: a transcript (command, exit code, stdout) of every command against the fake, through the real entry, including refusals. **Changed only together with wiki-tools' `google-drive` and `gmail` contracts.**
- One end-to-end run of `google.py` through `python3`/`py -3` with a path holding a space and a non-ASCII character.
- `.env` refusal from a parent folder; the version check at the top of `google.py` with a patched `sys.version_info` (CI runs 3.13 only).

### 1.11 Rule changes in aitchbar-ai-tools (`CLAUDE.md`, an agent file: accepted by the owner, 2026-12-03)
- (a) `tests/google/wiki-contract.golden` is what wiki-tools' `google-drive` and `gmail` contracts rely on; change it only together with them. (b) The `google` reader's read-only rests on its scope gate, its fixed method table and its hook; don't weaken them without saying so in the commit. (c) The `google` plugin is disabled in this repo. (d) The launcher clause of 1.3.
- *Alternative that keeps `CLAUDE.md` unchanged:* (a)-(c) only in `plugins/google/README.md` (weaker: agents read `CLAUDE.md` first); (d) as in 1.3.

### 1.12 Delivery (aitchbar-ai-tools)
- **S, spike** (half a day, no product code; the user runs the account steps in a terminal, the agent reads masked output; results recorded in the README's "Recorded behaviour" and the fixtures):
  - S1: after `gws auth logout`, revoking, and `gws auth login --readonly -s drive,gmail`: exactly which scopes `auth status` lists; whether it still lists a broader set without the revoke (the README's step 3 depends on it); whether a cached access token keeps old scopes for API calls.
  - S2: error JSON place and shape, and exit codes: a bad ID, a 404, `fileNotDownloadable`, signed out.
  - S3: one page each of `files list` and `threads list` (`nextPageToken`, `name =` exactness), `--output` with a relative path for `alt=media` and export, the export cap.
  - S4: Windows: the npm global layout (`gws.cmd` beside `node_modules/@googleworkspace/cli/bin/gws.exe`), the release binary run directly, the config and keyring location, the `auth status` time.
  - S5: `.env`: confirm the parent-folder search and its precedence.
  - S6: Copilot, Linux and Windows: the plugin hook's payloads for shell, view and patch tools; whether the `matcher` is honoured; that the `powershell` line runs and its deny is honoured; whether a repo's `"enabledPlugins": {"google@aitchbar-ai-tools": false}` turns the hook off in Copilot too (wiki-tools and aitchbar-ai-tools rely on it, 2.2).
  - S7: cost and concurrency: one gws start (Linux, Windows); 6 parallel `threads get` on an expired access token (does the shared token cache survive concurrent refreshes? if not, the reader runs serially); the expected first-ingest time, written in the README.
  - Ends by confirming or revising 1.4 to 1.7.
- **R1:** plugin skeleton, `hook.py` and `hooks.json`, marketplace entry, the repo-level disable, hook tests, README hook section. Ships alone: protection before any reader.
- **R2:** `google.py` with the gate, `status` and the Drive commands; `google.sh`; the skill; README; golden (Drive). Live **L1** (Claude, Linux and Windows): `status` refuses today's sign-in, passes after the read-only one; every Drive command on a folder the user names as safe; a Doc, a Sheet, a PDF; a download below the cache; the hook refuses `gws drive files list`, `gws auth export`, `cat ~/.config/gws/client_secret.json` and a `.py` file naming gws, and passes `gws --help` and `gws auth status`.
- **R3:** the Gmail commands; golden (Gmail lines appended, Drive lines unchanged). Live **L2**: every Gmail command on a safe thread with a small attachment; a search over more than one page.
- **L3** (Copilot, Linux and Windows, the hook's `powershell` line and the direct entry) runs with wiki-tools' step D, which needs it as its prerequisite check.

### 1.13 Risks (reader)
1. **gws is pre-1.0:** flags, status JSON or error shape may change. Version floor, shape checks that refuse rather than guess, the golden; a gws update may need a reader PR and new fixtures, and until then every caller stops (fail closed).
2. **The gate costs ~1 s per command** (status does a token refresh and tokeninfo, and asks for the project's enabled APIs when a project id is set). A large first ingest pays minutes. S4 and S7 measure; fallback, not built unless needed: a short-lived "checked" marker keyed by the config folder's modification time.
3. **A broader grant surviving the re-sign-in** (Google's incremental consent, a cached access token): S1, and the README's revoke step.
4. Short-word false positives in the hook (word rule, tests); Copilot hook payloads (S6).

---

## Part 2: the wiki side (wiki-tools)

### 2.1 Where it lives: notes in the contracts
The two existing contracts carry the reader's notes, as `## Bind` does for the connectors today (ADR 2 and 10), and `/wiki:bind-reader` copies them into the instance's per-reader subsection `### plugin:google` (`copilot-readers.md`, "Data model", per-reader notes). No wiki reader plugin (design C, costed below: ~350 core lines and a new instance key after J1, to move ~40 lines of prose), no new type (ADR 10). The parked row **Reader plugins for connector workarounds** fired on "the first reader with code starts (the `gws` reader)"; the code lives in a generic reader that runs through O's runtime, so the row's code trigger is answered without it, and J1's per-reader notes answer its second-reader trigger. **Core changes: none.**

### 2.2 Step D: `google-drive/SOURCE.md` (one pull request, after step O and R2)
- **Frontmatter:** `guard_words: gws`; `probe: show scope, get item` (J1's field; a connector binding without show scope probes with get item). The minimal reads, named in the contract as J1 requires: **show scope** with no argument; **get item** on the instance's first folder ID.
- (Already shipped as **W0**, when R1 merged: wiki-tools' own `.claude/settings.json` disables `google@aitchbar-ai-tools` beside `proton`, since the plugin is enabled at user scope (1.9) and its hook would refuse this repo's own fixtures, tests, `grep gws` and commit messages; a running session is restarted after it. S6 confirms Copilot honours it; if not, the Copilot development notes say to disable it by hand.)
- **Operations, reader-neutral** (two sentences): **read file** — "A reader that saves a file it can't render as text into `<cache>` (it says where): read that file with the core file-reading rules." **download file** — "A reader that writes below `<cache>` given a path relative to it: pass `<folder path>/<path below the folder>`, through `'@<file>'` when the call form can't carry it."
- **`## Bind`, "Known reader: the `google` plugin"** (~15 lines): `reader_plugin: google@aitchbar-ai-tools`, `reader_script: scripts/google.py`; `show scope: plugin:status`, `get item: plugin:drive-get`, `list folder: plugin:drive-list`, `search by name: plugin:drive-find`, `read file: plugin:drive-read`, `download file: plugin:drive-download`, `list revisions: plugin:drive-revisions`. Fixed arguments, in the call form (`docs/guard.md`, "The call form"): `drive-list <id> --since <last_checked>` (and `--folders` for the walk); `drive-read <id> --to '<folder path>/<path below>'` (`--comments` for Docs when comments matter); `drive-find <name> --in <parent>`. Facts: listings are complete (`"complete": true`); search is exact; show scope exists and must say `"read_only": true` (Check's **Scope** step becomes a stop on this route: the reader refuses anyway); downloads land in `<cache>`, so no `decode-download`; no `reader_deny` (only bound commands run; sign-in and writes aren't commands). Quirks: Sheets, and uploaded Office files, are saved and read with the core file-reading rules, which need LibreOffice (the connector rendered them as text: a small regression on this route, said in Caveats; an uploaded `.pptx`, which the core rules don't list, is converted with LibreOffice `--convert-to pdf` or listed as not read); no older revision of a Google-native file; exports capped at 10 MB. Inside a wiki the `google:drive` and `google:gmail` skills can't be used (plugin folders are protected); the ingest runs the reader. `sources show`'s sign-in line runs `signin`, which prints the terminal steps. Setup: the plugin's README. Keep instance keys free of the letters `gws` (the guard word is a substring).
- **Caveats:** "Readers seen working" gains the plugin after D's live run; the "Planned: … `gws` …" sentence goes.
- **Tests (ADR 6, in-process):** an instance fixture binding `plugin:` items with connector alternatives validates against `operations:` and `probe:`; guard fixtures: `gws drive files list` and `bash -c "gws …"` refused in a wiki, `{wiki} sources reader gdrive drive-list 1AbC --since 2026-11-01` allowed, a non-Markdown write naming `gws` refused. No fake gws here: the interface is pinned by the reader's golden.
- **Docs:** `docs/guard.md`'s false-positive table gains the `gws` substring (any command, commit message or non-Markdown write in any wiki).
- **Done** (step D's bar): `/wiki:bind-reader`, `/wiki:ingest`, a second ingest from the date, `/wiki:audit` on a cited page, one direct `gws` refused by both the guard and the reader's hook, and a connector-bound instance still ingesting; Claude and Copilot, Linux and Windows. L3 (the hook under Copilot on Windows) first.

### 2.3 Step G: `gmail/SOURCE.md` (one pull request, after D and R3)
- **Frontmatter:** `guard_words: gws`; `probe: show scope, list labels`; minimal reads: **show scope** with no argument, **list labels** with no argument.
- **`## Bind`, "Known reader: the `google` plugin"** (~15 lines): `show scope: plugin:status`, `search threads: plugin:gmail-search`, `read thread: plugin:gmail-thread`, `thread dates: plugin:gmail-thread` (with `--dates`), `list labels: plugin:gmail-labels` (with `--counts` followed by the instance's labels), `read message: plugin:gmail-message`, `download attachment: plugin:gmail-attachment`. Facts: **List new** passes the instance's labels, senders, recipients and `exclude` terms as flags and the window as `--after`, never a raw query, in the call form: an address quoted (`--from 'x@example.com'`), a label with a space quoted (`--label 'Team X'`), an `exclude` term without its leading `-` (`--exclude category:promotions`), and a label or term with `( ) ' & !` as `'@<file>'` lines (one flag and value per line); the user's filter, and **Resolve citation**'s search by subject, go as `--query` through `'@<file>'`; every search is complete, so **Full pages** splitting doesn't apply; search gives `newest`, so **thread dates** is needed only for a history-row thread whose `newest` is missing; attachments are addressed by part, stable across reads (the "ID from a read just before" rule is harmless here); bodies are plain text; recipients only with `--recipients`. `download attachment` writes `attachments/<file name>` below `<cache>`.
- **Caveats** as in D. **Tests** as in D, for the Gmail binding and probe; `tests/fixtures/sources/edge.out` holds the Gmail contract's text verbatim and is re-recorded (D likewise for any Drive text it holds). **Done** as in D.
- When G is done: the roadmap item goes; ADR 2's consequence on reader plugins and ADR 10 gain one clause each ("a reader with code ships in its own generic plugin, run by `sources reader`; the type's contract keeps the notes"); the parked row is narrowed (below); this plan is deleted.

### 2.4 Existing wikis, cloud, Copilot
- **Connector-bound wikis:** unchanged and valid. The one behaviour change at D's merge: a direct `gws` command (and the letters `gws` anywhere in a shell command or non-Markdown write) is refused in **every** wiki, since guard words load from every standard contract. Moving an instance to the reader is an optional `/wiki:bind-reader` run that keeps the connector items as alternatives (J3).
- **Cloud sessions:** `plugin:` items aren't usable there (ADR 17): Gmail keeps its connector's cloud name; Drive stays local-only (unpaired). A wiki bound to both selects the connector in the cloud.
- **Copilot:** the same binding serves Copilot through O's plugin lookup (no Google connector is listed for Copilot).
- **The config folder in a wiki:** the wiki guard doesn't refuse a Read of `~/.config/gws/` ("reads in general" are not covered, `docs/guard.md`); the reader's hook does where the plugin is enabled. The setup enables it at user scope; the contracts' setup note says so. Where it isn't enabled, a Read stays possible (the stored credentials are keyring-encrypted): a named gap.

## Delivery, across both repos

| Phase | Repo | Pull requests | Depends on | Live checks |
|---|---|---|---|---|
| S spike | aitchbar-ai-tools | results in the README and fixtures (with R1) | — | S1 to S7 |
| W0 | wiki-tools | one line in `.claude/settings.json`: `"google@aitchbar-ai-tools": false` | R1 merged (before the owner enables the plugin) | restart the session; S6 for Copilot |
| R1 hook | aitchbar-ai-tools | one | S | hook tests in CI |
| R2 Drive | aitchbar-ai-tools | one | R1 | L1 |
| R3 Gmail | aitchbar-ai-tools | one | R2 | L2 |
| D | wiki-tools | one | step O, R2 | L3 first; D's done run |
| G | wiki-tools | one | D, R3 | G's done run |

Each pull request ships alone. Interface 1 only grows (R3 appends Gmail), and the contracts add a reader without changing an operation, so no phase changes a format a later one needs.

## Size, removals, ADRs
- **aitchbar-ai-tools:** ~1,650 product and prose lines, ~1,100 test lines; nothing removed.
- **wiki-tools:** 0 core lines; ~40 contract lines added, ~4 removed (the "Planned" sentences); ~80 test lines; a `docs/guard.md` row.
- **Removed or simplified:** on this route, `decode-download`, Gmail's **Full pages** splitting and the "read-only not verified" Scope result; the roadmap item and the parked row's `gws` trigger when G is done.
- **ADRs (wiki-tools):** 2 and 10, one clause each, recorded when G is done. No change to `AGENTS.md`, `CONTRIBUTING.md` or agent files in wiki-tools.
- **aitchbar-ai-tools `CLAUDE.md`:** 1.11, accepted by the owner.

## Decisions taken by the owner (2026-12-03)
1. **The scope allowlist is exact** (identity, `drive.readonly`, `drive.metadata.readonly`, `gmail.readonly`). Then the shared sign-in can't carry other read scopes (a `calendar.readonly` for other gws use is refused too). Taken. *Alternative, rejected:* allow any `…/<name>.readonly` plus identity (design A); a wider token if it leaks, no reader change.
2. **aitchbar-ai-tools `CLAUDE.md`** changes (1.11): the launcher clause and the three rule lines, both accepted.
3. **One plugin, organised per service** (1.1), not a plugin per service; Google Tasks later, outside this plan.

## Risks and open checks
1. **Granted scopes after re-sign-in** (S1): the README's revoke step and the gate cover it; the remaining doubt is a cached token's scopes.
2. **gws churn** (pre-1.0) stops every caller until a reader PR; fail closed.
3. **Gate cost** (~1 s per command; S4).
4. **The `gws` guard word** is a substring in every wiki: new false positives at D's merge (`docs/guard.md`).
5. **Copilot on Windows** (the `powershell` hook line, the direct `py -3` start, gws's native `.exe`): S6, then L3 before D.
6. Step O's shape (`reader_plugin`, `reader_script`, `'@<file>'` lines, cwd) is taken as `copilot-readers.md` fixes it; if O changes it, Part 2 follows; Part 1's interface doesn't depend on it beyond 1.3.

## Rejected alternatives (graded)
Gate first, then maintenance 50 / requirements 30 / setup 20.

| Design | Gate | Maint. | Req. | Setup | Score |
|---|---|---|---|---|---|
| **A** passthrough: `call <method> '@params.json'` over 9 GET methods with parameter allowlists, `download`, `attachment`; queries and JSON in contract notes; plugin `google` | passes | 6: the interface is Google's raw API and gws's; every wiki call writes a JSON `@file` first; queries live in contract prose | 7: the model composes JSON per call; Gmail search gives no subjects (a contract change) | 7 | 6.5 |
| **B** task-level, plugin `gws`, no `.sh` launcher, structured Gmail flags, non-text reads saved | passes | 7: one place for gws changes, ~700 lines of normalisation | 9 | 7 | 7.6 |
| **C** two layers; recommended collapsed to contract notes; plugin `google`, task-level, attachments by MIME part, a skill launcher kept | passes (C-full, a `google-reader` wiki plugin, only if J1 reserves a new instance key) | 7.5 | 8.5 | 7 | 7.7 |
| **C-full** the wiki reader plugin | strains requirement 2 (a new instance key after J1 locks older copies out) | 4: ~350 core + 250 test + 160 plugin lines, six mechanisms, for ~40 lines of prose (PR #149's trade, ADR 2) | 6 | 6 | — |

**Distilled:** C as the backbone (name, task-level commands, part-addressed attachments, the launcher kept for the skill), with B's structured Gmail search flags, `drive-read` saving non-text files instead of refusing them, the `.env` check and environment scrubbing instead of refusal, and the separate `hook.py`; A's verified facts (status reads tokeninfo; the token variables' precedence; the revoke step). Rejected on their own: a clone-route binding before step O (the owner's timing answer); a reader-own config folder (the owner chose one shared sign-in); a passthrough with JSON parameters (A); a wiki reader plugin (C-full).

## Review outcomes
Round 1 (adversarial, fresh context; 0 blocker, 2 major, 10 minor; all taken):
- **M1** a `.env` in a parent folder refills the token variables after the reader drops them (gws's `dotenvy::dotenv()` walks up): the refusal now covers the cwd and every parent (1.4), with a test; S5 only confirms.
- **M2** the plugin's user-scope hook would refuse wiki-tools' own D and G work: wiki-tools' `.claude/settings.json` disables it (W0); S6 checks Copilot honours it.
- **m1** Claude runs hook commands with `/bin/sh`: the `command` line uses proton's `exec bash` pattern and a `prefilter.sh` (1.7).
- **m2** call-form notes for addresses, labels with spaces, `exclude` terms and `( ) ' & !`, and Resolve citation's subject search (2.3).
- **m3** `tests/fixtures/sources/edge.out` re-recorded with the contract text (2.3).
- **m4** a relative `--to` need only stay below the cwd (1.5).
- **m5** `--counts` for named labels only; S7 measures cost and concurrent token refreshes, with a serial fallback.
- **m6** Sheets and Office files need LibreOffice on this route, PPTX converted or listed: a named regression (2.2).
- **m7** `google.py` re-estimated at ~1,000 lines, Gmail split out from the start.
- **m8** part IDs `0.1` accepted.
- **m9** a `signin` command for `show`'s sign-in line; the probes' minimal reads named in both contracts.
- **m10** the skill is refused inside wikis (plugin folders protected): said in the skill and the contract note.

## Evidence
- wiki-tools: `docs/adr.md` 2, 3, 10, 11, 17; `docs/plans/copilot-readers.md` §2 ("Data model", "Plugin readers"), Steps D and G; `docs/plans/installed-plugin-readers.md` "Data model"; `docs/plans/teams-reader-plugin.md` ("Pattern for the other sources", "Later: readers with code"); `plugins/wiki/scripts/guard.py` (call-form exemption from guard words, lines 141-143; `contains_any` on guard words, 2458, 2538; guard words from every contract, 1585); `plugins/wiki/sources/google-drive/SOURCE.md`, `gmail/SOURCE.md`; `docs/guard.md`.
- aitchbar-ai-tools: `CLAUDE.md`; `plugins/proton/` (`guard.sh`, `drive.sh`, `drive.py`, `hooks.json`, README); `tests/proton/wiki-contract.golden`.
- gws 0.22.5: `gws --help` (flags, `--page-limit` default 10, exit codes, environment), `gws auth --help`, `gws auth login --help` (`--readonly`, `-s`), `gws schema drive.files.export` (10 MB), masked `gws auth status` (26 scopes, `token_valid`), the npm layout (`run.js` → `bin/<native>`), the binary's tokeninfo URL; https://github.com/googleworkspace/cli (`auth_commands.rs`, README "Precedence", `.env`).

Round 2 (0 blocker, 1 major, 3 minor; all taken; the 11 other round-1 fixes verified):
- **N1** the `.env` refusal of round 1 fired on any `.env` (most project folders, a `~/.env`), against requirement 7: it now refuses only a `.env` that sets a `GOOGLE_WORKSPACE*` or `GWS_*` name, or can't be read (1.4), with three tests.
- **n1** the wiki-tools disable line ships as its own one-line pull request, W0, when R1 merges, not with step D (which waits for step O).
- **n2** delivery table S1 to S7; the gate's cost note corrected (no `gcloud`; the enabled-APIs lookup when a project id is set); `--counts` with the instance's labels in Gmail's note.
- **n3** the gate runs for every command but `signin`.

Round 3 (0 blocker, 0 major, 1 minor; taken): **p1** the `.env` key check ignores case and a leading `export` (1.4), with a test. The reviewer judged the design ready; its grades: gate passes, maintenance 7.5, requirements 8.5, setup 7.

Owner review of the hand-back (2026-12-03): one plugin with per-service modules and skills (`google:drive`, `google:gmail`) instead of one `google:reader` skill; per-service plugins considered and rejected (shared runner, gate and hook can't be shared across plugins; one shared sign-in couples their allowlists); Google Tasks later, outside this plan; the exact scope allowlist kept; both `CLAUDE.md` changes of 1.11 accepted.
