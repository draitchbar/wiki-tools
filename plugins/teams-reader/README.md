# teams-reader

Draft, for the spike in `docs/plans/teams-reader-plugin.md` (wiki-tools); not merged.

Reader notes for the `wiki` plugin's `ms-teams` source type: how to read Microsoft Teams with the claude.ai Microsoft 365 connector. The plugin holds notes and a manifest only (`READER.md`), no scripts or hooks. It depends on `wiki` from the same marketplace, so installing it installs `wiki` too, and it is disabled while `wiki` is. Enable it only in wikis that have an `ms-teams` instance.

## Enable Teams in a wiki

1. **Add the source.** `/wiki:add-source ms-teams` (your step), and install the instance file it drafts with `install-source-file.sh`, as for any source.
2. **Enable the reader in this wiki only.** `claude plugin install teams-reader@wiki-tools --scope project` (with the plugins run from a clone: `claude plugin enable teams-reader@wiki-tools --scope project`), then restart `claude`. It writes `enabledPlugins` in the wiki's `.claude/settings.json`.
3. **Bind.** `/wiki:bind-reader <key>` drafts the instance's `reader`, `reader_deny`, `reader_allow` and `## Reader`. It writes `reader_plugin: teams-reader` into the draft's frontmatter; install the file.
4. **Settings.** `bash <plugin>/scripts/sources.sh settings ms-teams --key <key>` prints the allow and deny rules; put them in the wiki's `.claude/settings.json` (committed, for a cloud routine). `sources.sh check-settings` confirms.
5. **Ingest.** `/wiki:ingest <key>` (your step). Its Check loads this plugin's notes; without the plugin, Check stops the ingest with "the reader plugin this instance names isn't loaded; see `reader_plugin`". Under `/wiki:ingest all` that counts as a failing source, and the run goes on with the next one. Other ingests, lint and saving keep working.
6. **Remove.** Delete the instance file, remove the rules `check-settings` reports as stale, then `claude plugin disable teams-reader@wiki-tools --scope project`.
7. **Cloud.** Add this plugin's folder (`plugins/teams-reader`) to the environment's `CLAUDE_CODE_PLUGIN_DIRS`, beside `plugins/wiki`, only in environments whose wikis use Teams (`plugins/wiki/cloud/SETUP.md`).
8. **Update.** Update both plugins together: `claude plugin update wiki@wiki-tools --scope project` and `claude plugin update teams-reader@wiki-tools --scope project`, then restart `claude`. A reader whose `interface` doesn't match the core's stops the Teams ingest at Check, with a message to update both plugins.
9. **Migrate a wiki bound before the move.** The instance keeps its `reader`, `reader_deny`, `reader_allow`, its file snapshot and its settings lines; nothing is re-bound. Add one line, `reader_plugin: teams-reader`, to the instance file and install it with `install-source-file.sh` (or rebind with `/wiki:bind-reader <key>`), and enable the plugin (step 2). Until then the instance shows **Check needed** in `sources.sh show` (`due` skips it), and its ingest stops at Check.
